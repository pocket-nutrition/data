# AGENTS.md

## What this project does

`pocket-nutrition/data` downloads public nutrition databases and loads them into PostgreSQL.  
It is the **single source of truth** for raw nutritional data across the platform — both `pocket-nutrition/ingest` (model training) and `pocket-nutrition/api` (cache fallback) read from these tables.

The sources, their tables and their formats are listed in [README.md](README.md#sources).

## Architecture

```
main.py              # CLI entry point — runs one or all loaders
loaders/
  base.py            # BaseLoader: download-if-missing + abstract load()
  off.py             # OffLoader            → off_products
  ciqual.py          # CiqualLoader         → ciqual_foods
  mccance.py         # McCanceLoader        → mccance_foods
  usda.py            # UsdaLoader           → usda_foods (FNDDS survey)
  usda_foundation.py # UsdaFoundationLoader → usda_foundation_foods (lab reference)
  usda_sr.py         # UsdaSrLoader         → usda_sr_foods (SR Legacy 2018)
  usda_cooking_yields.py # UsdaCookingYieldsLoader → usda_cooking_yields
  efsa_drv.py        # EfsaDrvLoader        → efsa_drv_values (reference intakes, snapshot)
  bls.py             # BlsLoader            → bls_foods
  bls_foodex2.py     # BlsFoodEx2Loader     → bls_foodex2
  efsa_fcdb.py       # EfsaFcdbLoader       → efsa_fcdb_* (from snapshots/)
db/
  models.py          # SQLAlchemy table definitions
  connection.py      # engine / session factory
tests/
```

**Key design rules:**
- All loaders are **idempotent**: they use `INSERT … ON CONFLICT DO UPDATE` — safe to re-run.
  Exception: `efsa_drv` is a small snapshot with no stable upstream row id, so it replaces the whole
  table in one transaction (rows EFSA withdraws disappear; a failed load keeps the previous data).
- Files are cached in `DOWNLOAD_DIR` (`/data/raw` in production). Re-download only when `--force` is passed.
- Adding a new source = create `loaders/<name>.py` extending `BaseLoader`, register in `main.py`.

## Commands

```bash
pip install -r requirements.txt

# Run all loaders
python main.py

# Run a single loader
python main.py --loader ciqual
python main.py --loader off

# Force re-download (refresh upstream data)
python main.py --force

# Run tests
pytest tests/

# Run a single test file
pytest tests/test_ciqual_loader.py
```

## Environment variables

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | `postgresql://pocket_nutrition:pocket_nutrition@postgresql:5432/pocket_nutrition` | PostgreSQL DSN |
| `DOWNLOAD_DIR` | `/data/raw` | Local cache for downloaded files |

## Deployment

No deployment manifests are included in this repository. Run the loaders as
a one-shot job (initial load) and, if you want automatic refreshes, a
scheduled job (e.g. a Kubernetes CronJob or a cron entry) — write manifests
appropriate to your own environment. A `Dockerfile` is provided as a
starting point.

**Notes:**
- Ciqual source is now XLS (ANSES removed the CSV). The loader uses `pd.read_excel` and requires `xlrd`.
- OFF downloader sends a `User-Agent` header to avoid S3 CDN 403 responses.
- OFF processing uses 50 K-row chunks to stay within memory limits.

## Adding a new data source

1. Create `loaders/<source>.py` extending `BaseLoader` — implement `load(path)`.
2. Add an entry to `ALL_LOADERS` in `main.py`.
3. Add the SQLAlchemy model in `db/models.py`.
4. Write tests in `tests/`.

## Key constraints

- All code in English.
- Loaders must be **idempotent** — always use `INSERT … ON CONFLICT DO UPDATE`, never plain INSERT.
- Cached files in `DOWNLOAD_DIR` must not be re-downloaded unless `--force` is passed.
- Do not add synchronous waits or polling loops; download failures should raise immediately.
- Never hard-code credentials — always use `DATABASE_URL` env var.

## Allowed without approval

- Implementing or improving a loader's `load()` method.
- Adding a new source loader (new file in `loaders/`, registered in `main.py`).
- Adding tests.
- Updating minor versions of existing dependencies.

## Requires approval

- Changing the PostgreSQL schema (`db/models.py`) — downstream consumers (`pocket-nutrition/ingest`, `pocket-nutrition/api`) depend on these table structures.
- Changing the `BaseLoader` interface.
- Adding new dependencies to `requirements.txt`.
- Modifying `Dockerfile`.
