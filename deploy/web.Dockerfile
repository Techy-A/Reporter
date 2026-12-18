# Builds both front ends and serves them with Caddy. Build context: the repository root.
FROM node:20-slim AS build
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
COPY frontend/shared/package.json shared/
COPY frontend/admin/package.json admin/
COPY frontend/portal/package.json portal/
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# The real apps, plus the read-only click-through demo (recorded sample company, no server calls).
RUN npm run build && npm run build:demo

FROM caddy:2
COPY deploy/Caddyfile /etc/caddy/Caddyfile
COPY --from=build /src/admin/dist /srv/admin
COPY --from=build /src/portal/dist /srv/portal
COPY --from=build /src/dist-demo /srv/demo
