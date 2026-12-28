"""Build snapshots/frida_6_1/energy.csv.gz from the Danish Food Composition Database.

The EFSA export of the Danish table carries every nutrient except energy, so the EFSA loader
takes it from the table DTU publishes itself (same food ids):

    The Danish Food Composition Database, version 6.1 — https://doi.org/10.11583/DTU.32312844
    file FCDB_6.1_Dataset.xlsx, sheet Data_Table, parameter 356 "Energy (kcal)"

Usage:
    python scripts/build_frida_energy_snapshot.py PATH/TO/FCDB_6.1_Dataset.xlsx
"""
from __future__ import annotations

import argparse
import csv
import gzip
import logging
from pathlib import Path

import openpyxl

log = logging.getLogger(__name__)

OUTPUT = Path(__file__).resolve().parent.parent / "snapshots" / "frida_6_1" / "energy.csv.gz"
SHEET = "Data_Table"
HEADER_ROWS = 4          # Danish name, English name, unit, parameter id
FOOD_NAME_COLUMN = 1     # English food name
FOOD_ID_COLUMN = 2       # also holds the row labels of the header
ENERGY_KCAL_PARAMETER = "356"


def read_energies(xlsx: Path) -> list[tuple[str, str, float]]:
    """(food id, English name, kcal per 100 g) for every food that has an energy."""
    workbook = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    rows = workbook[SHEET].iter_rows(values_only=True)
    header = [next(rows) for _ in range(HEADER_ROWS)]
    energy_column = [str(cell) for cell in header[-1]].index(ENERGY_KCAL_PARAMETER)
    energies = []
    for row in rows:
        try:
            energies.append((str(int(row[FOOD_ID_COLUMN])), str(row[FOOD_NAME_COLUMN]), float(row[energy_column])))
        except (TypeError, ValueError):
            continue  # a food without energy, or a blank line
    return energies


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("xlsx", type=Path)
    args = parser.parse_args()

    energies = sorted(read_energies(args.xlsx), key=lambda e: int(e[0]))
    if not energies:
        raise SystemExit(f"no energy found in {args.xlsx}")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(OUTPUT, "wt", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["dataset", "food_code", "name_en", "energy_kcal"])
        writer.writerows(("frida", code, name, round(kcal, 2)) for code, name, kcal in energies)
    log.info("Wrote %d foods to %s", len(energies), OUTPUT)


if __name__ == "__main__":
    main()
