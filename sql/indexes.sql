CREATE INDEX IF NOT EXISTS idx_ratings_movie ON ratings(movie_id);
CREATE INDEX IF NOT EXISTS idx_ratings_user ON ratings(user_id);
CREATE INDEX IF NOT EXISTS idx_ratings_timestamp ON ratings(timestamp);
CREATE INDEX IF NOT EXISTS idx_ratings_split_user ON ratings(split, user_id);
CREATE INDEX IF NOT EXISTS idx_ratings_split_movie ON ratings(split, movie_id);

CREATE INDEX IF NOT EXISTS idx_train_ratings_user ON train_ratings(user_id);
CREATE INDEX IF NOT EXISTS idx_train_ratings_movie ON train_ratings(movie_id);
CREATE INDEX IF NOT EXISTS idx_val_ratings_user ON val_ratings(user_id);
CREATE INDEX IF NOT EXISTS idx_val_ratings_movie ON val_ratings(movie_id);
CREATE INDEX IF NOT EXISTS idx_test_ratings_user ON test_ratings(user_id);
CREATE INDEX IF NOT EXISTS idx_test_ratings_movie ON test_ratings(movie_id);

CREATE INDEX IF NOT EXISTS idx_tags_movie ON tags(movie_id);
CREATE INDEX IF NOT EXISTS idx_tags_user ON tags(user_id);
CREATE INDEX IF NOT EXISTS idx_tags_tag_id ON tags(tag_id);

CREATE INDEX IF NOT EXISTS idx_movie_genres_genre ON movie_genres(genre_id);
CREATE INDEX IF NOT EXISTS idx_links_imdb ON links(imdb_id);
CREATE INDEX IF NOT EXISTS idx_links_tmdb ON links(tmdb_id);
