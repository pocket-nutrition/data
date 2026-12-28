"""A few bad rows of the Open Food Facts export must not stop the whole load."""
import pandas as pd

from db.models import OffProduct
from loaders.off import one_row_per_barcode, without_nul_characters, without_oversized_text


def _chunk(**columns) -> pd.DataFrame:
    return pd.DataFrame(columns)


def test_a_quantity_the_column_cannot_hold_is_left_empty():
    chunk = _chunk(code=["1", "2", "3"], quantity=["500 g", "x" * 256, None])

    result = without_oversized_text(chunk)

    assert list(result["code"]) == ["1", "2", "3"]
    assert result["quantity"].iloc[0] == "500 g"
    assert result["quantity"].iloc[1:].isna().all()


def test_a_barcode_the_column_cannot_hold_drops_the_row():
    chunk = _chunk(code=["1", "9" * 65, "8" * 64], quantity=["1 L", "1 L", "1 L"])

    assert list(without_oversized_text(chunk)["code"]) == ["1", "8" * 64]


def test_every_limited_text_column_of_the_table_is_covered():
    limited = {c.name for c in OffProduct.__table__.columns if getattr(c.type, "length", None)}

    assert limited == {"code", "quantity"}


def test_a_barcode_listed_twice_keeps_its_last_row():
    chunk = _chunk(code=["1", "2", "1"], quantity=["500 g", "1 L", "750 g"])

    result = one_row_per_barcode(chunk)

    assert dict(zip(result["code"], result["quantity"])) == {"1": "750 g", "2": "1 L"}


def test_nul_characters_are_removed_from_the_texts_and_nothing_else_changes():
    chunk = _chunk(code=["1", "2"], product_name=["Bi\x00ère", None], energy_kcal_100g=[42.0, None])

    result = without_nul_characters(chunk)

    assert result["product_name"].iloc[0] == "Bière"
    assert result["product_name"].isna().tolist() == [False, True]
    assert result["energy_kcal_100g"].iloc[0] == 42.0
