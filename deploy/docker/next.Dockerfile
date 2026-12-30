ARG NODE_VERSION=24
ARG MIRROR=docker.io

FROM ${MIRROR}/library/node:${NODE_VERSION}-alpine AS base
RUN --mount=type=secret,id=ca,required=false \
    if [ -s /run/secrets/ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/ca SSL_CERT_FILE=/run/secrets/ca; fi && \
    apk add --no-cache libc6-compat && npm install --global pnpm@10.28.0
WORKDIR /repo

FROM base AS deps
ARG APP=web
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY apps/${APP}/package.json apps/${APP}/
COPY packages/ui/package.json packages/ui/
COPY packages/ts-config/package.json packages/ts-config/
RUN --mount=type=cache,id=pnpm,target=/root/.local/share/pnpm/store \
    --mount=type=secret,id=ca,required=false \
    if [ -s /run/secrets/ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/ca; fi && \
    pnpm install --frozen-lockfile

FROM deps AS build
ARG APP=web
COPY packages packages
COPY apps/${APP} apps/${APP}
COPY apps/api/openapi.json apps/api/openapi.json
ENV NEXT_TELEMETRY_DISABLED=1
ARG RESANA_DISCOVERY_URL
ARG NIROO_PUBLIC_URL
ARG FORI_WEB_URL
RUN pnpm --filter "@kadr/${APP}" build

FROM ${MIRROR}/library/node:${NODE_VERSION}-alpine AS runtime
# Refresh BusyBox and its matching applets without changing the Node runtime.
RUN apk add --no-cache --upgrade 'busybox>=1.38.0-r12'
ARG APP=web
ARG PORT=3000
ARG VERSION=dev
ARG REVISION=unknown
ARG CREATED=unknown
LABEL org.opencontainers.image.source="https://github.com/resana-ai/kadr" \
      org.opencontainers.image.vendor="Resana AI" \
      org.opencontainers.image.title="kadr-${APP}" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${REVISION}" \
      org.opencontainers.image.created="${CREATED}" \
      org.opencontainers.image.licenses="LicenseRef-Proprietary"
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=${PORT} HOSTNAME=0.0.0.0 APP=${APP}
WORKDIR /app
RUN rm -rf /usr/local/lib/node_modules /usr/local/bin/npm /usr/local/bin/npx /usr/local/bin/corepack /opt/yarn* /usr/local/bin/yarn* && \
    addgroup -S -g 10001 app && adduser -S -u 10001 -G app app
COPY --from=build --chown=10001:10001 /repo/apps/${APP}/.next/standalone ./
COPY --from=build --chown=10001:10001 /repo/apps/${APP}/.next/static ./apps/${APP}/.next/static
COPY --from=build --chown=10001:10001 /repo/apps/${APP}/public ./apps/${APP}/public
USER 10001
EXPOSE ${PORT}
CMD ["sh", "-c", "exec node apps/${APP}/server.js"]
