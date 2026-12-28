"""An impossible Open Food Facts nutrient value is unknown, not a high one."""
import pandas as pd
import pytest

from loaders.off import NUTRIENT_COLS, NUTRIENT_RANGES, plausible_nutrients, products_to_store


def _export(*products: dict) -> pd.DataFrame:
    """Rows as the loader reads them: every column of the table, all of them text."""
    columns = ["code", "product_name", "quantity", "serving_quantity", "alcohol_vol_pct", *NUTRIENT_COLS]
    return pd.DataFrame(list(products), columns=columns, dtype=str)


def test_every_nutrient_column_has_a_range():
    assert set(NUTRIENT_RANGES) == set(NUTRIENT_COLS)


@pytest.mark.parametrize("column, highest", [
    ("energy_kcal_100g", 910.0), ("proteins_100g", 100.0), ("fat_100g", 100.0),
    ("carbohydrates_100g", 100.0), ("fiber_100g", 100.0), ("sugars_100g", 100.0),
    ("salt_100g", 100.0), ("sodium_100g", 40.0),
])
def test_a_value_outside_its_range_is_left_empty_not_clamped(column, highest):
    published = pd.DataFrame({column: [0.0, highest, highest + 0.1, -0.1, 8.56e47, float("inf"), None]})

    kept = plausible_nutrients(published)[column]

    assert kept[:2].tolist() == [0.0, highest]
    assert kept[2:].isna().all()
    assert published[column][4] == 8.56e47  # the input is not modified


def test_the_other_values_of_the_product_are_kept():
    stored = products_to_store(_export(
        {"code": "4009900415934", "product_name": "Orbit", "energy_kcal_100g": "55", "fat_100g": "8.56e47"},
    )).iloc[0]

    assert stored["energy_kcal_100g"] == 55.0
    assert pd.isna(stored["fat_100g"])
    assert stored["product_name"] == "Orbit"


def test_a_product_with_only_impossible_values_is_still_written_over_its_old_row():
    stored = products_to_store(_export({"code": "1", "fat_100g": "250"}, {"code": "2"}))

    assert list(stored["code"]) == ["1"]
    assert stored[NUTRIENT_COLS].isna().all(axis=None)
