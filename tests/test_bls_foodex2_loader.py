"""Unit tests for the BLS 4.0 FoodEx2 loader parsing logic (no DB, no network)."""

from loaders.bls_foodex2 import read_records, row_to_record


def test_raw_food_has_a_base_term_and_no_process():
    record = row_to_record({"subject_id": "C352000", "object_id": "A003D", "object_label": "Rice"})

    assert record == {"bls_code": "C352000", "foodex2_code": "A003D", "base_term": "A003D",
                      "process": None, "foodex2_label": "Rice"}


def test_cooked_food_keeps_its_facets_and_exposes_the_process():
    record = row_to_record({"subject_id": "C352032", "object_id": "A003D#F04.A0F4S$F28.A07GL"})

    assert record["base_term"] == "A003D"
    assert record["process"] == "A07GL"
    assert record["foodex2_code"] == "A003D#F04.A0F4S$F28.A07GL"


def test_row_without_code_is_skipped():
    assert row_to_record({"subject_id": "C352000", "object_id": ""}) is None


def test_reads_the_semicolon_sssom_file_with_a_bom(tmp_path):
    path = tmp_path / "sssom.csv"
    path.write_text(
        "\ufeffsubject_id;subject_label_de;subject_label;object_id;object_label;mapping_justification\n"
        "C352000;Reis;White rice raw;A003D;Rice;semapv:ManualMappingCuration\n",
        encoding="utf-8",
    )

    assert [r["bls_code"] for r in read_records(path)] == ["C352000"]
