"""Unit tests for the EFSA food composition loader (no DB, no network)."""

import csv
import gzip

import pytest

from loaders.efsa_fcdb import (
    FRIDA_ENERGY_FILE,
    SNAPSHOT_DIR,
    batched,
    convert,
    fill_missing_energy,
    index_foods,
    nutrient_cell,
    read_energy_supplement,
    read_table,
    to_float,
    with_numbers,
)

ENERGY = "RF-00000080-NTR"
SODIUM = "RF-00000067-CHE"
VITAMIN_D = "RF-00000427-NTR"


def value_row(value: str, unit: str, matrix_unit: str = "Edible portion") -> dict[str, str]:
    return {"value": value, "unit": unit, "matrix_unit": matrix_unit}


def test_empty_and_non_numeric_cells_have_no_number():
    assert to_float("") is None
    assert to_float("<0.1") is None
    assert to_float("0.25") == 0.25


def test_value_in_the_column_unit_is_kept_as_is():
    assert convert(52.0, "Kilocalories/100 gram", "kcal") == 52.0
    assert convert(12.0, "Milligram/100 gram", "mg") == 12.0


def test_value_in_another_mass_unit_is_converted():
    assert convert(0.4, "Gram/100 gram", "mg") == pytest.approx(400.0)
    assert convert(250.0, "Microgram/100 gram", "mg") == pytest.approx(0.25)
    assert convert(0.002, "Milligram/100 gram", "ug") == pytest.approx(2.0)


def test_value_not_given_per_100_g_is_not_converted():
    assert convert(40.0, "Kilocalories/100 milliliter", "kcal") is None
    assert convert(3.0, "Milligram/unit", "mg") is None
    assert convert(3.0, "Gram/100 gram", "kcal") is None


def test_known_nutrient_becomes_a_column_value():
    assert nutrient_cell(value_row("52", "Kilocalories/100 gram"), ENERGY) == ("energy_kcal", 52.0)
    assert nutrient_cell(value_row("0.4", "Gram/100 gram"), SODIUM) == ("sodium_mg", pytest.approx(400.0))
    assert nutrient_cell(value_row("1.5", "Microgram/100 gram"), VITAMIN_D) == ("vitamin_d_ug", 1.5)


def test_rows_left_out_of_the_nutrient_columns():
    assert nutrient_cell(value_row("52", "Kilocalories/100 gram"), "RF-00000389-NTR") is None  # salt
    assert nutrient_cell(value_row("52", "Kilocalories/100 gram"), None) is None
    assert nutrient_cell(value_row("", "Gram/100 gram"), SODIUM) is None                      # trace
    assert nutrient_cell(value_row("52", "Kilocalories/100 gram", "Whole weight"), ENERGY) is None
    assert nutrient_cell(value_row("40", "Kilocalories/100 milliliter"), ENERGY) is None


def test_record_turns_empty_cells_into_nulls_and_numbers_into_floats():
    record = with_numbers({"dataset": "frida", "density": "1.03", "edible_portion_pct": "", "name_en": ""},
                          ("density", "edible_portion_pct"))

    assert record == {"dataset": "frida", "density": 1.03, "edible_portion_pct": None, "name_en": None}


def test_food_repeated_by_the_export_is_kept_once_first_row_wins():
    rows = [
        {"dataset": "ciqual", "food_code": "13159", "target_consumer": "Infant or toddler food"},
        {"dataset": "ciqual", "food_code": "13159", "target_consumer": "Infant food, 6 – 12 months"},
        {"dataset": "nevo", "food_code": "13159", "target_consumer": ""},
    ]

    foods = index_foods(rows)

    assert list(foods) == [("ciqual", "13159"), ("nevo", "13159")]
    assert foods[("ciqual", "13159")]["target_consumer"] == "Infant or toddler food"


def test_batches_keep_every_record_in_order():
    assert list(batched(({"n": i} for i in range(5)), size=2)) == [
        [{"n": 0}, {"n": 1}], [{"n": 2}, {"n": 3}], [{"n": 4}],
    ]


def test_reads_a_gzip_csv_table(tmp_path):
    with gzip.open(tmp_path / "foods.csv.gz", "wt", encoding="utf-8", newline="") as fh:
        csv.writer(fh).writerows([["dataset", "food_code"], ["nevo", "1"]])

    assert list(read_table(tmp_path, "foods")) == [{"dataset": "nevo", "food_code": "1"}]


def test_committed_snapshot_has_the_tables_the_loader_reads():
    tables = ("datasets", "foods", "food_names", "components", "values", "retention_factors",
              "recipe_ingredients")

    assert all((SNAPSHOT_DIR / f"{t}.csv.gz").exists() for t in tables)
    assert {row["dataset"] for row in read_table(SNAPSHOT_DIR, "datasets")} == {
        "ciqual", "nevo", "matvaretabellen", "livsmedelsverket", "frida", "fineli", "isgem", "crea",
    }


def test_a_danish_food_without_energy_takes_the_one_frida_publishes():
    # Arrange: the EFSA export of Frida carries no energy.
    foods = {("frida", "1"): {"dataset": "frida", "food_code": "1"}}

    # Act
    filled = fill_missing_energy(foods, {("frida", "1"): 38.5})

    # Assert
    assert filled == 1
    assert foods[("frida", "1")]["energy_kcal"] == 38.5


def test_an_energy_the_export_already_carries_is_kept():
    foods = {("frida", "1"): {"dataset": "frida", "food_code": "1", "energy_kcal": 40.0}}

    filled = fill_missing_energy(foods, {("frida", "1"): 38.5})

    assert filled == 0
    assert foods[("frida", "1")]["energy_kcal"] == 40.0


def test_a_food_the_supplement_does_not_know_stays_without_energy():
    foods = {("frida", "9999"): {"dataset": "frida", "food_code": "9999"}}

    filled = fill_missing_energy(foods, {("frida", "1"): 38.5})

    assert filled == 0
    assert foods[("frida", "9999")].get("energy_kcal") is None


def test_the_frida_supplement_ships_with_the_code():
    energies = read_energy_supplement(FRIDA_ENERGY_FILE)

    assert energies[("frida", "1")] == pytest.approx(38.46, abs=0.01)  # Strawberry, raw
    assert len(energies) > 1300
