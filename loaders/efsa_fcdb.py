"""EFSA EU Food Composition Database 2026 — loader of the national datasets we may reuse.

EFSA gathers the food composition tables of European countries in one harmonised model: every
food carries a FoodEx2 code, every component an EFSA parameter code, and some datasets add
retention factors (Finland, Norway), recipe yield factors (Sweden), edible portions and densities.

The database has no download URL (the dashboard exports one XLSX per table), so this repository
stores a snapshot: `snapshots/efsa_fcdb_2026/*.csv.gz`, built by
`scripts/build_efsa_fcdb_snapshot.py` from a hand-made export and restricted to the eight
datasets whose provider allows reuse (FR, NL, NO, SE, DK, FI, IS, IT). Attribution and licences:
`snapshots/efsa_fcdb_2026/README.md`.

The export of the Danish table (Frida) carries every nutrient except energy: it is filled from
the table DTU publishes itself, `snapshots/frida_6_1/energy.csv.gz` (same food ids).

Each load replaces the seven efsa_fcdb_* tables in one transaction: a failed load keeps the
previous data, and a food a provider withdraws disappears.
"""

from __future__ import annotations

import csv
import gzip
import logging
from pathlib import Path
from typing import Iterable, Iterator

from sqlalchemy import delete, insert

from db.connection import engine
from db.models import (
    EfsaFcdbComponent,
    EfsaFcdbDataset,
    EfsaFcdbFood,
    EfsaFcdbFoodName,
    EfsaFcdbRecipeIngredient,
    EfsaFcdbRetentionFactor,
    EfsaFcdbValue,
    init_db,
)
from loaders.base import BaseLoader

log = logging.getLogger(__name__)

SNAPSHOT_DIR = Path(__file__).resolve().parent.parent / "snapshots" / "efsa_fcdb_2026"
FRIDA_ENERGY_FILE = SNAPSHOT_DIR.parent / "frida_6_1" / "energy.csv.gz"
BATCH_SIZE = 5000
EDIBLE_PORTION = "Edible portion"

# EFSA parameter code → (efsa_fcdb_foods column, unit of that column).
# The parameter code is the harmonised one: national codes differ (Ciqual calls vitamin A "RE").
NUTRIENT_PARAMS: dict[str, tuple[str, str]] = {
    "RF-00000080-NTR": ("energy_kcal", "kcal"),
    "RF-00000433-NTR": ("water_g", "g"),
    "RF-00000374-NTR": ("protein_g", "g"),
    "RF-00000086-NTR": ("fat_g", "g"),
    "RF-00000042-NTR": ("carbohydrate_g", "g"),
    "RF-00000407-NTR": ("sugars_g", "g"),
    "RF-00000284-NTR": ("fibre_g", "g"),
    "RF-00000278-NTR": ("saturated_fat_g", "g"),
    "RF-00000269-NTR": ("monounsaturated_fat_g", "g"),
    "RF-00000274-NTR": ("polyunsaturated_fat_g", "g"),
    "RF-00000052-NTR": ("cholesterol_mg", "mg"),
    "RF-00000067-CHE": ("sodium_mg", "mg"),
    "RF-00000053-CHE": ("potassium_mg", "mg"),
    "RF-00000007-CHE": ("calcium_mg", "mg"),
    "RF-00000060-CHE": ("magnesium_mg", "mg"),
    "RF-00000031-CHE": ("phosphorus_mg", "mg"),
    "RF-00000164-CHE": ("iron_mg", "mg"),
    "RF-00000205-CHE": ("zinc_mg", "mg"),
    "RF-00000423-NTR": ("vitamin_a_ug", "ug"),
    "RF-00000427-NTR": ("vitamin_d_ug", "ug"),
    "RF-00000426-NTR": ("vitamin_c_mg", "mg"),
    "RF-00000425-NTR": ("vitamin_b6_mg", "mg"),
    "RF-00000424-NTR": ("vitamin_b12_ug", "ug"),
    "RF-00000349-NTR": ("niacin_mg", "mg"),
    "RF-00000007-NTR": ("alcohol_g", "g"),
}

# Published unit → (unit, amount of that unit in one published unit). Only values per 100 g are
# pivoted: per 100 ml, per unit and per pack stay in efsa_fcdb_values.
_PUBLISHED_UNITS: dict[str, tuple[str, float]] = {
    "Kilocalories/100 gram": ("kcal", 1.0),
    "Gram/100 gram": ("g", 1.0),
    "Milligram/100 gram": ("mg", 1.0),
    "Microgram/100 gram": ("ug", 1.0),
}
_IN_GRAMS = {"g": 1.0, "mg": 1e-3, "ug": 1e-6}

_FOOD_NUMBERS = ("edible_portion_pct", "density")
_VALUE_NUMBERS = ("value", "min_value", "max_value")
_INGREDIENT_NUMBERS = ("amount", "weight_yield_factor", "water_yield_factor", "fat_yield_factor")


def to_float(text: str | None) -> float | None:
    """"" → None; a value that is not a number ("<0.1") → None rather than a failed load."""
    if text is None or text == "":
        return None
    try:
        return float(text)
    except ValueError:
        return None


def convert(value: float, published_unit: str, target_unit: str) -> float | None:
    """A value in its published unit → the unit of the nutrient column; None when not per 100 g."""
    known = _PUBLISHED_UNITS.get(published_unit)
    if known is None:
        return None
    unit, _ = known
    if unit == target_unit:
        return value
    if unit in _IN_GRAMS and target_unit in _IN_GRAMS:
        return value * _IN_GRAMS[unit] / _IN_GRAMS[target_unit]
    return None


def with_numbers(row: dict[str, str], numeric: Iterable[str]) -> dict:
    """CSV row → record: "" becomes None and the numeric columns become floats."""
    record: dict = {key: (value if value != "" else None) for key, value in row.items()}
    for key in numeric:
        record[key] = to_float(row.get(key))
    return record


def index_foods(rows: Iterable[dict[str, str]]) -> dict[tuple[str, str], dict]:
    """Food rows → records by (dataset, food code).

    The export repeats a food once per target-consumer facet (26 infant foods): the first row,
    the most general one, is kept.
    """
    foods: dict[tuple[str, str], dict] = {}
    for row in rows:
        foods.setdefault((row["dataset"], row["food_code"]), with_numbers(row, _FOOD_NUMBERS))
    return foods


def nutrient_cell(value_row: dict[str, str], param_code: str | None) -> tuple[str, float] | None:
    """One value row → (nutrient column, converted value); None when the row is not pivoted."""
    target = NUTRIENT_PARAMS.get(param_code or "")
    if target is None or value_row.get("matrix_unit") != EDIBLE_PORTION:
        return None
    value = to_float(value_row.get("value"))
    if value is None:
        return None
    column, unit = target
    converted = convert(value, value_row.get("unit", ""), unit)
    return None if converted is None else (column, converted)


def read_energy_supplement(path: Path) -> dict[tuple[str, str], float]:
    """Energy in kcal per 100 g by (dataset, food code), from a provider's own table."""
    with gzip.open(path, "rt", encoding="utf-8", newline="") as fh:
        return {
            (row["dataset"], row["food_code"]): kcal
            for row in csv.DictReader(fh)
            if (kcal := to_float(row["energy_kcal"])) is not None
        }


def fill_missing_energy(foods: dict[tuple[str, str], dict], energies: dict[tuple[str, str], float]) -> int:
    """Give a food the supplement's energy when the export has none; return how many were filled."""
    filled = 0
    for key, food in foods.items():
        if food.get("energy_kcal") is None and key in energies:
            food["energy_kcal"] = energies[key]
            filled += 1
    return filled


def read_table(directory: Path, table: str) -> Iterator[dict[str, str]]:
    with gzip.open(directory / f"{table}.csv.gz", "rt", encoding="utf-8", newline="") as fh:
        yield from csv.DictReader(fh)


def batched(records: Iterable[dict], size: int = BATCH_SIZE) -> Iterator[list[dict]]:
    batch: list[dict] = []
    for record in records:
        batch.append(record)
        if len(batch) >= size:
            yield batch
            batch = []
    if batch:
        yield batch


class EfsaFcdbLoader(BaseLoader):
    name = "EFSA FCDB 2026"
    filename = "efsa_fcdb_2026"
    url = "https://www.efsa.europa.eu/en/microstrategy/food-composition-data-2026"

    def _download(self, force: bool) -> Path:
        # Nothing to download: the snapshot ships with the code (see the module docstring).
        if not (SNAPSHOT_DIR / "foods.csv.gz").exists():
            raise FileNotFoundError(f"[{self.name}] snapshot not found in {SNAPSHOT_DIR}")
        return SNAPSHOT_DIR

    def load(self, path: Path) -> None:
        init_db()
        components = [with_numbers(row, ()) for row in read_table(path, "components")]
        params = {(c["dataset"], c["component_code"]): c["efsa_param_code"] for c in components}
        foods = index_foods(read_table(path, "foods"))
        if not foods or not components:
            raise ValueError(f"[{self.name}] empty snapshot in {path}")

        counts: dict[str, int] = {}
        with engine.begin() as conn:
            for model in (EfsaFcdbValue, EfsaFcdbRetentionFactor, EfsaFcdbRecipeIngredient,
                          EfsaFcdbFoodName, EfsaFcdbComponent, EfsaFcdbFood, EfsaFcdbDataset):
                conn.execute(delete(model))

            def store(model, records: Iterable[dict]) -> None:
                total = 0
                for batch in batched(records):
                    conn.execute(insert(model), batch)
                    total += len(batch)
                counts[model.__tablename__] = total

            def values() -> Iterator[dict]:
                for row in read_table(path, "values"):
                    key = (row["dataset"], row["food_code"])
                    cell = nutrient_cell(row, params.get((row["dataset"], row["component_code"])))
                    if cell is not None and key in foods:
                        foods[key][cell[0]] = cell[1]
                    yield with_numbers(row, _VALUE_NUMBERS)

            store(EfsaFcdbDataset, (with_numbers(r, ()) for r in read_table(path, "datasets")))
            store(EfsaFcdbComponent, components)
            store(EfsaFcdbValue, values())  # also fills the nutrient columns of `foods`
            filled = fill_missing_energy(foods, read_energy_supplement(FRIDA_ENERGY_FILE))
            log.info("[%s] energy taken from the Danish table for %d foods", self.name, filled)
            nutrient_columns = {column for column, _unit in NUTRIENT_PARAMS.values()}
            store(EfsaFcdbFood, ({**dict.fromkeys(nutrient_columns), **f} for f in foods.values()))
            store(EfsaFcdbFoodName, (with_numbers(r, ()) for r in read_table(path, "food_names")))
            store(EfsaFcdbRetentionFactor,
                  (with_numbers(r, ("retention_factor",)) for r in read_table(path, "retention_factors")))
            store(EfsaFcdbRecipeIngredient,
                  (with_numbers(r, _INGREDIENT_NUMBERS) for r in read_table(path, "recipe_ingredients")))

        for table, total in counts.items():
            log.info("[%s] %s: %d rows", self.name, table, total)
