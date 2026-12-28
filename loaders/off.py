"""Open Food Facts loader.

Downloads the full OFF CSV export and upserts into off_products.
The file is ~9 GB uncompressed; it is processed in chunks to avoid OOM.
Only products with at least one nutritional value are imported.
"""

import logging
from pathlib import Path

import pandas as pd
from sqlalchemy import MetaData, exists, select, text
from sqlalchemy.dialects.postgresql import insert

from db.connection import engine
from db.models import OffProduct, init_db
from loaders.base import BaseLoader, records_without_nan

log = logging.getLogger(__name__)

# OFF exports the CSV as a tab-separated .gz file
OFF_URL = "https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz"

# Columns we keep from the ~180-column OFF export
COLUMNS = [
    "code",
    "product_name",
    "product_name_fr",
    "categories_tags",
    "countries_tags",
    "quantity",
    # OFF's normalized numeric companion to `serving_size`, always in grams. This is what lets a
    # pizza or a tart offer a real "1 part" shortcut — deriving a slice weight by parsing the
    # free-text serving_size ("1/4 pizza (100 g)") would need a different regex than quantity's,
    # since it doesn't start with a digit.
    "serving_quantity",
    "image_url",
    # Kept so a search result can be told apart from its neighbours: thousands of OFF products
    # carry a product_name that is just the bare food word ("Poulet", "Salade"), so without the
    # brand a client renders several rows with identical text.
    "brands",
    "energy-kcal_100g",
    "proteins_100g",
    "fat_100g",
    "carbohydrates_100g",
    "fiber_100g",
    "sugars_100g",
    "salt_100g",
    "sodium_100g",
    # Unlike the other *_100g columns, this one is a percentage by volume ("% vol").
    "alcohol_100g",
]

# Map OFF column names → ORM column names
# All nutrient columns must appear as values here (even identity mappings)
# so the loader logic and tests have a single source of truth.
COLUMN_MAP = {
    "image_url": "image_front_url",
    "brands": "brand",
    "energy-kcal_100g": "energy_kcal_100g",
    "proteins_100g": "proteins_100g",
    "fat_100g": "fat_100g",
    "carbohydrates_100g": "carbohydrates_100g",
    "fiber_100g": "fiber_100g",
    "sugars_100g": "sugars_100g",
    "salt_100g": "salt_100g",
    "sodium_100g": "sodium_100g",
    "alcohol_100g": "alcohol_vol_pct",
}

NUTRIENT_COLS = [
    "energy_kcal_100g", "proteins_100g", "fat_100g",
    "carbohydrates_100g", "fiber_100g", "sugars_100g",
    "salt_100g", "sodium_100g",
]

# Non-nutrient columns that still need a numeric cast before insert — kept separate from
# NUTRIENT_COLS because the has_nutrient filter below must only look at actual nutrients.
NUMERIC_COLS = NUTRIENT_COLS + ["serving_quantity", "alcohol_vol_pct"]

MAX_ALCOHOL_VOL_PCT = 100.0

MAX_G_PER_100G = 100.0
# Open Food Facts derives sodium from salt: salt / 2.5.
MAX_SODIUM_G_PER_100G = MAX_G_PER_100G / 2.5
# Pure fat is about 900 kcal, and some tables publish slightly more.
MAX_ENERGY_KCAL_PER_100G = 910.0

# The possible values per 100 g, bounds included.
NUTRIENT_RANGES = {
    "energy_kcal_100g": (0.0, MAX_ENERGY_KCAL_PER_100G),
    "proteins_100g": (0.0, MAX_G_PER_100G),
    "fat_100g": (0.0, MAX_G_PER_100G),
    "carbohydrates_100g": (0.0, MAX_G_PER_100G),
    "fiber_100g": (0.0, MAX_G_PER_100G),
    "sugars_100g": (0.0, MAX_G_PER_100G),
    "salt_100g": (0.0, MAX_G_PER_100G),
    "sodium_100g": (0.0, MAX_SODIUM_G_PER_100G),
}

CHUNK_SIZE = 50_000


def plausible_alcohol(vol_pct: pd.Series) -> pd.Series:
    """The published % vol, left empty outside 0-100: such a value is inconsistent, not just high."""
    return vol_pct.where(vol_pct.between(0.0, MAX_ALCOHOL_VOL_PCT))


def plausible_nutrients(chunk: pd.DataFrame) -> pd.DataFrame:
    """The same products, each nutrient value outside its range left empty.

    Never clamped or converted: 1500 kcal may be kJ typed in the wrong field, but nothing proves it.
    """
    return chunk.assign(**{
        column: chunk[column].where(chunk[column].between(low, high))
        for column, (low, high) in NUTRIENT_RANGES.items()
        if column in chunk.columns
    })


def without_nul_characters(chunk: pd.DataFrame) -> pd.DataFrame:
    """The same texts without NUL characters, which PostgreSQL cannot store."""
    texts = [c for c in chunk.columns if not pd.api.types.is_numeric_dtype(chunk[c]) and chunk[c].notna().any()]
    return chunk.assign(**{c: chunk[c].str.replace("\0", "", regex=False) for c in texts})


def without_oversized_text(chunk: pd.DataFrame) -> pd.DataFrame:
    """Contributors sometimes paste a whole text in the wrong field, and one such row fails the load.

    A quantity too long for its column is not a quantity: it is left empty. A barcode too long for
    its column is not a barcode: the row has no usable key and is dropped.
    """
    columns = OffProduct.__table__.columns
    fits_code = chunk["code"].str.len() <= columns["code"].type.length
    fits_quantity = chunk["quantity"].str.len() <= columns["quantity"].type.length
    return chunk.assign(quantity=chunk["quantity"].where(fits_quantity))[fits_code]


def one_row_per_barcode(chunk: pd.DataFrame) -> pd.DataFrame:
    """The last row of each barcode: PostgreSQL refuses an upsert that writes the same key twice.

    Same outcome as a barcode repeated across two chunks, where the later row overwrites the first.
    """
    return chunk.drop_duplicates(subset="code", keep="last")


def products_to_store(chunk: pd.DataFrame) -> pd.DataFrame:
    """The rows of a chunk of the export, read as text and renamed, that go into off_products."""
    chunk = without_nul_characters(chunk)

    # Drop rows with no barcode
    chunk = chunk[chunk["code"].notna() & (chunk["code"] != "")]
    chunk = without_oversized_text(chunk)

    chunk = chunk.assign(**{
        column: pd.to_numeric(chunk[column], errors="coerce") for column in NUMERIC_COLS if column in chunk.columns
    })
    if "alcohol_vol_pct" in chunk.columns:
        chunk = chunk.assign(alcohol_vol_pct=plausible_alcohol(chunk["alcohol_vol_pct"]))

    # Keep only rows that have at least one nutrient value, as published: a product whose only
    # values are impossible must still be written, or its old row would keep them.
    has_nutrient = chunk[NUTRIENT_COLS].notna().any(axis=1)
    return one_row_per_barcode(plausible_nutrients(chunk[has_nutrient]))


def write_changed_products(conn, rows: list[dict], columns: list[str]) -> int:
    """Upsert the products that are new or differ from the table; the number of rows written.

    Most of the export does not change from one month to the next, and rewriting it all fills the
    disk with WAL. A condition on the upsert would not be enough: PostgreSQL still
    locks each existing row, which is written to the WAL too. So the rows are first compared through
    a temporary table, which has no WAL.
    """
    products = OffProduct.__table__
    incoming = products.to_metadata(MetaData(), name="off_incoming")
    conn.execute(text(
        "CREATE TEMPORARY TABLE IF NOT EXISTS off_incoming (LIKE off_products) ON COMMIT DELETE ROWS"
    ))
    conn.execute(incoming.insert(), rows)
    conn.execute(text("ANALYZE off_incoming"))

    unchanged = exists().where(
        products.c.code == incoming.c.code,
        *(products.c[c].is_not_distinct_from(incoming.c[c]) for c in columns if c != "code"),
    )
    stmt = insert(products).from_select(columns, select(*(incoming.c[c] for c in columns)).where(~unchanged))
    return conn.execute(stmt.on_conflict_do_update(
        index_elements=["code"],
        set_={c: stmt.excluded[c] for c in columns if c != "code"},
    )).rowcount


class OffLoader(BaseLoader):
    name = "open-food-facts"
    filename = "off_products.csv.gz"
    url = OFF_URL

    def load(self, path: Path) -> None:
        init_db()
        total_read = total_written = 0

        reader = pd.read_csv(
            path,
            sep="\t",
            usecols=lambda c: c in COLUMNS,
            dtype=str,
            chunksize=CHUNK_SIZE,
            on_bad_lines="skip",
            compression="gzip",
        )

        with engine.connect() as conn:
            for chunk in reader:
                chunk = products_to_store(chunk.rename(columns=COLUMN_MAP))
                if chunk.empty:
                    continue

                rows = records_without_nan(chunk)
                total_written += write_changed_products(conn, rows, list(chunk.columns))
                conn.commit()
                total_read += len(rows)

        log.info("[open-food-facts] %d products read, %d new or changed", total_read, total_written)
