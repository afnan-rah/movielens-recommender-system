-- Example:
-- sqlite3 -header -column db/movies_shared.db \
--   -cmd ".parameter init" \
--   -cmd ".parameter set :user_id 42" \
--   -cmd ".parameter set :row_limit 25" \
--   ".read sql/queries/user_history.sql"

SELECT
    user_id,
    movie_id,
    title,
    release_year,
    rating,
    split,
    rated_at_unix
FROM v_user_history
WHERE user_id = :user_id
ORDER BY rated_at_unix DESC
LIMIT :row_limit;
