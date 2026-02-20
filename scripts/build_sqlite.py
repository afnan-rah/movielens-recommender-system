#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import re
import shutil
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "sql" / "schema.sql"
INDEXES_PATH = ROOT / "sql" / "indexes.sql"
VIEWS_PATH = ROOT / "sql" / "views.sql"
REQUIRED_CSVS = ("movies.csv", "links.csv", "ratings.csv", "tags.csv")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build normalized SQLite DBs from MovieLens CSV files."
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="Directory containing movies.csv, links.csv, ratings.csv, tags.csv.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "db",
        help="Directory to place generated databases.",
    )
    parser.add_argument(
        "--base-name",
        type=str,
        default="movies_shared.db",
        help="Filename for the canonical SQLite database.",
    )
    parser.add_argument(
        "--team-size",
        type=int,
        default=0,
        help="How many teammate DB copies to create (teammate_1.db..N).",
    )
    parser.add_argument(
        "--copy-only",
        action="store_true",
        help="Skip ETL and only copy an existing base DB to teammate_N.db files.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=50000,
        help="Batch size used when bulk inserting rows.",
    )
    parser.add_argument(
        "--val-ratio",
        type=float,
        default=0.10,
        help="Validation split ratio for ratings. Must satisfy val+test < 1.",
    )
    parser.add_argument(
        "--test-ratio",
        type=float,
        default=0.10,
        help="Test split ratio for ratings. Must satisfy val+test < 1.",
    )
    parser.add_argument(
        "--limit-ratings",
        type=int,
        default=0,
        help="Optional cap for ratings rows (0 means all rows).",
    )
    parser.add_argument(
        "--limit-tags",
        type=int,
        default=0,
        help="Optional cap for tags rows (0 means all rows).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing output databases if present.",
    )
    return parser.parse_args()


def validate_args(args: argparse.Namespace) -> None:
    if args.team_size < 0:
        raise ValueError("--team-size cannot be negative.")
    if args.batch_size <= 0:
        raise ValueError("--batch-size must be greater than 0.")
    if args.limit_ratings < 0 or args.limit_tags < 0:
        raise ValueError("--limit-ratings and --limit-tags cannot be negative.")
    if args.val_ratio < 0 or args.test_ratio < 0:
        raise ValueError("--val-ratio and --test-ratio cannot be negative.")
    if args.val_ratio + args.test_ratio >= 1:
        raise ValueError("--val-ratio + --test-ratio must be less than 1.")
    if args.copy_only and args.team_size == 0:
        raise ValueError("--copy-only requires --team-size > 0.")


def find_data_dir(explicit: Path | None) -> Path:
    candidates = []
    if explicit is not None:
        candidates.append(explicit)
    candidates.extend([ROOT / "data", ROOT.parent, ROOT])

    for candidate in candidates:
        if candidate is None:
            continue
        if all((candidate / name).exists() for name in REQUIRED_CSVS):
            return candidate
    raise FileNotFoundError(
        "Could not locate data directory with "
        f"{', '.join(REQUIRED_CSVS)}. Use --data-dir to point to it."
    )


def connect_db(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=60.0)
    conn.execute("PRAGMA busy_timeout = 60000;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = OFF;")
    conn.execute("PRAGMA temp_store = MEMORY;")
    conn.execute("PRAGMA cache_size = -200000;")
    conn.execute("PRAGMA foreign_keys = OFF;")
    return conn


def parse_title_and_year(raw_title: str) -> tuple[str, int | None]:
    match = re.match(r"^(.*)\((\d{4})\)\s*$", raw_title.strip())
    if not match:
        return raw_title.strip(), None
    title = match.group(1).strip()
    year = int(match.group(2))
    return title, year


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    conn.execute("PRAGMA foreign_keys = OFF;")
    conn.commit()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def compute_source_checksums(data_dir: Path) -> dict[str, str]:
    return {
        "movies": sha256_file(data_dir / "movies.csv"),
        "links": sha256_file(data_dir / "links.csv"),
        "ratings": sha256_file(data_dir / "ratings.csv"),
        "tags": sha256_file(data_dir / "tags.csv"),
    }


def load_movies_and_genres(conn: sqlite3.Connection, data_dir: Path, batch_size: int) -> int:
    count = 0
    cur = conn.cursor()
    genre_cache: dict[str, int] = {}
    movie_genre_rows: list[tuple[int, int]] = []

    with (data_dir / "movies.csv").open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            movie_id = int(row["movieId"])
            title, year = parse_title_and_year(row["title"])
            cur.execute(
                "INSERT INTO movies(movie_id, title, release_year) VALUES (?, ?, ?)",
                (movie_id, title, year),
            )
            count += 1

            genres = row["genres"].strip()
            if genres and genres != "(no genres listed)":
                for genre in genres.split("|"):
                    genre = genre.strip()
                    if not genre:
                        continue
                    genre_id = genre_cache.get(genre)
                    if genre_id is None:
                        cur.execute("INSERT OR IGNORE INTO genres(name) VALUES (?)", (genre,))
                        genre_id = cur.execute(
                            "SELECT genre_id FROM genres WHERE name = ?", (genre,)
                        ).fetchone()[0]
                        genre_cache[genre] = genre_id
                    movie_genre_rows.append((movie_id, genre_id))

            if len(movie_genre_rows) >= batch_size:
                cur.executemany(
                    "INSERT OR IGNORE INTO movie_genres(movie_id, genre_id) VALUES (?, ?)",
                    movie_genre_rows,
                )
                movie_genre_rows.clear()

    if movie_genre_rows:
        cur.executemany(
            "INSERT OR IGNORE INTO movie_genres(movie_id, genre_id) VALUES (?, ?)",
            movie_genre_rows,
        )
    conn.commit()
    return count


def load_links(conn: sqlite3.Connection, data_dir: Path, batch_size: int) -> int:
    count = 0
    cur = conn.cursor()
    rows: list[tuple[int, int | None, int | None]] = []

    with (data_dir / "links.csv").open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            imdb_id = int(row["imdbId"]) if row["imdbId"] else None
            tmdb_id = int(row["tmdbId"]) if row["tmdbId"] else None
            rows.append((int(row["movieId"]), imdb_id, tmdb_id))
            count += 1
            if len(rows) >= batch_size:
                cur.executemany(
                    "INSERT OR REPLACE INTO links(movie_id, imdb_id, tmdb_id) VALUES (?, ?, ?)",
                    rows,
                )
                rows.clear()

    if rows:
        cur.executemany(
            "INSERT OR REPLACE INTO links(movie_id, imdb_id, tmdb_id) VALUES (?, ?, ?)",
            rows,
        )
    conn.commit()
    return count


def insert_users(cur: sqlite3.Cursor, user_ids: set[int]) -> None:
    if not user_ids:
        return
    cur.executemany("INSERT OR IGNORE INTO users(user_id) VALUES (?)", ((u,) for u in user_ids))


def assign_split(
    user_id: int,
    movie_id: int,
    timestamp: int,
    val_ratio: float,
    test_ratio: float,
) -> str:
    key = f"{user_id}:{movie_id}:{timestamp}".encode("utf-8")
    bucket = int(hashlib.sha256(key).hexdigest()[:8], 16) / 0xFFFFFFFF
    if bucket < test_ratio:
        return "test"
    if bucket < (test_ratio + val_ratio):
        return "val"
    return "train"


def load_ratings(
    conn: sqlite3.Connection,
    data_dir: Path,
    batch_size: int,
    limit: int,
    val_ratio: float,
    test_ratio: float,
) -> int:
    count = 0
    cur = conn.cursor()
    rating_rows: list[tuple[int, int, float, int, str]] = []
    batch_users: set[int] = set()

    with (data_dir / "ratings.csv").open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            user_id = int(row["userId"])
            movie_id = int(row["movieId"])
            ts = int(row["timestamp"])
            rating_rows.append(
                (
                    user_id,
                    movie_id,
                    float(row["rating"]),
                    ts,
                    assign_split(user_id, movie_id, ts, val_ratio, test_ratio),
                )
            )
            batch_users.add(user_id)
            count += 1

            if len(rating_rows) >= batch_size:
                insert_users(cur, batch_users)
                cur.executemany(
                    "INSERT OR REPLACE INTO ratings(user_id, movie_id, rating, timestamp, split) "
                    "VALUES (?, ?, ?, ?, ?)",
                    rating_rows,
                )
                rating_rows.clear()
                batch_users.clear()

            if limit > 0 and count >= limit:
                break

    if rating_rows:
        insert_users(cur, batch_users)
        cur.executemany(
            "INSERT OR REPLACE INTO ratings(user_id, movie_id, rating, timestamp, split) "
            "VALUES (?, ?, ?, ?, ?)",
            rating_rows,
        )
    conn.commit()
    return count


def get_or_create_tag_id(
    cur: sqlite3.Cursor, tag_cache: dict[str, int], tag_text: str
) -> int:
    tag_id = tag_cache.get(tag_text)
    if tag_id is not None:
        return tag_id
    cur.execute("INSERT OR IGNORE INTO tag_texts(tag_text) VALUES (?)", (tag_text,))
    tag_id = cur.execute(
        "SELECT tag_id FROM tag_texts WHERE tag_text = ?", (tag_text,)
    ).fetchone()[0]
    tag_cache[tag_text] = tag_id
    return tag_id


def load_tags(conn: sqlite3.Connection, data_dir: Path, batch_size: int, limit: int) -> int:
    count = 0
    cur = conn.cursor()
    tag_cache: dict[str, int] = {}
    tag_rows: list[tuple[int, int, int, int]] = []
    batch_users: set[int] = set()

    with (data_dir / "tags.csv").open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            tag_text = row["tag"].strip()
            if not tag_text:
                continue
            user_id = int(row["userId"])
            movie_id = int(row["movieId"])
            timestamp = int(row["timestamp"])
            tag_id = get_or_create_tag_id(cur, tag_cache, tag_text)

            tag_rows.append((user_id, movie_id, tag_id, timestamp))
            batch_users.add(user_id)
            count += 1

            if len(tag_rows) >= batch_size:
                insert_users(cur, batch_users)
                cur.executemany(
                    "INSERT OR REPLACE INTO tags(user_id, movie_id, tag_id, timestamp) "
                    "VALUES (?, ?, ?, ?)",
                    tag_rows,
                )
                tag_rows.clear()
                batch_users.clear()

            if limit > 0 and count >= limit:
                break

    if tag_rows:
        insert_users(cur, batch_users)
        cur.executemany(
            "INSERT OR REPLACE INTO tags(user_id, movie_id, tag_id, timestamp) "
            "VALUES (?, ?, ?, ?)",
            tag_rows,
        )
    conn.commit()
    return count


def materialize_rating_split_tables(conn: sqlite3.Connection) -> dict[str, int]:
    conn.execute("DELETE FROM train_ratings")
    conn.execute("DELETE FROM val_ratings")
    conn.execute("DELETE FROM test_ratings")

    conn.execute(
        "INSERT INTO train_ratings(user_id, movie_id, rating, timestamp) "
        "SELECT user_id, movie_id, rating, timestamp FROM ratings WHERE split = 'train'"
    )
    conn.execute(
        "INSERT INTO val_ratings(user_id, movie_id, rating, timestamp) "
        "SELECT user_id, movie_id, rating, timestamp FROM ratings WHERE split = 'val'"
    )
    conn.execute(
        "INSERT INTO test_ratings(user_id, movie_id, rating, timestamp) "
        "SELECT user_id, movie_id, rating, timestamp FROM ratings WHERE split = 'test'"
    )
    conn.commit()

    cur = conn.cursor()
    return {
        "train": cur.execute("SELECT COUNT(*) FROM train_ratings").fetchone()[0],
        "val": cur.execute("SELECT COUNT(*) FROM val_ratings").fetchone()[0],
        "test": cur.execute("SELECT COUNT(*) FROM test_ratings").fetchone()[0],
    }


def create_indexes(conn: sqlite3.Connection) -> None:
    conn.executescript(INDEXES_PATH.read_text(encoding="utf-8"))
    conn.commit()


def create_views(conn: sqlite3.Connection) -> None:
    conn.executescript(VIEWS_PATH.read_text(encoding="utf-8"))
    conn.commit()


def count_users(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]


def record_build_run(
    conn: sqlite3.Connection,
    created_at_utc: str,
    data_dir: Path,
    checksums: dict[str, str],
    movies_count: int,
    links_count: int,
    ratings_count: int,
    tags_count: int,
    users_count: int,
    split_counts: dict[str, int],
    val_ratio: float,
    test_ratio: float,
    rating_limit: int,
    tag_limit: int,
    build_seconds: float,
) -> None:
    conn.execute(
        """
        INSERT INTO build_runs(
            created_at_utc,
            data_dir,
            movies_csv_sha256,
            links_csv_sha256,
            ratings_csv_sha256,
            tags_csv_sha256,
            movies_loaded,
            links_loaded,
            ratings_loaded,
            tags_loaded,
            users_loaded,
            train_ratings_loaded,
            val_ratings_loaded,
            test_ratings_loaded,
            split_val_ratio,
            split_test_ratio,
            rating_limit,
            tag_limit,
            build_seconds
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            created_at_utc,
            str(data_dir),
            checksums["movies"],
            checksums["links"],
            checksums["ratings"],
            checksums["tags"],
            movies_count,
            links_count,
            ratings_count,
            tags_count,
            users_count,
            split_counts["train"],
            split_counts["val"],
            split_counts["test"],
            val_ratio,
            test_ratio,
            rating_limit,
            tag_limit,
            build_seconds,
        ),
    )
    conn.commit()


def verify_foreign_keys(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA foreign_keys = ON;")
    violations = conn.execute("PRAGMA foreign_key_check;").fetchmany(1)
    if violations:
        raise RuntimeError(f"Foreign key violations detected: {violations[0]}")


def _run_locked_retry(
    conn: sqlite3.Connection,
    sql: str,
    retries: int = 8,
    sleep_seconds: float = 1.0,
) -> bool:
    for attempt in range(retries):
        try:
            conn.execute(sql)
            return True
        except sqlite3.OperationalError as exc:
            if "locked" not in str(exc).lower():
                raise
            if attempt == retries - 1:
                return False
            time.sleep(sleep_seconds)
    return False


def finalize_db(conn: sqlite3.Connection) -> None:
    # Try hard to flush WAL so a plain .db copy is fully consistent.
    checkpoint_ok = _run_locked_retry(conn, "PRAGMA wal_checkpoint(TRUNCATE);")
    if not checkpoint_ok:
        raise RuntimeError(
            "Could not checkpoint WAL due to database lock. "
            "Close DB viewers/notebooks and retry build."
        )

    # Journal mode switch is a convenience; keep build successful if another reader holds lock.
    switched = _run_locked_retry(conn, "PRAGMA journal_mode = DELETE;")
    if not switched:
        print(
            "Warning: could not switch journal_mode to DELETE because database is locked. "
            "Build completed; WAL mode remains enabled."
        )
    conn.commit()


def create_teammate_copies(base_db: Path, output_dir: Path, team_size: int, force: bool) -> list[Path]:
    created: list[Path] = []
    for idx in range(1, team_size + 1):
        destination = output_dir / f"teammate_{idx}.db"
        if destination.exists():
            if not force:
                raise FileExistsError(
                    f"{destination} already exists. Use --force to overwrite."
                )
            destination.unlink()
        shutil.copy2(base_db, destination)
        created.append(destination)
    return created


def run_copy_only(base_db: Path, output_dir: Path, team_size: int, force: bool) -> None:
    if not base_db.exists():
        raise FileNotFoundError(
            f"{base_db} was not found. Build base DB first, then use --copy-only."
        )
    copies = create_teammate_copies(base_db, output_dir, team_size, force)
    print(f"Copied from base DB: {base_db}")
    print("Teammate DB copies:")
    for db in copies:
        print(f"  - {db.name}")


def main() -> None:
    args = parse_args()
    validate_args(args)

    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    base_db = output_dir / args.base_name

    if args.copy_only:
        run_copy_only(base_db, output_dir, args.team_size, args.force)
        return

    data_dir = find_data_dir(args.data_dir.resolve() if args.data_dir else None)
    checksums = compute_source_checksums(data_dir)

    if base_db.exists():
        if not args.force:
            raise FileExistsError(f"{base_db} already exists. Use --force to overwrite.")
        base_db.unlink()

    created_at_utc = datetime.now(timezone.utc).isoformat()
    print(f"Using data directory: {data_dir}")
    print(f"Creating base database: {base_db}")
    print(
        "Split config: "
        f"train={1 - args.val_ratio - args.test_ratio:.2f}, "
        f"val={args.val_ratio:.2f}, test={args.test_ratio:.2f}"
    )

    start = time.time()

    conn = connect_db(base_db)
    try:
        init_schema(conn)

        movies_count = load_movies_and_genres(conn, data_dir, args.batch_size)
        print(f"Loaded movies: {movies_count}")

        links_count = load_links(conn, data_dir, args.batch_size)
        print(f"Loaded links: {links_count}")

        ratings_count = load_ratings(
            conn,
            data_dir,
            args.batch_size,
            args.limit_ratings,
            args.val_ratio,
            args.test_ratio,
        )
        print(f"Loaded ratings: {ratings_count}")

        tags_count = load_tags(conn, data_dir, args.batch_size, args.limit_tags)
        print(f"Loaded tags: {tags_count}")

        split_counts = materialize_rating_split_tables(conn)
        print(
            "Split row counts: "
            f"train={split_counts['train']}, val={split_counts['val']}, test={split_counts['test']}"
        )

        create_indexes(conn)
        create_views(conn)

        users_count = count_users(conn)
        elapsed = time.time() - start

        record_build_run(
            conn,
            created_at_utc,
            data_dir,
            checksums,
            movies_count,
            links_count,
            ratings_count,
            tags_count,
            users_count,
            split_counts,
            args.val_ratio,
            args.test_ratio,
            args.limit_ratings,
            args.limit_tags,
            elapsed,
        )

        verify_foreign_keys(conn)
        finalize_db(conn)
    finally:
        conn.close()

    teammate_dbs: list[Path] = []
    if args.team_size > 0:
        teammate_dbs = create_teammate_copies(base_db, output_dir, args.team_size, args.force)

    elapsed = time.time() - start
    print(f"Build complete in {elapsed:.1f}s")
    print(f"Base DB: {base_db}")
    if teammate_dbs:
        print("Teammate DB copies:")
        for db in teammate_dbs:
            print(f"  - {db.name}")


if __name__ == "__main__":
    main()
