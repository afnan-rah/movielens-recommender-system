-- Example:
-- sqlite3 -header -column db/movies_shared.db \
--   -cmd ".parameter init" \
--   -cmd ".parameter set :genre 'Comedy'" \
--   -cmd ".parameter set :min_ratings 200" \
--   -cmd ".parameter set :row_limit 20" \
--   ".read sql/queries/popular_by_genre.sql"

SELECT
    genre,
    movie_id,
    title,
    release_year,
    rating_count,
    avg_rating
FROM v_popular_by_genre
WHERE genre = :genre
  AND rating_count >= :min_ratings
ORDER BY avg_rating DESC, rating_count DESC
LIMIT :row_limit;
