"""FoodEx2 codes of the BLS 4.0 foods — loader.

The Max Rubner-Institut assigned an EFSA FoodEx2 code by hand to each of the 7,140 BLS 4.0 foods
and published the result as an SSSOM mapping table (semicolon-separated CSV):
Sandfuchs, K., Zitzmann, L. (2026), doi 10.5281/zenodo.25248857, v1.0, CC BY 4.0.

FoodEx2 gives Pocket Nutrition a published food classification and, through the
F28 process facet, an explicit raw/cooked pairing of BLS foods (`A003D` white rice,
`A003D#F28.A07GL` white rice boiled).
"""

from __future__ import annotations

import csv
import logging
import re
from pathlib import Path

from sqlalchemy.dialects.postgresql import insert

from db.connection import engine
from db.models import BlsFoodEx2, init_db
from loaders.base import BaseLoader

log = logging.getLogger(__name__)

BLS_FOODEX2_URL = (
    "https://zenodo.org/api/records/25248857/files/FoodEx2_BLSv4.0_SSSOM_v1.0.csv/content"
)
_PROCESS_FACET = re.compile(r"F28\.([A-Z0-9]+)")


def row_to_record(row: dict[str, str]) -> dict | None:
    """One SSSOM row → one bls_foodex2 record; None for a row without a code."""
    bls_code = (row.get("subject_id") or "").strip()
    code = (row.get("object_id") or "").strip()
    if not bls_code or not code:
        return None
    process = _PROCESS_FACET.search(code)
    return {
        "bls_code": bls_code,
        "foodex2_code": code,
        "base_term": code.split("#", 1)[0],
        "process": process.group(1) if process else None,
        "foodex2_label": (row.get("object_label") or "").strip() or None,
    }


def read_records(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = csv.DictReader(fh, delimiter=";")
        return [r for r in (row_to_record(row) for row in rows) if r]


class BlsFoodEx2Loader(BaseLoader):
    name = "BLS 4.0 FoodEx2"
    filename = "FoodEx2_BLSv4.0_SSSOM_v1.0.csv"
    url = BLS_FOODEX2_URL

    def load(self, path: Path) -> None:
        init_db()
        records = read_records(path)
        log.info("[%s] parsed %d codes", self.name, len(records))
        fields = [c for c in records[0] if c != "bls_code"]
        with engine.connect() as conn:
            for start in range(0, len(records), 1000):
                stmt = insert(BlsFoodEx2).values(records[start:start + 1000])
                stmt = stmt.on_conflict_do_update(
                    index_elements=["bls_code"],
                    set_={c: stmt.excluded[c] for c in fields},
                )
                conn.execute(stmt)
            conn.commit()
        log.info("[%s] upserted %d codes", self.name, len(records))
