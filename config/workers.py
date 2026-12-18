from uvicorn_worker import UvicornWorker


class BudgieUvicornWorker(UvicornWorker):
    # Django does not use the ASGI lifespan protocol; turning it off silences
    # a warning on every worker start.
    CONFIG_KWARGS = {**UvicornWorker.CONFIG_KWARGS, "lifespan": "off"}
