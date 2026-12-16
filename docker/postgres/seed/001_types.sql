INSERT INTO categories_type (category, name, created_at, updated_at)
SELECT defaults.category, defaults.name, now(), now()
FROM (
    VALUES
        ('income', 'Salary'),
        ('expense', 'Groceries'),
        ('savings', 'Emergency Fund'),
        ('investments', 'Stocks')
) AS defaults(category, name)
WHERE NOT EXISTS (
    SELECT 1
    FROM categories_type AS existing
    WHERE existing.category = defaults.category
      AND lower(existing.name) = lower(defaults.name)
)
ON CONFLICT (category, name) DO NOTHING;
