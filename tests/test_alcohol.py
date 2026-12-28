"""Alcohol from every source that publishes it. No network, no PostgreSQL."""

import pandas as pd
import pytest
from sqlalchemy import create_engine, inspect, text

from db.models import (
    BlsFood, CiqualFood, McCanceFood, OffProduct, UsdaFood, UsdaFoundationFood, UsdaSrFood, init_db,
)
from loaders import bls, ciqual, mccance, off, usda, usda_foundation, usda_sr


@pytest.mark.parametrize("table", [CiqualFood, McCanceFood, UsdaFood, UsdaSrFood, BlsFood])
def test_reference_tables_store_alcohol_in_grams(table):
    assert "alcohol_g" in table.__table__.columns


def test_open_food_facts_stores_the_percentage_by_volume_as_published():
    assert off.COLUMN_MAP["alcohol_100g"] == "alcohol_vol_pct"
    assert "alcohol_100g" in off.COLUMNS
    assert "alcohol_vol_pct" in off.NUMERIC_COLS
    assert "alcohol_vol_pct" in OffProduct.__table__.columns


def test_alcohol_alone_does_not_make_an_open_food_facts_product_worth_importing():
    assert "alcohol_vol_pct" not in off.NUTRIENT_COLS


def test_an_impossible_open_food_facts_percentage_is_left_empty_not_clamped():
    published = pd.Series([8.4, 0.0, 100.0, 100.1, 840.0, -1.0, None])

    kept = off.plausible_alcohol(published)

    assert kept[:3].tolist() == [8.4, 0.0, 100.0]
    assert kept[3:].isna().all()
    assert published[4] == 840.0  # the input is not modified


def test_ciqual_reads_the_ethanol_column():
    assert ciqual.COLUMN_MAP["Alcool\n(éthanol)\n(g\n100 g)"] == "alcohol_g"
    assert "alcohol_g" in ciqual.NUTRIENT_COLS


def test_mccance_reads_the_alcohol_column():
    columns = ["Food Code", "Food Name", "Alcohol (g)", "Water (g)"]

    assert mccance._build_column_map(columns)["alcohol_g"] == "Alcohol (g)"
    assert "alcohol_g" in mccance.NUTRIENT_FIELDS


def test_bls_reads_the_ethanol_component():
    assert bls.COMPONENTS["alcohol_g"] == ("ALC", "g")


@pytest.mark.parametrize("loader", [usda, usda_sr])
def test_usda_reads_ethyl_alcohol(loader):
    nutrients = [{"nutrient": {"id": 1018}, "amount": 3.9}]

    assert loader._extract_nutrients(nutrients)["alcohol_g"] == 3.9


def test_usda_reads_ethyl_alcohol_by_its_old_number():
    assert usda._extract_nutrients([{"number": "221", "amount": 3.9}])["alcohol_g"] == 3.9


def test_usda_foundation_has_no_alcohol_to_read():
    # None of the 316 foods of the 2024-10 file lists nutrient 1018: a column would only hold NULL.
    assert 1018 not in usda_foundation.NUTRIENT_MAP
    assert "alcohol_g" not in UsdaFoundationFood.__table__.columns


@pytest.mark.parametrize("table, column", [
    (OffProduct, "alcohol_vol_pct"), (CiqualFood, "alcohol_g"), (McCanceFood, "alcohol_g"),
    (UsdaFood, "alcohol_g"), (UsdaSrFood, "alcohol_g"), (BlsFood, "alcohol_g"),
])
def test_an_existing_table_is_given_the_new_column(table, column):
    """Every table that gains a column must be in init_db's list, or its next load fails."""
    engine = create_engine("sqlite://")
    name = table.__tablename__
    key = next(iter(table.__table__.primary_key)).name
    with engine.begin() as conn:
        conn.execute(text(f"CREATE TABLE {name} ({key} TEXT PRIMARY KEY)"))

    from sqlalchemy import event

    # SQLite has no "ADD COLUMN IF NOT EXISTS": drop the clause, keep the statement.
    @event.listens_for(engine, "before_cursor_execute", retval=True)
    def _rewrite(conn, cursor, statement, parameters, context, executemany):
        return statement.replace("ADD COLUMN IF NOT EXISTS", "ADD COLUMN"), parameters

    init_db(engine)

    assert column in {c["name"] for c in inspect(engine).get_columns(name)}
