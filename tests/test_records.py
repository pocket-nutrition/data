"""Unit tests for the DataFrame → rows conversion shared by the loaders (no DB, no network)."""

import pandas as pd

from loaders.base import records_without_nan


def test_a_missing_number_becomes_none_not_nan():
    # Arrange: a numeric column with a hole stays float64, which cannot hold None.
    df = pd.DataFrame({"code": ["a", "b"], "energy_kcal": [120.0, float("nan")]})

    # Act
    rows = records_without_nan(df)

    # Assert
    assert rows == [{"code": "a", "energy_kcal": 120.0}, {"code": "b", "energy_kcal": None}]


def test_a_missing_text_becomes_none():
    df = pd.DataFrame({"code": ["a"], "name": [None], "energy_kcal": [1.0]})

    rows = records_without_nan(df)

    assert rows == [{"code": "a", "name": None, "energy_kcal": 1.0}]


def test_an_empty_frame_gives_no_rows():
    assert records_without_nan(pd.DataFrame({"code": []})) == []
