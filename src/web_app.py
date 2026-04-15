"""
Movie Recommender System
Uses item-based collaborative filtering on a sampled subset of MovieLens data.
"""

import sqlite3
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from flask import Flask, session, redirect, request, render_template, jsonify, send_from_directory
import os

BASE_DIR = os.path.dirname(os.path.dirname(__file__))
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
STATIC_DIR = os.path.join(BASE_DIR, "static")
DATA_PROCESSED_DIR = os.path.join(BASE_DIR, "data", "processed")
OUTPUT_PLOTS_DIR = os.path.join(BASE_DIR, "output", "plots")

app = Flask(__name__, template_folder=TEMPLATES_DIR, static_folder=STATIC_DIR)
app.secret_key = "recommender-secret-key"

DB_PATH = os.path.join(DATA_PROCESSED_DIR, "movies_shared.db")

# ---------------------------------------------------------------------------
# GLOBALS filled at startup
# ---------------------------------------------------------------------------
RATING_MATRIX = None
USER_IDS = []
MOVIE_IDS = []
USER_IDX = {}
MOVIE_IDX = {}
MOVIE_INFO = {}
ITEM_SIMS = {}
RMSE_RESULT = None
MAE_RESULT = None
TITLE_TO_COL = {}  # lowercase title -> col index (for search)

NUM_USERS = 1500
NUM_MOVIES = 1500
TOP_K = 20

# ---------------------------------------------------------------------------
# DATA LOADING
# ---------------------------------------------------------------------------

def load_data():
    global RATING_MATRIX, USER_IDS, MOVIE_IDS, USER_IDX, MOVIE_IDX, MOVIE_INFO, TITLE_TO_COL

    db = sqlite3.connect(DB_PATH)

    print("Picking top users and movies...")
    top_users = db.execute(
        "SELECT user_id FROM train_ratings GROUP BY user_id "
        "ORDER BY COUNT(*) DESC LIMIT ?", (NUM_USERS,)
    ).fetchall()
    USER_IDS = [r[0] for r in top_users]
    USER_IDX = {uid: i for i, uid in enumerate(USER_IDS)}

    top_movies = db.execute(
        "SELECT movie_id FROM train_ratings GROUP BY movie_id "
        "ORDER BY COUNT(*) DESC LIMIT ?", (NUM_MOVIES,)
    ).fetchall()
    MOVIE_IDS = [r[0] for r in top_movies]
    MOVIE_IDX = {mid: i for i, mid in enumerate(MOVIE_IDS)}

    print("Building rating matrix...")
    RATING_MATRIX = np.zeros((NUM_USERS, NUM_MOVIES), dtype=np.float32)

    user_ph = ",".join("?" * len(USER_IDS))
    movie_ph = ",".join("?" * len(MOVIE_IDS))
    rows = db.execute(
        f"SELECT user_id, movie_id, rating FROM train_ratings "
        f"WHERE user_id IN ({user_ph}) AND movie_id IN ({movie_ph})",
        USER_IDS + MOVIE_IDS
    ).fetchall()
    for uid, mid, rating in rows:
        if uid in USER_IDX and mid in MOVIE_IDX:
            RATING_MATRIX[USER_IDX[uid], MOVIE_IDX[mid]] = rating

    print("Loading movie metadata...")
    for mid in MOVIE_IDS:
        row = db.execute(
            "SELECT title, release_year FROM movies WHERE movie_id = ?", (mid,)
        ).fetchone()
        genres = db.execute(
            "SELECT g.name FROM genres g JOIN movie_genres mg ON g.genre_id = mg.genre_id "
            "WHERE mg.movie_id = ?", (mid,)
        ).fetchall()
        genre_list = [g[0] for g in genres] if genres else []
        MOVIE_INFO[mid] = {
            "title": row[0] if row else "Unknown",
            "year": row[1] if row else None,
            "genres": ", ".join(genre_list) if genre_list else "N/A",
            "genre_list": genre_list,
        }

    # Build title search index
    for col, mid in enumerate(MOVIE_IDS):
        TITLE_TO_COL[MOVIE_INFO[mid]["title"].lower()] = col

    db.close()
    count = np.count_nonzero(RATING_MATRIX)
    print(f"Loaded {count} ratings for {NUM_USERS} users x {NUM_MOVIES} movies")
    print(f"Sparsity: {1 - count / (NUM_USERS * NUM_MOVIES):.2%}")


# ---------------------------------------------------------------------------
# ITEM-BASED SIMILARITY
# ---------------------------------------------------------------------------

def compute_similarities():
    global ITEM_SIMS
    print("Computing item-item similarities...")

    centered = RATING_MATRIX.copy()
    for i in range(NUM_USERS):
        rated = centered[i] != 0
        if rated.any():
            mean = centered[i, rated].mean()
            centered[i, rated] -= mean

    norms = np.sqrt((centered ** 2).sum(axis=0))
    norms[norms == 0] = 1

    for j in range(NUM_MOVIES):
        col_j = centered[:, j]
        dots = centered.T @ col_j
        sims = dots / (norms * norms[j])
        sims[j] = -1

        top_idx = np.argsort(sims)[-TOP_K:][::-1]
        ITEM_SIMS[j] = [(int(idx), float(sims[idx])) for idx in top_idx if sims[idx] > 0]

        if (j + 1) % 500 == 0:
            print(f"  {j + 1}/{NUM_MOVIES} movies done")

    print("Similarities computed.")


# ---------------------------------------------------------------------------
# PREDICTION
# ---------------------------------------------------------------------------

def predict(user_row, movie_col):
    neighbors = ITEM_SIMS.get(movie_col, [])
    num = 0.0
    den = 0.0
    for neighbor_col, sim in neighbors:
        r = RATING_MATRIX[user_row, neighbor_col]
        if r > 0:
            num += sim * r
            den += abs(sim)
    if den == 0:
        rated = RATING_MATRIX[user_row]
        rated = rated[rated > 0]
        return float(rated.mean()) if len(rated) > 0 else 3.0
    return num / den


def get_similar_movies(movie_col, limit=30):
    """Get similar movies to a given movie using precomputed item similarities."""
    neighbors = ITEM_SIMS.get(movie_col, [])
    results = []
    for ncol, sim in neighbors[:limit]:
        mid = MOVIE_IDS[ncol]
        info = MOVIE_INFO[mid]
        avg_rating = RATING_MATRIX[:, ncol]
        avg_rating = avg_rating[avg_rating > 0]
        results.append({
            "title": info["title"],
            "year": info["year"],
            "genres": info["genres"],
            "similarity": round(sim, 3),
            "avg_rating": round(float(avg_rating.mean()), 2) if len(avg_rating) > 0 else 0,
            "num_ratings": int(len(avg_rating)),
        })
    return results


# ---------------------------------------------------------------------------
# EVALUATION
# ---------------------------------------------------------------------------

def evaluate():
    global RMSE_RESULT, MAE_RESULT
    print("Evaluating on test set...")

    db = sqlite3.connect(DB_PATH)
    user_ph = ",".join("?" * len(USER_IDS))
    movie_ph = ",".join("?" * len(MOVIE_IDS))
    rows = db.execute(
        f"SELECT user_id, movie_id, rating FROM test_ratings "
        f"WHERE user_id IN ({user_ph}) AND movie_id IN ({movie_ph}) "
        f"LIMIT 10000",
        USER_IDS + MOVIE_IDS
    ).fetchall()
    db.close()

    errors = []
    for uid, mid, actual in rows:
        if uid in USER_IDX and mid in MOVIE_IDX:
            pred = predict(USER_IDX[uid], MOVIE_IDX[mid])
            errors.append(pred - actual)

    errors = np.array(errors)
    RMSE_RESULT = float(np.sqrt((errors ** 2).mean()))
    MAE_RESULT = float(np.abs(errors).mean())
    print(f"Test samples: {len(errors)}  RMSE: {RMSE_RESULT:.4f}  MAE: {MAE_RESULT:.4f}")


# ---------------------------------------------------------------------------
# VISUALIZATION
# ---------------------------------------------------------------------------

def make_plots():
    os.makedirs(OUTPUT_PLOTS_DIR, exist_ok=True)

    ratings = RATING_MATRIX[RATING_MATRIX > 0]
    plt.figure(figsize=(6, 4))
    plt.hist(ratings, bins=[0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5, 5, 5.5],
             edgecolor="black", color="#4A90D9")
    plt.xlabel("Rating"); plt.ylabel("Count")
    plt.title("Distribution of Ratings (Sampled Subset)")
    plt.tight_layout(); plt.savefig(os.path.join(OUTPUT_PLOTS_DIR, "rating_dist.png"), dpi=100); plt.close()

    counts = (RATING_MATRIX > 0).sum(axis=0)
    plt.figure(figsize=(6, 4))
    plt.hist(counts, bins=50, edgecolor="black", color="#E8724A")
    plt.xlabel("Number of Ratings"); plt.ylabel("Number of Movies")
    plt.title("Ratings per Movie")
    plt.tight_layout(); plt.savefig(os.path.join(OUTPUT_PLOTS_DIR, "ratings_per_movie.png"), dpi=100); plt.close()

    db = sqlite3.connect(DB_PATH)
    genre_counts = db.execute(
        "SELECT g.name, COUNT(*) FROM genres g "
        "JOIN movie_genres mg ON g.genre_id = mg.genre_id "
        "GROUP BY g.name ORDER BY COUNT(*) DESC"
    ).fetchall()
    db.close()
    names = [r[0] for r in genre_counts]
    vals = [r[1] for r in genre_counts]
    plt.figure(figsize=(8, 4))
    plt.barh(names[::-1], vals[::-1], color="#6AB187")
    plt.xlabel("Number of Movies"); plt.title("Movies per Genre")
    plt.tight_layout(); plt.savefig(os.path.join(OUTPUT_PLOTS_DIR, "genre_dist.png"), dpi=100); plt.close()

    print("Plots saved to output/plots/")


# ---------------------------------------------------------------------------
# FLASK ROUTES
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    return render_template("index.html", page="home")


@app.route("/output/<path:filename>")
def output_plot(filename):
    return send_from_directory(OUTPUT_PLOTS_DIR, filename)


@app.route("/search")
def search():
    """Autocomplete endpoint: return matching movie titles."""
    q = request.args.get("q", "").strip().lower()
    if len(q) < 2:
        return jsonify([])
    matches = []
    for col, mid in enumerate(MOVIE_IDS):
        info = MOVIE_INFO[mid]
        if q in info["title"].lower():
            matches.append({"title": info["title"], "year": info["year"],
                            "genres": info["genres"], "col": col})
            if len(matches) >= 10:
                break
    return jsonify(matches)


@app.route("/movie/<int:col>")
def movie_detail(col):
    """Show a movie and its recommendations, grouped by genre."""
    if col < 0 or col >= NUM_MOVIES:
        return redirect("/")
    mid = MOVIE_IDS[col]
    info = MOVIE_INFO[mid]

    # Get average rating
    ratings = RATING_MATRIX[:, col]
    ratings = ratings[ratings > 0]
    avg = round(float(ratings.mean()), 2) if len(ratings) > 0 else 0

    # Get similar movies
    similar = get_similar_movies(col, limit=30)

    # Group by genre
    by_genre = {}
    source_genres = info["genre_list"]
    for m in similar:
        movie_genres = [g.strip() for g in m["genres"].split(",")]
        for g in movie_genres:
            if g in source_genres or not source_genres:
                by_genre.setdefault(g, []).append(m)

    # Also keep a flat "all" list
    return render_template("index.html", page="movie",
                           movie=info, movie_col=col, avg_rating=avg,
                           num_ratings=int(len(ratings)),
                           similar=similar, by_genre=by_genre)


@app.route("/genre/<genre_name>")
def genre_browse(genre_name):
    """Browse top-rated movies in a genre."""
    movies = []
    for col, mid in enumerate(MOVIE_IDS):
        info = MOVIE_INFO[mid]
        if genre_name in info["genre_list"]:
            ratings = RATING_MATRIX[:, col]
            ratings = ratings[ratings > 0]
            if len(ratings) >= 10:
                movies.append({
                    "title": info["title"], "year": info["year"],
                    "genres": info["genres"], "col": col,
                    "avg_rating": round(float(ratings.mean()), 2),
                    "num_ratings": int(len(ratings)),
                })
    movies.sort(key=lambda x: x["avg_rating"], reverse=True)
    # Get all genre names for sidebar
    all_genres = sorted(set(g for mid in MOVIE_IDS for g in MOVIE_INFO[mid]["genre_list"]))
    return render_template("index.html", page="genre", genre_name=genre_name,
                           movies=movies[:50], all_genres=all_genres)


# --- User login routes (kept for project requirement) ---

@app.route("/login", methods=["POST"])
def login():
    uid = request.form.get("user_id", "").strip()
    if not uid.isdigit() or int(uid) not in USER_IDX:
        return redirect("/?error=User+not+found")
    session["user_id"] = int(uid)
    return redirect("/profile")

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")

@app.route("/profile")
def profile():
    uid = session.get("user_id")
    if not uid:
        return redirect("/")
    row = USER_IDX[uid]
    rated = []
    for col, mid in enumerate(MOVIE_IDS):
        r = RATING_MATRIX[row, col]
        if r > 0:
            info = MOVIE_INFO[mid]
            rated.append({"title": info["title"], "year": info["year"],
                          "genres": info["genres"], "rating": float(r), "col": col})
    rated.sort(key=lambda x: x["rating"], reverse=True)
    return render_template("index.html", page="profile", rated=rated, user_id=uid)

@app.route("/recommend")
def recommend():
    uid = session.get("user_id")
    if not uid:
        return redirect("/")
    row = USER_IDX[uid]

    predictions = []
    for col, mid in enumerate(MOVIE_IDS):
        if RATING_MATRIX[row, col] == 0:
            pred = predict(row, col)
            info = MOVIE_INFO[mid]
            predictions.append({
                "title": info["title"], "year": info["year"],
                "genres": info["genres"], "predicted": round(pred, 2), "col": col,
            })
    predictions.sort(key=lambda x: x["predicted"], reverse=True)

    # Group top 30 by genre
    top = predictions[:30]
    by_genre = {}
    for m in top:
        for g in [x.strip() for x in m["genres"].split(",")]:
            by_genre.setdefault(g, []).append(m)

    return render_template("index.html", page="recommend", recs=top,
                           by_genre=by_genre, user_id=uid)

@app.route("/similar")
def similar_users():
    uid = session.get("user_id")
    if not uid:
        return redirect("/")
    row = USER_IDX[uid]
    user_vec = RATING_MATRIX[row]

    results = []
    for other_row, other_uid in enumerate(USER_IDS):
        if other_row == row:
            continue
        other_vec = RATING_MATRIX[other_row]
        both = (user_vec > 0) & (other_vec > 0)
        if both.sum() < 5:
            continue
        a, b = user_vec[both], other_vec[both]
        norm = np.linalg.norm(a) * np.linalg.norm(b)
        if norm == 0:
            continue
        sim = float(np.dot(a, b) / norm)
        results.append({"user_id": other_uid, "similarity": round(sim, 4),
                         "common": int(both.sum())})
    results.sort(key=lambda x: x["similarity"], reverse=True)
    return render_template("index.html", page="similar", users=results[:20], user_id=uid)

@app.route("/report")
def report_page():
    return render_template("index.html", page="report",
                           rmse=RMSE_RESULT, mae=MAE_RESULT,
                           user_id=session.get("user_id"))


# ---------------------------------------------------------------------------
# STARTUP
# ---------------------------------------------------------------------------

def main():
    load_data()
    compute_similarities()
    evaluate()
    make_plots()
    print("\nStarting web server at http://localhost:5001")
    print(f"Sample user IDs: {USER_IDS[:10]}")
    app.run(debug=False, port=5001)


if __name__ == "__main__":
    main()
