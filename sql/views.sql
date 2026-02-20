CREATE VIEW IF NOT EXISTS v_user_history AS
SELECT
    r.user_id,
    r.movie_id,
    m.title,
    m.release_year,
    r.rating,
    r.timestamp AS rated_at_unix,
    r.split
FROM ratings r
JOIN movies m ON m.movie_id = r.movie_id;

CREATE VIEW IF NOT EXISTS v_popular_by_genre AS
SELECT
    g.name AS genre,
    m.movie_id,
    m.title,
    m.release_year,
    COUNT(r.rating) AS rating_count,
    ROUND(AVG(r.rating), 4) AS avg_rating
FROM train_ratings r
JOIN movies m ON m.movie_id = r.movie_id
JOIN movie_genres mg ON mg.movie_id = m.movie_id
JOIN genres g ON g.genre_id = mg.genre_id
GROUP BY g.name, m.movie_id, m.title, m.release_year;

CREATE VIEW IF NOT EXISTS v_genre_counts AS
SELECT
    g.name AS genre,
    COUNT(DISTINCT mg.movie_id) AS movie_count
FROM genres g
LEFT JOIN movie_genres mg ON mg.genre_id = g.genre_id
GROUP BY g.name;
