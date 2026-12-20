# nginx-unprivileged runs as uid 101 and listens on 8080, so no root is needed.
FROM nginxinc/nginx-unprivileged:1.31-alpine
ENV API_UPSTREAM=api:8000
COPY nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY nginx/proxy.inc /etc/nginx/snippets/proxy.inc
COPY public/ /usr/share/nginx/html/
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=3s --retries=3 CMD wget -qO- http://127.0.0.1:8080/healthz || exit 1
