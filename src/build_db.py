"""
Build movies_shared.db from the MovieLens 32M dataset.

Downloads the dataset automatically if not already present,
parses the CSVs, and creates a SQLite database with train/val/test splits.

Usage:
    python build_db.py
"""

import csv
import os
import sqlite3
import random
import time
import zipfile
import urllib.request

DATA_URL = "https://files.grouplens.org/datasets/movielens/ml-32m.zip"
BASE_DIR = os.path.dirname(os.path.dirname(__file__))
DATA_RAW_DIR = os.path.join(BASE_DIR, "data", "raw")
DATA_DIR = os.path.join(DATA_RAW_DIR, "ml-32m")
DB_FILE = os.path.join(BASE_DIR, "data", "processed", "movies_shared.db")

TRAIN_RATIO = 0.80
VAL_RATIO = 0.10
TEST_RATIO = 0.10


def download_dataset():
    """Download and extract MovieLens 32M if not already present."""
    os.makedirs(DATA_RAW_DIR, exist_ok=True)

    if os.path.isdir(DATA_DIR):
        print(f"Found {DATA_DIR}, skipping download.")
        return

    zip_file = os.path.join(DATA_RAW_DIR, "ml-32m.zip")
    if not os.path.isfile(zip_file):
        print(f"Downloading {DATA_URL} ...")
        print("(This is ~1 GB and may take a few minutes)")
        urllib.request.urlretrieve(DATA_URL, zip_file)
        print("Download complete.")

    print(f"Extracting {zip_file} ...")
    with zipfile.ZipFile(zip_file, "r") as zf:
        zf.extractall(BASE_DIR)
    print("Extraction complete.")


def create_schema(db):
    """Create all tables and indexes."""
    db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY
        );
        CREATE TABLE IF NOT EXISTS movies (
            movie_id INTEGER PRIMARY KEY,
            title TEXT NOT NULL,
            release_year INTEGER
        );
        CREATE TABLE IF NOT EXISTS genres (
            genre_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE
        );
        CREATE TABLE IF NOT EXISTS movie_genres (
            movie_id INTEGER NOT NULL,
            genre_id INTEGER NOT NULL,
            PRIMARY KEY (movie_id, genre_id),
            FOREIGN KEY (movie_id) REFERENCES movies(movie_id),
            FOREIGN KEY (genre_id) REFERENCES genres(genre_id)
        );
        CREATE TABLE IF NOT EXISTS links (
            movie_id INTEGER PRIMARY KEY,
            imdb_id INTEGER,
            tmdb_id INTEGER,
            FOREIGN KEY (movie_id) REFERENCES movies(movie_id)
        );
        CREATE TABLE IF NOT EXISTS ratings (
            user_id INTEGER NOT NULL,
            movie_id INTEGER NOT NULL,
            rating REAL NOT NULL,
            timestamp INTEGER NOT NULL,
            split TEXT NOT NULL CHECK (split IN ('train', 'val', 'test')),
            PRIMARY KEY (user_id, movie_id, timestamp),
            FOREIGN KEY (user_id) REFERENCES users(user_id),
            FOREIGN KEY (movie_id) REFERENCES movies(movie_id)
        );
        CREATE TABLE IF NOT EXISTS train_ratings (
            user_id INTEGER NOT NULL,
            movie_id INTEGER NOT NULL,
            rating REAL NOT NULL,
            timestamp INTEGER NOT NULL,
            PRIMARY KEY (user_id, movie_id, timestamp)
        );
        CREATE TABLE IF NOT EXISTS val_ratings (
            user_id INTEGER NOT NULL,
            movie_id INTEGER NOT NULL,
            rating REAL NOT NULL,
            timestamp INTEGER NOT NULL,
            PRIMARY KEY (user_id, movie_id, timestamp)
        );
        CREATE TABLE IF NOT EXISTS test_ratings (
            user_id INTEGER NOT NULL,
            movie_id INTEGER NOT NULL,
            rating REAL NOT NULL,
            timestamp INTEGER NOT NULL,
            PRIMARY KEY (user_id, movie_id, timestamp)
        );
        CREATE TABLE IF NOT EXISTS tag_texts (
            tag_id INTEGER PRIMARY KEY AUTOINCREMENT,
            tag_text TEXT NOT NULL UNIQUE
        );
        CREATE TABLE IF NOT EXISTS tags (
            user_id INTEGER NOT NULL,
            movie_id INTEGER NOT NULL,
            tag_id INTEGER NOT NULL,
            timestamp INTEGER NOT NULL,
            PRIMARY KEY (user_id, movie_id, tag_id, timestamp)
        );
    """)


def create_indexes(db):
    """Create indexes for fast queries."""
    db.executescript("""
        CREATE INDEX IF NOT EXISTS idx_ratings_movie ON ratings(movie_id);
        CREATE INDEX IF NOT EXISTS idx_ratings_user ON ratings(user_id);
        CREATE INDEX IF NOT EXISTS idx_train_ratings_user ON train_ratings(user_id);
        CREATE INDEX IF NOT EXISTS idx_train_ratings_movie ON train_ratings(movie_id);
        CREATE INDEX IF NOT EXISTS idx_val_ratings_user ON val_ratings(user_id);
        CREATE INDEX IF NOT EXISTS idx_val_ratings_movie ON val_ratings(movie_id);
        CREATE INDEX IF NOT EXISTS idx_test_ratings_user ON test_ratings(user_id);
        CREATE INDEX IF NOT EXISTS idx_test_ratings_movie ON test_ratings(movie_id);
        CREATE INDEX IF NOT EXISTS idx_movie_genres_genre ON movie_genres(genre_id);
    """)


def parse_year(title):
    """Extract year from title like 'Toy Story (1995)'."""
    title = title.strip()
    if title.endswith(")") and "(" in title:
        maybe_year = title[title.rfind("(") + 1 : -1]
        if maybe_year.isdigit() and len(maybe_year) == 4:
            return title[: title.rfind("(")].strip(), int(maybe_year)
    return title, None


def load_movies(db):
    """Load movies.csv → movies + genres + movie_genres tables."""
    path = os.path.join(DATA_DIR, "movies.csv")
    genre_cache = {}
    movie_count = 0

    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            mid = int(row["movieId"])
            raw_title = row["title"]
            title, year = parse_year(raw_title)
            db.execute(
                "INSERT OR IGNORE INTO movies (movie_id, title, release_year) VALUES (?, ?, ?)",
                (mid, title, year),
            )
            movie_count += 1

            for g in row["genres"].split("|"):
                g = g.strip()
                if g == "(no genres listed)":
                    continue
                if g not in genre_cache:
                    db.execute("INSERT OR IGNORE INTO genres (name) VALUES (?)", (g,))
                    gid = db.execute("SELECT genre_id FROM genres WHERE name = ?", (g,)).fetchone()[0]
                    genre_cache[g] = gid
                db.execute(
                    "INSERT OR IGNORE INTO movie_genres (movie_id, genre_id) VALUES (?, ?)",
                    (mid, genre_cache[g]),
                )

    db.commit()
    print(f"  Movies: {movie_count}   Genres: {len(genre_cache)}")
    return movie_count


def load_links(db):
    """Load links.csv → links table."""
    path = os.path.join(DATA_DIR, "links.csv")
    count = 0
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            mid = int(row["movieId"])
            imdb = int(row["imdbId"]) if row.get("imdbId") else None
            tmdb = int(row["tmdbId"]) if row.get("tmdbId") else None
            db.execute(
                "INSERT OR IGNORE INTO links (movie_id, imdb_id, tmdb_id) VALUES (?, ?, ?)",
                (mid, imdb, tmdb),
            )
            count += 1
    db.commit()
    print(f"  Links: {count}")
    return count


def load_ratings(db):
    """Load ratings.csv → ratings + train/val/test split tables."""
    path = os.path.join(DATA_DIR, "ratings.csv")
    users = set()
    counts = {"train": 0, "val": 0, "test": 0}

    random.seed(42)

    print("  Loading ratings (this takes a few minutes for 32M rows)...")
    batch_main = []
    batch_train = []
    batch_val = []
    batch_test = []
    BATCH_SIZE = 50000
    total = 0

    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            uid = int(row["userId"])
            mid = int(row["movieId"])
            rating = float(row["rating"])
            ts = int(row["timestamp"])
            users.add(uid)

            r = random.random()
            if r < TRAIN_RATIO:
                split = "train"
            elif r < TRAIN_RATIO + VAL_RATIO:
                split = "val"
            else:
                split = "test"

            counts[split] += 1
            batch_main.append((uid, mid, rating, ts, split))

            if split == "train":
                batch_train.append((uid, mid, rating, ts))
            elif split == "val":
                batch_val.append((uid, mid, rating, ts))
            else:
                batch_test.append((uid, mid, rating, ts))

            total += 1
            if total % BATCH_SIZE == 0:
                db.executemany("INSERT OR IGNORE INTO ratings VALUES (?,?,?,?,?)", batch_main)
                db.executemany("INSERT OR IGNORE INTO train_ratings VALUES (?,?,?,?)", batch_train)
                db.executemany("INSERT OR IGNORE INTO val_ratings VALUES (?,?,?,?)", batch_val)
                db.executemany("INSERT OR IGNORE INTO test_ratings VALUES (?,?,?,?)", batch_test)
                batch_main.clear()
                batch_train.clear()
                batch_val.clear()
                batch_test.clear()

                if total % 5000000 == 0:
                    print(f"    {total:,} ratings processed...")

    # Flush remaining
    if batch_main:
        db.executemany("INSERT OR IGNORE INTO ratings VALUES (?,?,?,?,?)", batch_main)
        db.executemany("INSERT OR IGNORE INTO train_ratings VALUES (?,?,?,?)", batch_train)
        db.executemany("INSERT OR IGNORE INTO val_ratings VALUES (?,?,?,?)", batch_val)
        db.executemany("INSERT OR IGNORE INTO test_ratings VALUES (?,?,?,?)", batch_test)

    # Insert users
    db.executemany("INSERT OR IGNORE INTO users (user_id) VALUES (?)", [(u,) for u in users])
    db.commit()

    print(f"  Total ratings: {total:,}")
    print(f"  Train: {counts['train']:,}  Val: {counts['val']:,}  Test: {counts['test']:,}")
    print(f"  Users: {len(users):,}")
    return total, len(users), counts


def load_tags(db):
    """Load tags.csv → tag_texts + tags tables."""
    path = os.path.join(DATA_DIR, "tags.csv")
    if not os.path.isfile(path):
        print("  tags.csv not found, skipping.")
        return 0

    tag_cache = {}
    count = 0
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            uid = int(row["userId"])
            mid = int(row["movieId"])
            tag = row["tag"].strip()
            ts = int(row["timestamp"])

            if tag not in tag_cache:
                db.execute("INSERT OR IGNORE INTO tag_texts (tag_text) VALUES (?)", (tag,))
                tid = db.execute("SELECT tag_id FROM tag_texts WHERE tag_text = ?", (tag,)).fetchone()[0]
                tag_cache[tag] = tid

            db.execute(
                "INSERT OR IGNORE INTO tags (user_id, movie_id, tag_id, timestamp) VALUES (?,?,?,?)",
                (uid, mid, tag_cache[tag], ts),
            )
            count += 1

    db.commit()
    print(f"  Tags: {count:,}  Unique tags: {len(tag_cache):,}")
    return count


def main():
    start = time.time()

    os.makedirs(os.path.dirname(DB_FILE), exist_ok=True)

    if os.path.isfile(DB_FILE):
        print(f"{DB_FILE} already exists. Delete it first to rebuild.")
        return

    download_dataset()

    print(f"\nBuilding {DB_FILE} ...")
    db = sqlite3.connect(DB_FILE)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=NORMAL")

    create_schema(db)

    print("\n[1/5] Loading movies...")
    load_movies(db)

    print("[2/5] Loading links...")
    load_links(db)

    print("[3/5] Loading ratings (largest step)...")
    load_ratings(db)

    print("[4/5] Loading tags...")
    load_tags(db)

    print("[5/5] Creating indexes...")
    create_indexes(db)

    db.close()
    elapsed = time.time() - start
    size_mb = os.path.getsize(DB_FILE) / (1024 * 1024)
    print(f"\nDone! {DB_FILE} created ({size_mb:.0f} MB) in {elapsed:.0f} seconds.")


if __name__ == "__main__":
    main()
