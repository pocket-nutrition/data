# EFSA EU Food Composition Database 2026 — snapshot

Source: European Food Safety Authority, *EU Food Composition Database*, 2026 dashboard
(<https://www.efsa.europa.eu/en/microstrategy/food-composition-data-2026>), exported table by
table on 2026-12-22 and filtered by `scripts/build_efsa_fcdb_snapshot.py`.

EFSA's legal notice authorises reuse "provided that EFSA is acknowledged as the source". The
database's own copyright notice adds that each national dataset stays under the licence of the
organisation that provided it. This snapshot therefore keeps only the eight datasets whose
provider allows redistribution, and anything built on it must credit both EFSA and the provider.

| `dataset` | Country | Provider and dataset | Terms |
|---|---|---|---|
| `ciqual` | France | Anses, Ciqual French food composition table 2025 | Licence Ouverte / Open Licence |
| `nevo` | Netherlands | RIVM, Dutch food composition database NEVO 2025 | CC BY 4.0 |
| `matvaretabellen` | Norway | Norwegian Food Safety Authority, Norwegian Food Composition Database 2026 | CC BY 4.0 |
| `livsmedelsverket` | Sweden | Swedish Food Agency, food database version 2025-10-29 | CC BY 4.0 |
| `frida` | Denmark | DTU National Food Institute, Frida version 5.4 (2025) | CC BY 4.0 |
| `fineli` | Finland | Finnish Institute for Health and Welfare, Fineli 2025 | CC BY 4.0 |
| `isgem` | Iceland | Matís, Icelandic Food Composition Database ÍSGEM 5.0 (2025) | Publication allowed if the source is cited |
| `crea` | Italy | CREA Alimenti e Nutrizione, Italian Food Composition Database (2024) | Reproduction allowed if the source is cited |

The datasets of the Czech Republic, Spain, Switzerland, Greece, Portugal, Serbia, Slovakia and
Slovenia are in the EFSA database but not here: their terms forbid redistribution or reserve all
rights.

## Files

| File | Content | Rows |
|---|---|---|
| `datasets.csv.gz` | the eight datasets | 8 |
| `foods.csv.gz` | foods with their FoodEx2 code, edible portion and density | 17,929 |
| `food_names.csv.gz` | names in Dutch, Norwegian, Swedish and Finnish, synonyms | 9,738 |
| `components.csv.gz` | components of each dataset and their EFSA parameter code | 869 |
| `values.csv.gz` | one value per food and component | 1,196,855 |
| `retention_factors.csv.gz` | nutrient retention factors (Fineli, Matvaretabellen) | 110,550 |
| `recipe_ingredients.csv.gz` | recipe ingredients and yield factors | 22,302 |

Columns EFSA leaves empty for these datasets are dropped, its "not available" markers (`N_A`,
`Not Available`) are written as empty cells, and the reference table (bibliography) is not kept.
Everything else is verbatim.

To refresh: export every table from the dashboard into one folder, then run
`python scripts/build_efsa_fcdb_snapshot.py --export-dir <folder>`.
