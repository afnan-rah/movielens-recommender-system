# MovieLens Recommender System

A movie recommendation project using the MovieLens 32M dataset, with a Flask app for search, browsing, and personalized suggestions.

## Repository Structure

- data/: dataset notes and small metadata files
- notebooks/: exploratory analysis and experiments
- src/: reusable Python code for data loading, modeling, and web app
- tests/: basic tests for core functions
- templates/: Flask HTML templates
- static/: generated charts and static assets

## Quick Start

1. Create and activate a Python environment
2. Install dependencies
3. Build the SQLite database
4. Run the web app

```bash
pip install -e .
python build_db.py
python app.py
```

Then open http://localhost:5001.

## Notes

- The database file is generated at movies_shared.db.
- If ml-32m/ already exists, the builder skips download.
