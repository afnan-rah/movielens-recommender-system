# Movie Recommender System — Project Report

## A. Problem Definition

**Core Question:** Given a dataset of user-movie ratings, can we predict how a user will rate a movie they haven't seen and recommend movies they are likely to enjoy?

**Specific questions addressed:**

1. Which movies should we recommend to a given user based on their rating history?
2. Given a single movie, what are the most similar movies across and within genres?
3. Which users share the most similar preferences with a given user?
4. How accurately can item-based collaborative filtering predict unseen ratings?

**Dataset:** MovieLens 32M — 200,948 users, 87,585 movies, 25.6M training ratings, 3.2M test ratings, and 19 genre categories. We sample the top 1,500 most active users and 1,500 most-rated movies to build the model (982,330 ratings in the working matrix, 43.66% density).

---

## B. Feature Selection

### Primary Feature: User-Item Rating Matrix

The core input is a 1,500 × 1,500 matrix where each cell holds a rating (0.5–5.0) or zero if unrated. This matrix captures the collaborative signal — users who rate movies similarly are likely to agree on unseen movies.

### Why These Features

| Feature | Used In | Reason |
|---------|---------|--------|
| User ratings (0.5–5.0) | Similarity computation, prediction | Direct signal of user preference |
| Mean-centered ratings | Cosine similarity | Normalizes for user bias (generous vs. harsh raters) |
| Genre metadata (19 genres) | Recommendation grouping, browsing | Lets users filter recommendations by genre; improves UX |
| Movie title, year | Display, search | Enables the search-based interface |

### Feature Engineering

- **Mean-centering:** Each user's ratings are centered around their personal mean before computing similarity. This is critical — without it, a user who rates everything 4-5 would appear similar to one who rates everything 4-5, even if they disagree on which movies are best.
- **Sparsity handling:** Zero entries are treated as "unrated" (not "disliked"). Only co-rated pairs contribute to similarity.

### What We Did Not Use (and Why)

- **Tags/keywords:** Available in the dataset but would add complexity without guaranteed improvement for this approach.
- **Timestamps:** Could enable time-decay weighting but adds complexity.
- **User demographics:** Not available in MovieLens 32M.

---

## C. Model Training

### Algorithm: Item-Based Collaborative Filtering

**Step-by-step process:**

1. **Build rating matrix** — Select the 1,500 most active users and 1,500 most-rated movies from the training set. Fill a numpy array with their ratings.

2. **Mean-center** — For each user, subtract their average rating from all their non-zero entries. This removes individual rating bias.

3. **Compute item-item similarity** — For every movie pair, compute adjusted cosine similarity:

$$sim(i, j) = \frac{\sum_{u \in U_{ij}} \bar{r}_{ui} \cdot \bar{r}_{uj}}{\sqrt{\sum_{u \in U_{ij}} \bar{r}_{ui}^2} \cdot \sqrt{\sum_{u \in U_{ij}} \bar{r}_{uj}^2}}$$

where $\bar{r}_{ui}$ is the mean-centered rating of user $u$ on item $i$, and $U_{ij}$ is the set of users who rated both items.

4. **Keep top-K neighbors** — For each movie, store the 20 most similar movies (K=20). This makes prediction fast at query time.

5. **Predict** — For a user-movie pair, compute the weighted average of the user's ratings on the movie's neighbors:

$$\hat{r}_{um} = \frac{\sum_{n \in N_m} sim(m, n) \cdot r_{un}}{\sum_{n \in N_m} |sim(m, n)|}$$

where $N_m$ is the set of neighbors of movie $m$ that user $u$ has rated.

6. **Fallback** — If no neighbors have been rated by the user, fall back to the user's average rating, or 3.0 as a last resort.

### User-Based vs. Item-Based

The project implements both approaches:

| Approach | How It Works | Used For |
|----------|-------------|----------|
| **Item-based CF** | Find movies with similar rating patterns → predict from user's ratings on those movies | Movie recommendations, rating prediction |
| **User-based CF** | Find users with similar rating vectors (cosine similarity, min 5 co-rated movies) → identify taste matches | "Similar Users" feature |

Item-based CF was chosen as the primary prediction method because:
- Item similarities are more stable over time (movie taste changes less than user behavior).
- Precomputation is straightforward — compute once at startup, serve instantly.
- Scales better: item-item matrix is smaller than user-user in most real systems.

### Evaluation

The dataset is pre-split into training (25.6M ratings) and test (3.2M ratings) sets. We evaluate on 10,000 sampled test ratings that fall within our 1,500×1,500 matrix.

| Metric | Value | Interpretation |
|--------|-------|----------------|
| **RMSE** | **0.7962** | On average, predictions are ~0.8 stars off (penalizes large errors) |
| **MAE** | **0.5994** | On average, predictions are ~0.6 stars off (uniform penalty) |

**Context:** Published benchmarks on MovieLens typically report RMSE of 0.85–1.0 for basic CF methods. Our RMSE of 0.80 is competitive, likely because we sample the most active users/movies (denser matrix = better signal).

### Potential Improvements

- **Matrix factorization (SVD/ALS):** Would likely reduce RMSE by 5-10% by capturing latent factors.
- **Genre-weighted similarity:** Blend content-based genre overlap with collaborative similarity.
- **Larger K or adaptive K:** Some movies benefit from more neighbors.
- **Time-aware weighting:** Weight recent ratings more heavily.

---

## D. Visualization

### 1. Rating Distribution

Most ratings fall between 3.0 and 4.0. Users tend to rate movies they like (selection bias — people don't usually finish and rate movies they dislike). The distribution is left-skewed with a peak at 4.0.

![Rating Distribution](static/rating_dist.png)

### 2. Ratings per Movie

This shows the classic long-tail distribution: a small number of popular movies receive hundreds of ratings, while most movies have relatively few. This is why we sample the most-rated movies — sparse columns produce unreliable similarities.

![Ratings per Movie](static/ratings_per_movie.png)

### 3. Genre Distribution

Drama and Comedy dominate the dataset with the most movies. Niche genres like Film-Noir, IMAX, and Documentary have far fewer entries. This affects recommendation diversity — the system naturally leans toward genres with more data.

![Genre Distribution](static/genre_dist.png)

### 4. Matrix Sparsity

Our sampled 1,500×1,500 matrix has **43.66% density** (982,330 non-zero entries out of 2.25M cells). This is significantly denser than the full dataset, which makes our item-item similarity computation more reliable.

---

## E. Web Application

The system is served as a Flask web application with the following features:

### No-Login Movie Search
Users can search for any movie by title and immediately see recommendations — no account needed. An autocomplete search bar queries the movie database in real-time.

### Genre-Grouped Recommendations
Recommendations are organized with tabs by genre. For example, searching for "The Matrix" shows similar movies, with tabs to filter by just "Action", just "Sci-Fi", or just "Thriller".

### Genre Browsing
Users can browse top-rated movies by genre, with clickable genre tags throughout the interface for easy navigation.

### User Login (Optional)
Users can log in with a dataset user ID to access:
- **My Ratings** — all movies they've rated, sorted by rating
- **For You** — personalized predictions grouped by genre
- **Similar Users** — other users with the most similar taste (cosine similarity, minimum 5 co-rated movies)

### Technical Stack
- **Backend:** Python/Flask, SQLite, NumPy
- **Frontend:** Single-template Jinja2 HTML with vanilla CSS/JS
- **Model:** Precomputed at startup (~30 seconds), served from memory

---

## Summary

We built an item-based collaborative filtering recommender system on MovieLens 32M data that achieves an RMSE of 0.7962 and MAE of 0.5994 on held-out test data. The system demonstrates that rating patterns alone — without content features like plot summaries or actor lists — can produce useful, genre-aware recommendations through a simple and responsive web interface.
