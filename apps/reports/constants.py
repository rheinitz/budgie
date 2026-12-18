from datetime import timedelta

# Ready and failed exports are deleted this long after they finish.
EXPORT_TTL = timedelta(days=7)

# Pending or running exports one user may have at a time.
EXPORT_MAX_ACTIVE = 3
