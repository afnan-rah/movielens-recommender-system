# Scripts Guide

This document explains what each script in this folder does, when to run it, and what to expect.

## Why This Folder Exists

The scripts in this folder are thin entry points. They keep root-level clutter low while still giving you simple commands to run.

- scripts/setup.py bootstraps .venv and installs dependencies
- scripts/build_db.py builds the SQLite database from MovieLens data
- scripts/run_app.py starts the Flask web app

Both scripts call the real implementation under src/.

## Quick Workflow

From the repository root:

```bash
python scripts/setup.py
python scripts/build_db.py
python scripts/run_app.py
```

Then open http://localhost:5001.

## Script Details

### 1) scripts/setup.py

Purpose:
- Creates a local virtual environment at .venv (if missing)
- Upgrades pip inside .venv
- Installs the project in editable mode
- Installs dev dependencies by default

Run:

```bash
python scripts/setup.py
```

Useful options:

```bash
python scripts/setup.py --recreate
python scripts/setup.py --no-dev
python scripts/setup.py --build-db
python scripts/setup.py --build-db --run-app
```

### 2) scripts/build_db.py

Purpose:
- Downloads MovieLens 32M (if not already present)
- Extracts data into data/raw/ml-32m/
- Builds data/processed/movies_shared.db
- Creates train/val/test rating splits in SQLite tables

Run:

```bash
python scripts/build_db.py
```

Input/Output paths:
- Raw zip: data/raw/ml-32m.zip
- Raw extracted files: data/raw/ml-32m/
- Built database: data/processed/movies_shared.db

Typical runtime:
- Usually several minutes depending on CPU + disk + internet speed

Expected terminal progress:
- Downloading and extracting dataset (first run only)
- [1/5] Loading movies
- [2/5] Loading links
- [3/5] Loading ratings (largest step)
- [4/5] Loading tags
- [5/5] Creating indexes

Rebuild behavior:
- If data/processed/movies_shared.db already exists, script exits early
- To force rebuild, delete that DB file and run again

### 3) scripts/run_app.py

Purpose:
- Loads sampled rating matrix and metadata from the SQLite DB
- Computes item-item similarities
- Evaluates RMSE/MAE on test split sample
- Generates plot files under output/plots/
- Starts Flask app on localhost:5001

Run:

```bash
python scripts/run_app.py
```

Prerequisite:
- data/processed/movies_shared.db must exist (run scripts/build_db.py first)

Startup behavior:
- First phase does model prep and can take a bit before server starts
- After startup, use the browser for search, genre browsing, and recommendations

Generated files:
- output/plots/rating_dist.png
- output/plots/ratings_per_movie.png
- output/plots/genre_dist.png

## Common Commands

Run app after DB already exists:

```bash
python scripts/run_app.py
```

Rebuild database from scratch:

```bash
rm -f data/processed/movies_shared.db
python scripts/build_db.py
```

One command to install and build DB:

```bash
python scripts/setup.py --build-db
```

Run tests:

```bash
pytest -q
```

## Troubleshooting

Port already in use:
- If port 5001 is taken, change the port in src/web_app.py and rerun

Database missing error:
- Build DB first: python scripts/build_db.py

Dataset download fails:
- Re-run command; if network is unstable, retry later
- You can also manually place ml-32m.zip at data/raw/ml-32m.zip

Large files and git status:
- Raw dataset and DB are ignored by .gitignore
- Output plots are committed so the repo includes default visuals

## Developer Notes

Design intent:
- scripts/ is for operational entry points only
- src/ is for reusable application logic
- This separation keeps code easier to test and maintain
