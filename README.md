# Pocket Nutrition Data

Downloads public nutrition datasets and loads them into PostgreSQL. Single source of truth for raw nutritional data — `pocket-nutrition/ingest` and `pocket-nutrition/api` read from these tables directly.

## Sources

| Source | Country | Tables | File | Updated |
|--------|---------|--------|------|---------|
| Ciqual 2025 (ANSES) | France | `ciqual_foods` | XLS | New release |
| Open Food Facts | International | `off_products` | CSV | Monthly |
| McCance & Widdowson 2021 | United Kingdom | `mccance_foods` | XLSX | New release |
| BLS 4.0 (Max Rubner-Institut) | Germany | `bls_foods` | XLSX | New release |
| FoodEx2 codes of BLS 4.0 | Germany | `bls_foodex2` | CSV | New release |
| USDA FNDDS 2024 | United States | `usda_foods` | JSON | New release |
| USDA Foundation Foods 2024 | United States | `usda_foundation_foods` | JSON | New release |
| USDA SR Legacy 2018 | United States | `usda_sr_foods`, `usda_sr_food_portions` | JSON | Final version |
| USDA Cooking Yields for Meat and Poultry 2014 | United States | `usda_cooking_yields` | XLSX | New release |
| EFSA Food Composition Database 2026 | Eight European countries | `efsa_fcdb_*` | CSV | New release |
| EFSA Dietary Reference Values | European Union | `efsa_drv_values` | JSON | New release |

"File" is the format each publisher provides, once unzipped. Every source is downloaded when it is
loaded, except the EFSA Food Composition Database: its files are in this repository, with the licence of
each country, in [snapshots/efsa_fcdb_2026](snapshots/efsa_fcdb_2026/README.md).

BLS data: Max Rubner-Institut (2025): Bundeslebensmittelschlüssel (BLS), Version 4.0 — Deutsche
Nährstoffdatenbank. Karlsruhe. DOI: 10.25826/Data20251217-134202-0. Licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

## Quick start

```bash
pip install -r requirements.txt

# Load only Ciqual (recommended — smallest source, fastest to verify)
python main.py --loader ciqual

# Load all sources
python main.py

# Force re-download (bypass cache)
python main.py --loader ciqual --force

# Run tests
pytest tests/
```

Available `--loader` values: `ciqual`, `off`, `mccance`, `usda`,
`usda_foundation`, `usda_sr`, `usda_cooking_yields`, `efsa_drv`,
`bls`, `bls_foodex2`, `efsa_fcdb`.

## Environment variables

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | `postgresql://pocket_nutrition:pocket_nutrition@postgresql:5432/pocket_nutrition` | PostgreSQL DSN |
| `DOWNLOAD_DIR` | `/data/raw` | Local cache for downloaded files |
| `MIN_FREE_DISK_GB` | unset | Loads refuse to start when less than this is free on the disk; no check while unset |

## Deployment

No deployment manifests are included in this repository — bring your own
(Docker Compose, Kubernetes, etc.). A `Dockerfile` is provided as a starting
point.

## Architecture

```
main.py                     # CLI — runs one or all loaders
loaders/
  base.py                   # BaseLoader: idempotent download + abstract load()
  ciqual.py                 # CiqualLoader           → ciqual_foods (XLS, French locale)
  off.py                    # OffLoader              → off_products (CSV, chunked)
  mccance.py                # McCanceLoader          → mccance_foods (XLSX)
  usda.py                   # UsdaLoader             → usda_foods (FNDDS survey, JSON)
  usda_foundation.py        # UsdaFoundationLoader   → usda_foundation_foods (JSON)
  usda_sr.py                # UsdaSrLoader           → usda_sr_foods / usda_sr_food_portions (JSON)
  usda_cooking_yields.py    # UsdaCookingYieldsLoader → usda_cooking_yields (XLSX)
  bls.py                    # BlsLoader              → bls_foods (XLSX)
  bls_foodex2.py            # BlsFoodEx2Loader       → bls_foodex2 (CSV)
  efsa_drv.py               # EfsaDrvLoader          → efsa_drv_values (JSON)
  efsa_fcdb.py              # EfsaFcdbLoader         → efsa_fcdb_* (CSV from snapshots/)
db/
  models.py                 # SQLAlchemy ORM models
  connection.py             # engine / session factory
```

All loaders are idempotent (`INSERT … ON CONFLICT DO UPDATE`) and safe to re-run.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for dev setup, testing, and how to add
a new data source loader.

## License

AGPL-3.0 — see [LICENSE](LICENSE).
