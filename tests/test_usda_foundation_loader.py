"""Unit tests for the USDA Foundation Foods nutrient extraction (no DB, no network)."""

from loaders.usda_foundation import _extract_nutrients


def _nutrient(nutrient_id: int, amount: float) -> dict:
    return {"nutrient": {"id": nutrient_id}, "amount": amount}


def test_energy_is_read_from_the_plain_energy_nutrient():
    nutrients = _extract_nutrients([_nutrient(1008, 620), _nutrient(1003, 20.4)])

    assert nutrients["energy_kcal"] == 620
    assert nutrients["protein_g"] == 20.4


def test_energy_falls_back_to_the_atwater_specific_value():
    # Pistachio nuts, raw (fdc 2515379): no nutrient 1008, energy under 2047 and 2048.
    nutrients = _extract_nutrients([_nutrient(2047, 598), _nutrient(2048, 561), _nutrient(1004, 45.0)])

    assert nutrients["energy_kcal"] == 561


def test_energy_falls_back_to_the_atwater_general_value_when_it_is_the_only_one():
    nutrients = _extract_nutrients([_nutrient(2047, 196), _nutrient(1004, 18.0)])

    assert nutrients["energy_kcal"] == 196


def test_plain_energy_wins_over_the_atwater_values():
    nutrients = _extract_nutrients([_nutrient(2048, 561), _nutrient(1008, 570)])

    assert nutrients["energy_kcal"] == 570


def test_a_food_without_any_energy_nutrient_has_no_energy():
    nutrients = _extract_nutrients([_nutrient(1003, 1.0)])

    assert nutrients.get("energy_kcal") is None
