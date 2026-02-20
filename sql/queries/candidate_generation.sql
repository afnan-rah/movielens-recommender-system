-- Candidate generation from user's high-rated train history using co-rating overlap.
-- Example:
-- sqlite3 -header -column db/movies_shared.db \
--   -cmd ".parameter init" \
--   -cmd ".parameter set :user_id 42" \
--   -cmd ".parameter set :min_seed_rating 4.0" \
--   -cmd ".parameter set :min_overlap_users 25" \
--   -cmd ".parameter set :row_limit 50" \
--   ".read sql/queries/candidate_generation.sql"

WITH user_seed_movies AS (
    SELECT DISTINCT movie_id
    FROM train_ratings
    WHERE user_id = :user_id
      AND rating >= :min_seed_rating
),
seed_watchers AS (
    SELECT DISTINCT tr.user_id
    FROM train_ratings tr
    JOIN user_seed_movies usm ON usm.movie_id = tr.movie_id
),
candidate_scores AS (
    SELECT
        tr.movie_id,
        COUNT(DISTINCT tr.user_id) AS overlap_users,
        AVG(tr.rating) AS candidate_avg_rating
    FROM train_ratings tr
    JOIN seed_watchers sw ON sw.user_id = tr.user_id
    WHERE tr.movie_id NOT IN (SELECT movie_id FROM user_seed_movies)
      AND tr.movie_id NOT IN (
          SELECT movie_id FROM train_ratings WHERE user_id = :user_id
      )
    GROUP BY tr.movie_id
)
SELECT
    cs.movie_id,
    m.title,
    m.release_year,
    cs.overlap_users,
    ROUND(cs.candidate_avg_rating, 4) AS candidate_avg_rating
FROM candidate_scores cs
JOIN movies m ON m.movie_id = cs.movie_id
WHERE cs.overlap_users >= :min_overlap_users
ORDER BY cs.overlap_users DESC, cs.candidate_avg_rating DESC
LIMIT :row_limit;
