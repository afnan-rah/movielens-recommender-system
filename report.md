# Movie Recommender System — Report

## A. Problem Definition

**Question:** Can we predict how a user will rate a movie they haven't seen, using only the ratings of other users?

We use the MovieLens 32M dataset (200K users, 87K movies, 32M ratings) and apply **item-based collaborative filtering** to:
1. Predict ratings for unseen movies.
2. Recommend top movies a user is likely to enjoy.
3. Identify users with similar taste.

## B. Feature Selection

**Primary feature:** The user-item rating matrix (ratings from 0.5 to 5.0).

We sample the top 1,500 most active users and 1,500 most-rated movies to keep computation feasible. This gives us a 1,500 × 1,500 matrix with manageable density.

Genre metadata (19 genres: Drama, Comedy, Action, etc.) is displayed alongside recommendations but is not used directly in the similarity computation — the algorithm relies purely on rating patterns.

**Why this works:** Users who rate similar movies similarly are likely to agree on unseen movies too. By finding movies with correlated rating patterns, we can infer preferences without needing content features.

## C. Model Training

### Algorithm: Item-Based Collaborative Filtering

1. **Mean-center** each user's ratings to remove individual bias (some users rate generously, others harshly).
2. **Compute cosine similarity** between every pair of movies based on their mean-centered rating vectors.
3. **Keep top-20 neighbors** per movie (the 20 most similar movies).
4. **Predict:** For a user-movie pair, take the weighted average of the user's ratings on the movie's neighbors, weighted by similarity.

### Evaluation

We evaluate on a held-out test set (10% of all ratings, ~3.2M total; we sample 10,000 for speed).

| Metric | Value |
|--------|-------|
| RMSE   | 0.7962 |
| MAE    | 0.5994 |

- **RMSE** (Root Mean Squared Error): penalizes large errors more heavily.
- **MAE** (Mean Absolute Error): average magnitude of prediction error.

Typical CF systems on MovieLens achieve RMSE around 0.85–1.0. Our sampled subset may differ slightly.

### Fallback

When no similar neighbors are found for a prediction, we fall back to the user's average rating, or 3.0 as a last resort.

## D. Visualization

### Rating Distribution
Most ratings cluster around 3.0–4.0, showing users tend to rate movies they like.

![Rating Distribution](static/rating_dist.png)

### Ratings per Movie
A few movies have many ratings; most have fewer. This long-tail distribution is typical.

![Ratings per Movie](static/ratings_per_movie.png)

### Genre Distribution
Drama and Comedy dominate the dataset. Niche genres like Film-Noir and IMAX have far fewer entries.

![Genre Distribution](static/genre_dist.png)

## E. Summary

We built an item-based collaborative filtering recommender that:
- Computes movie similarity from user rating patterns
- Predicts ratings with reasonable accuracy (RMSE < 1.0 typically)
- Serves recommendations through a simple Flask web interface
- Identifies similar users via cosine similarity on their rating vectors

The system demonstrates that even a straightforward nearest-neighbor approach on rating data can produce useful recommendations without requiring content features like plot summaries or actor lists.
