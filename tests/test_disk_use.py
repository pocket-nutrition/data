"""A load writes only what changed, and does not start on a disk that cannot take it."""
from collections import namedtuple

import pytest
from sqlalchemy.dialects import postgresql

from loaders import base
from loaders.off import write_changed_products

Usage = namedtuple("Usage", "total used free")


class _Loader(base.BaseLoader):
    name, filename, url = "sample", "sample.csv", "https://example.org/sample.csv"

    def __init__(self):
        self.steps = []

    def _download(self, force):
        self.steps.append("download")

    def load(self, path):
        self.steps.append("load")


@pytest.fixture
def disk(monkeypatch, tmp_path):
    monkeypatch.setattr(base, "DOWNLOAD_DIR", tmp_path / "raw")

    def _set(free_gb, minimum=None):
        monkeypatch.setattr(base.shutil, "disk_usage", lambda path: Usage(100e9, 0, free_gb * 1e9))
        if minimum is None:
            monkeypatch.delenv("MIN_FREE_DISK_GB", raising=False)
        else:
            monkeypatch.setenv("MIN_FREE_DISK_GB", minimum)

    return _set


def test_a_load_does_not_start_below_the_free_space_asked_for(disk):
    disk(free_gb=19.9, minimum="20")
    loader = _Loader()

    with pytest.raises(RuntimeError, match=r"19\.9 GB free.*20"):
        loader.run()
    assert loader.steps == []


@pytest.mark.parametrize("free_gb, minimum", [(20.0, "20"), (1.0, None)])
def test_a_load_starts_with_enough_space_or_without_a_minimum(disk, free_gb, minimum):
    disk(free_gb, minimum)
    loader = _Loader()

    loader.run()

    assert loader.steps == ["download", "load"]


class _Connection:
    def __init__(self):
        self.statements = []

    def execute(self, statement, rows=None):
        self.statements.append(str(statement.compile(dialect=postgresql.dialect())))
        return namedtuple("Result", "rowcount")(1)


def test_only_new_or_changed_products_reach_the_table():
    conn = _Connection()

    written = write_changed_products(conn, [{"code": "1", "fat_100g": 2.0}], ["code", "fat_100g"])

    upsert = conn.statements[-1]
    assert written == 1
    assert "NOT (EXISTS" in upsert
    assert "off_products.code = off_incoming.code" in upsert
    assert "off_products.fat_100g IS NOT DISTINCT FROM off_incoming.fat_100g" in upsert
    assert "ON CONFLICT (code) DO UPDATE SET fat_100g = excluded.fat_100g" in upsert
    # the comparison happens in a temporary table, which PostgreSQL does not write to its WAL
    assert any("CREATE TEMPORARY TABLE" in s for s in conn.statements)
