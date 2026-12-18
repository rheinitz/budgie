ARG NGINX_IMAGE=nginx:1.30-alpine
FROM ${NGINX_IMAGE} AS base

COPY config/nginx.conf /etc/nginx/nginx.conf
COPY config/locations.conf /etc/nginx/locations.conf
COPY config/proxy.conf /etc/nginx/proxy.conf

FROM base AS dev
COPY config/dev.conf /etc/nginx/conf.d/default.conf

FROM base AS prod
COPY config/prod.conf.template /etc/nginx/templates/default.conf.template
