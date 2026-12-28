"""Build the EFSA food composition snapshot stored in `snapshots/efsa_fcdb_2026/`.

EFSA's EU Food Composition Database 2026 has no download URL: its dashboard
(https://www.efsa.europa.eu/en/microstrategy/food-composition-data-2026, "Export" tab) hands out
one XLSX per table. Export every table by hand into one folder, then run:

    python scripts/build_efsa_fcdb_snapshot.py --export-dir ~/Downloads/EFSA

The script recognises each table by its header row (file names are arbitrary), keeps the national
datasets whose licence allows redistribution (see DATASETS and snapshots/efsa_fcdb_2026/README.md),
drops the columns EFSA leaves empty and writes gzip CSV files that `loaders/efsa_fcdb.py` loads.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import logging
import re
from pathlib import Path
from typing import Callable, Iterator

from openpyxl import load_workbook

log = logging.getLogger(__name__)

SNAPSHOT_DIR = Path(__file__).resolve().parent.parent / "snapshots" / "efsa_fcdb_2026"
HEADER_ROW = 3  # the export puts two blank rows above the header
MISSING = {"", "N_A", "Not Available", "None"}

# Dataset name prefix (as exported) → (source slug, ISO country). Only datasets whose provider
# allows reuse with attribution are kept; the others (CZ, ES, CH, GR, PT, RS, SK, SI) are not.
DATASETS: dict[str, tuple[str, str]] = {
    "Anses": ("ciqual", "FR"),
    "Dutch national food composition database NEVO": ("nevo", "NL"),
    "Norwegian Food Composition Database": ("matvaretabellen", "NO"),
    "The National Food Agency food database": ("livsmedelsverket", "SE"),
    "FRIDA": ("frida", "DK"),
    "Finnish Food Composition database Fineli": ("fineli", "FI"),
    "Icelandic Food Composition Database": ("isgem", "IS"),
    "Italian Food Composition Database CREA": ("crea", "IT"),
}

Row = dict[str, str]


def dataset_slug(name: str) -> str | None:
    clean = name.replace("\xa0", " ").strip()
    for prefix, (slug, _country) in DATASETS.items():
        if clean.startswith(prefix):
            return slug
    return None


def clean(value: object) -> str:
    """Cell → text; EFSA's "not available" markers become the empty string."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    text = str(value).replace("\xa0", " ").strip()
    return "" if text in MISSING else text


def ingredient_food_code(row: Row) -> str:
    """`<recipe id>_<food code>` → food code of the ingredient."""
    prefix = row["Recipe ID"] + "_"
    ingredient_id = row["Ingredient id"]
    return ingredient_id[len(prefix):] if ingredient_id.startswith(prefix) else ""


Column = str | Callable[[Row], str]

# Output file → (columns that identify the exported table, output column → source column).
TABLES: dict[str, tuple[set[str], dict[str, Column]]] = {
    "datasets": (
        {"Database Country", "Publication date"},
        {"country": "Database Country", "name": "Dataset name", "publication_date": "Publication date"},
    ),
    "foods": (
        {"FoodEx2 code", "Food Type"},
        {
            "food_code": "Original food code",
            "recipe_id": "Recipe id",
            "name_original": "Original food name",
            "name_en": "English food name",
            "scientific_name": "Scientific name",
            "food_group_en": "English food group name",
            "food_group_original": "Original food group name",
            "foodex2_code": "FoodEx2 code",
            "foodex2_label": "FoodEx2 description",
            "food_type": "Food Type",
            "edible_portion_pct": "Edible portion in percentage",
            "density": "Density",
            "physical_state": "Physical state FoodEx2",
            "target_consumer": "Target consumer FoodEx2",
        },
    ),
    "food_names": (
        {"Name role", "Language"},
        {"food_code": "Original food code", "language": "Language", "role": "Name role", "name": "Food name"},
    ),
    "components": (
        {"English component name", "Original component name"},
        {
            "component_code": "Original component code",
            "name_en": "English component name",
            "name_original": "Original component name",
            "efsa_param_code": "Coded description of the parameter (Component Identifier)",
            "efsa_param_label": "Description of the parameter (Component Identifier)",
        },
    ),
    "values": (
        {"Value id", "Matrix Unit"},
        {
            "food_code": "Original food code",
            "component_code": "Original component code",
            "value": "Value",
            "unit": "Value Unit",
            "matrix_unit": "Matrix Unit",
            "value_type": "Value type",
            "acquisition_type": "Acquisition type",
            "method_type": "Method type",
            "quality": "Quality assessment value",
            "min_value": "Minimum Value",
            "max_value": "Maximum Value",
        },
    ),
    "retention_factors": (
        {"Factor id", "Retention factor"},
        {
            "factor_id": "Factor id",
            "recipe_id": "Recipe id",
            "food_code": "Original food code",
            "component_code": "Original component code",
            "preparation_method": "Preparation Method",
            "retention_factor": "Retention factor",
        },
    ),
    "recipe_ingredients": (
        {"Ingredient id", "Weight yield factor"},
        {
            "ingredient_id": "Ingredient id",
            "recipe_id": "Recipe ID",
            "ingredient_food_code": ingredient_food_code,
            "ingredient_name": "Ingredient name",
            "ingredient_foodex2": "Ingredient FoodEx2",
            "amount": "Ingredient amount",
            "amount_unit": "Ingredient amount unit",
            "preparation_method": "Preparation method",
            "weight_yield_factor": "Weight yield factor",
            "water_yield_factor": "Yield factor for water",
            "fat_yield_factor": "Yield factor for fat",
        },
    ),
}


def read_export(path: Path) -> tuple[list[str], Iterator[tuple]]:
    sheet = load_workbook(path, read_only=True).active
    rows = sheet.iter_rows(min_row=HEADER_ROW, values_only=True)
    header = [re.sub(r"\s+", " ", str(c or "")).strip() for c in next(rows)]
    return header, rows


def table_of(header: list[str]) -> str | None:
    for name, (signature, _columns) in TABLES.items():
        if signature <= set(header):
            return name
    return None


def convert(path: Path, out_dir: Path, done: set[str]) -> None:
    header, rows = read_export(path)
    table = table_of(header)
    if table is None or table in done:
        log.warning("skip %s (%s)", path.name, f"second export of {table}" if table else "table not used")
        return
    columns = TABLES[table][1]
    kept = 0
    with gzip.open(out_dir / f"{table}.csv.gz", "wt", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(["dataset", *columns])
        for cells in rows:
            row = {name: clean(cell) for name, cell in zip(header, cells)}
            slug = dataset_slug(row.get("Dataset name", ""))
            if slug is None:
                continue
            writer.writerow([slug, *(src(row) if callable(src) else row[src] for src in columns.values())])
            kept += 1
    done.add(table)
    log.info("%s → %s.csv.gz (%d rows)", path.name, table, kept)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--export-dir", type=Path, required=True, help="folder holding the XLSX exports")
    parser.add_argument("--out-dir", type=Path, default=SNAPSHOT_DIR)
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    done: set[str] = set()
    for path in sorted(args.export_dir.glob("*.xlsx")):
        convert(path, args.out_dir, done)
    missing = set(TABLES) - done
    if missing:
        raise SystemExit(f"tables not found in {args.export_dir}: {sorted(missing)}")


if __name__ == "__main__":
    main()
