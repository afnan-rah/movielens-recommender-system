# MovieLens Recommender System

A movie recommendation project using the MovieLens 32M dataset, with a Flask app for search, browsing, and personalized suggestions.

## Repository Structure

- data/: structured data storage
- data/raw/: downloaded MovieLens files (ignored)
- data/processed/: generated SQLite database (ignored)
- scripts/: runnable entry-point scripts
- output/plots/: generated evaluation charts (committed)
- src/: reusable Python code for data loading, modeling, and web app
- tests/: basic tests for core functions
- templates/: Flask HTML templates
- static/: app static assets

## Quick Start

1. Bootstrap the project environment
2. Build the SQLite database
3. Run the web app

```bash
python scripts/setup.py
python scripts/build_db.py
python scripts/run_app.py
```

Then open http://localhost:5001.

## Notes

- The database file is generated at data/processed/movies_shared.db.
- Raw MovieLens files are kept in data/raw/ml-32m/.
- Plot images are generated in output/plots/.
- Script launchers auto-use .venv when it exists.
- Script-level usage details are in scripts/SCRIPTS_GUIDE.md.

## AI Reflection

Final AI reflection: AI helped me add an exsiting project to a new repo but in a more structured and organized way, I did have check if the results were still accurate and the data was flowing correctly. I did have to change some file paths but other than that everything worked just fine. AI makes my life very easy.
