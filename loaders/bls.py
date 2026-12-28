"""Bundeslebensmittelschlüssel (BLS) 4.0 loader — German national food composition database.

Publisher: Max Rubner-Institut, Karlsruhe. Licence: CC BY 4.0. Citation required on use:
  Max Rubner-Institut (2025): Bundeslebensmittelschlüssel (BLS), Version 4.0 —
  Deutsche Nährstoffdatenbank. Karlsruhe. DOI: 10.25826/Data20251217-134202-0

The download is a zip holding BLS_4_0_Daten_2025_DE.xlsx: one sheet, 7,140 foods. Columns A–C are
the BLS code, the German name and the English name; then every nutrient takes three columns
(value per 100 g edible portion, data origin, reference). Headers read
"<CODE> <German name> [<unit>/100g]", e.g. "VITB6 Vitamin B6 [µg/100g]".

Non-numeric values: "-" or empty = unknown (NULL, never zero); "TR", "<LOD", "<LOQ" = trace
(stored as 0.0, the same convention as the Ciqual loader's "traces").
"""

import logging
import re
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import openpyxl
from sqlalchemy.dialects.postgresql import insert

from db.connection import engine
from db.models import BlsFood, init_db
from loaders.base import BaseLoader

log = logging.getLogger(__name__)

# The download page appends this token to every file link; without it the server refuses.
BLS_URL = (
    "https://www.blsdb.de/assets/uploads/BLS_4_0_2025_DE.zip"
    "?token=8TLM-VFBU-VRS1-QJ2P-U1E2-5SK8-8FV0-TMMP"
)
DATA_FILE_PATTERN = re.compile(r"BLS_.*_Daten_.*\.xlsx$")

# ORM field → (BLS component code, unit the ORM field is stored in)
COMPONENTS: Dict[str, Tuple[str, str]] = {
    "energy_kj": ("ENERCJ", "kJ"),
    "energy_kcal": ("ENERCC", "kcal"),
    "water_g": ("WATER", "g"),
    "protein_g": ("PROT625", "g"),
    "fat_g": ("FAT", "g"),
    "carbohydrate_g": ("CHO", "g"),
    "sugars_g": ("SUGAR", "g"),
    "fibre_g": ("FIBT", "g"),
    "saturated_fat_g": ("FASAT", "g"),
    "monounsaturated_fat_g": ("FAMS", "g"),
    "polyunsaturated_fat_g": ("FAPU", "g"),
    "cholesterol_mg": ("CHORL", "mg"),
    "sodium_mg": ("NA", "mg"),
    "potassium_mg": ("K", "mg"),
    "calcium_mg": ("CA", "mg"),
    "magnesium_mg": ("MG", "mg"),
    "phosphorus_mg": ("P", "mg"),
    "iron_mg": ("FE", "mg"),
    "zinc_mg": ("ZN", "mg"),
    "vitamin_a_ug": ("VITA", "µg"),
    "vitamin_d_ug": ("VITD", "µg"),
    "vitamin_c_mg": ("VITC", "mg"),
    "vitamin_b6_mg": ("VITB6", "mg"),
    "vitamin_b12_ug": ("VITB12", "µg"),
    "niacin_mg": ("NIA", "mg"),
    "alcohol_g": ("ALC", "g"),
}

# Factor to multiply a value in the source unit by to get the target unit.
UNIT_FACTORS: Dict[Tuple[str, str], float] = {
    ("g", "g"): 1.0, ("mg", "mg"): 1.0, ("µg", "µg"): 1.0, ("kJ", "kJ"): 1.0, ("kcal", "kcal"): 1.0,
    ("µg", "mg"): 0.001, ("mg", "µg"): 1000.0, ("mg", "g"): 0.001, ("g", "mg"): 1000.0,
}
TRACE_MARKERS = {"TR", "<LOD", "<LOQ", "<LOD or <LOQ"}
HEADER = re.compile(r"^(?P<code>\S+) .*\[(?P<unit>[^/\]]+)/100g\]$")


def parse_value(raw: object) -> Optional[float]:
    """A BLS cell → float, 0.0 for a trace, None for unknown."""
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    text = str(raw).strip()
    if text in TRACE_MARKERS:
        return 0.0
    try:
        return float(text.replace(",", "."))
    except ValueError:
        return None


def build_column_map(header: List[str]) -> Dict[str, Tuple[int, float]]:
    """ORM field → (column index of the value, unit conversion factor). Fails on a missing column."""
    by_code: Dict[str, Tuple[int, str]] = {}
    for i, name in enumerate(header):
        m = HEADER.match(str(name or "").strip())
        if m:
            by_code[m["code"]] = (i, m["unit"])
    mapping: Dict[str, Tuple[int, float]] = {}
    for field, (code, target_unit) in COMPONENTS.items():
        if code not in by_code:
            raise RuntimeError(f"[bls] component {code} not found in the data file header")
        index, unit = by_code[code]
        factor = UNIT_FACTORS.get((unit, target_unit))
        if factor is None:
            raise RuntimeError(f"[bls] {code}: cannot convert {unit} to {target_unit}")
        mapping[field] = (index, factor)
    return mapping


def row_to_record(row: tuple, columns: Dict[str, Tuple[int, float]]) -> Optional[dict]:
    code = str(row[0] or "").strip()
    name_de = str(row[1] or "").strip()
    if not code or not name_de:
        return None
    record = {
        "bls_code": code,
        "name_de": name_de,
        "name_en": (str(row[2]).strip() or None) if row[2] is not None else None,
        "food_group": code[0],
    }
    for field, (index, factor) in columns.items():
        value = parse_value(row[index]) if index < len(row) else None
        record[field] = round(value * factor, 6) if value is not None else None
    return record


def read_records(xlsx: Path) -> List[dict]:
    sheet = openpyxl.load_workbook(xlsx, read_only=True, data_only=True).active
    rows = sheet.iter_rows(values_only=True)
    columns = build_column_map([str(c or "") for c in next(rows)])
    records = [r for r in (row_to_record(row, columns) for row in rows) if r]
    return list({r["bls_code"]: r for r in records}.values())


class BlsLoader(BaseLoader):
    name = "bls"
    filename = "bls_4_0_2025_de.zip"
    url = BLS_URL

    def load(self, path: Path) -> None:
        init_db()
        extract_dir = path.parent / "bls_4_0"
        with zipfile.ZipFile(path) as zf:
            members = [m for m in zf.namelist() if DATA_FILE_PATTERN.search(m)]
            if len(members) != 1:
                raise RuntimeError(f"[{self.name}] expected one data xlsx in the zip, found {members}")
            xlsx = Path(zf.extract(members[0], extract_dir))

        records = read_records(xlsx)
        log.info("[%s] parsed %d foods", self.name, len(records))

        fields = [c for c in records[0] if c != "bls_code"]
        with engine.connect() as conn:
            for start in range(0, len(records), 1000):
                stmt = insert(BlsFood).values(records[start:start + 1000])
                stmt = stmt.on_conflict_do_update(
                    index_elements=["bls_code"],
                    set_={c: stmt.excluded[c] for c in fields},
                )
                conn.execute(stmt)
            conn.commit()
        log.info("[%s] upserted %d foods", self.name, len(records))
