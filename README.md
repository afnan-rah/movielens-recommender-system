# movie-recommender-db

Repository scaffold for turning MovieLens 32M CSV files into a normalized SQLite database for collaborative recommender-system work.

## What this builds

By default, build creates one canonical database:
- `db/movies_shared.db`

Optional teammate copies can be created later on demand:
- `db/teammate_1.db` ... `db/teammate_5.db`

## Core schema

- `users`
- `movies`
- `genres`
- `movie_genres` (many-to-many bridge)
- `links` (imdb/tmdb ids)
- `ratings` (with deterministic `split` = `train|val|test`)
- `train_ratings`
- `val_ratings`
- `test_ratings`
- `tag_texts` (deduplicated tag dimension)
- `tags` (fact table using `tag_id`)
- `build_runs` (ETL provenance + checksums + row counts)

## Quick start

```bash
cd movie-recommender-db
make build
```

The loader auto-detects data from:
1. `movie-recommender-db/data`
2. parent directory (works with your current `ml-32m` layout)
3. repo root

If needed:

```bash
python3 scripts/build_sqlite.py --data-dir /path/to/ml-32m --force
```

## Build controls

Change split ratios (deterministic and reproducible):

```bash
python3 scripts/build_sqlite.py --val-ratio 0.15 --test-ratio 0.10 --force
```

Create teammate copies from existing canonical DB (no rebuild):

```bash
make team-copies
```

Smoke build:

```bash
make smoke
```

## Query layer

Views are defined in `sql/views.sql`.

Reusable query scripts:
- `sql/queries/user_history.sql`
- `sql/queries/popular_by_genre.sql`
- `sql/queries/candidate_generation.sql`

Example:

```bash
sqlite3 -header -column db/movies_shared.db \
  -cmd ".parameter init" \
  -cmd ".parameter set :user_id 42" \
  -cmd ".parameter set :row_limit 25" \
  ".read sql/queries/user_history.sql"
```

## Notes

- Full `ratings.csv` load can take a while and produce large DB files.
- Use `--limit-ratings` and `--limit-tags` for fast experiments.
- `build_runs` stores source checksums and row counts for reproducibility.
