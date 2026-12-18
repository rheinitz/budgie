ARG PYTHON_IMAGE=python:3.12-slim
FROM ${PYTHON_IMAGE} AS base

ARG APP_USER=budgie
ARG APP_GROUP=budgie
ARG ENV_USER_ID=10001
ARG ENV_GROUP_ID=10001

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN groupadd --gid "${ENV_GROUP_ID}" "${APP_GROUP}" \
    && useradd --uid "${ENV_USER_ID}" --gid "${APP_GROUP}" --create-home "${APP_USER}"

WORKDIR /app

COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY --chown=${ENV_USER_ID}:${ENV_GROUP_ID} . /app
RUN mkdir -p /app/staticfiles /app/media /app/private/exports \
    && chown "${ENV_USER_ID}:${ENV_GROUP_ID}" \
        /app/staticfiles /app/media /app/private /app/private/exports \
    && install -m 755 docker/web/entrypoint.sh /usr/local/bin/budgie-entrypoint

USER ${ENV_USER_ID}:${ENV_GROUP_ID}

ENTRYPOINT ["/usr/local/bin/budgie-entrypoint"]
CMD ["gunicorn", "config.asgi:application", "-c", "docker/web/gunicorn.conf.py"]

FROM base AS dev

FROM base AS prod
