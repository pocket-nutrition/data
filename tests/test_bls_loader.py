"""Unit tests for the BLS 4.0 loader parsing logic (no DB, no network)."""

import pytest

from loaders.bls import COMPONENTS, build_column_map, parse_value, row_to_record


@pytest.mark.parametrize("raw, expected", [
    (12.5, 12.5),
    (0, 0.0),
    ("3,4", 3.4),
    ("TR", 0.0),
    ("<LOD", 0.0),
    ("<LOQ", 0.0),
    ("<LOD or <LOQ", 0.0),
    ("-", None),
    ("", None),
    (None, None),
])
def test_parse_value(raw, expected):
    assert parse_value(raw) == expected


def _header() -> list:
    """A header in the BLS layout: three identity columns, then value/origin/reference triples."""
    units = {"ENERCJ": "kJ", "ENERCC": "kcal", "CHORL": "mg", "NA": "mg", "K": "mg", "CA": "mg",
             "MG": "mg", "P": "mg", "FE": "mg", "ZN": "mg", "VITA": "µg", "VITD": "µg",
             "VITC": "mg", "VITB6": "µg", "VITB12": "µg", "NIA": "mg"}
    header = ["BLS Code", "Lebensmittelbezeichnung", "Food name"]
    for code, _ in COMPONENTS.values():
        header += [f"{code} Name [{units.get(code, 'g')}/100g]", f"{code} Datenherkunft",
                   f"{code} Referenz"]
    return header


def test_record_reads_names_group_and_converts_b6_from_micrograms():
    header = _header()
    columns = build_column_map(header)
    row = [None] * len(header)
    row[0:3] = ["G311032", "Blumenkohl gekocht", "Cauliflower boiled"]
    row[header.index("ENERCC Name [kcal/100g]")] = 21
    row[header.index("VITB6 Name [µg/100g]")] = 150
    row[header.index("VITC Name [mg/100g]")] = "-"
    record = row_to_record(tuple(row), columns)
    assert record["bls_code"] == "G311032"
    assert record["name_de"] == "Blumenkohl gekocht"
    assert record["name_en"] == "Cauliflower boiled"
    assert record["food_group"] == "G"
    assert record["energy_kcal"] == 21.0
    assert record["vitamin_b6_mg"] == pytest.approx(0.15)
    assert record["vitamin_c_mg"] is None


def test_missing_component_fails_loudly():
    header = [h for h in _header() if not h.startswith("FIBT ")]
    with pytest.raises(RuntimeError, match="FIBT"):
        build_column_map(header)
