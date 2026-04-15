# Installation Guide

## Prerequisites

- Python 3.10+
- ~2 GB free disk space (1 GB download + large SQLite database)

## Quick Start

```bash
# 1. Clone the repo
git clone https://github.com/afnan-rah/movielens-recommender-system.git
cd movielens-recommender-system

# 2. Bootstrap virtual environment + dependencies
python scripts/setup.py

# 3. Build the database (downloads MovieLens 32M automatically)
python scripts/build_db.py

# 4. Run the app
python scripts/run_app.py
```

Then open http://localhost:5001 in your browser.

## Notes

- Entry-point launchers are in scripts/ and call the package modules under src/.
- Detailed script behavior and troubleshooting: scripts/SCRIPTS_GUIDE.md
- scripts/setup.py creates .venv and installs dependencies for you.
- Flask templates and static files are loaded from templates/ and static/.
- Rebuilding data: delete data/processed/movies_shared.db and run python scripts/build_db.py again.
- Downloaded data goes to data/raw/ and generated plots go to output/plots/.

## Project Structure

```text
movielens-recommender-system/
├── README.md
├── pyproject.toml
├── scripts/
│   ├── build_db.py
│   ├── setup.py
│   └── run_app.py
├── src/
│   ├── __init__.py
│   ├── baseline.py
│   ├── build_db.py
│   └── web_app.py
├── tests/
│   └── test_placeholder.py
├── data/
│   ├── raw/
│   └── processed/
├── output/
│   └── plots/
├── templates/
│   └── index.html
└── static/
```
