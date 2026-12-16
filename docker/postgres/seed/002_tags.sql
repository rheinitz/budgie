INSERT INTO tags_tag (name, color, created_at, updated_at)
VALUES
    ('needs', 'primary', now(), now()),
    ('wants', 'secondary', now(), now())
ON CONFLICT (name) DO NOTHING;
