ARG PYTHON_VERSION=3.14
ARG UV_VERSION=0.11.32
ARG MIRROR=docker.io

FROM ghcr.io/astral-sh/uv:${UV_VERSION} AS uv

FROM ${MIRROR}/library/python:${PYTHON_VERSION}-slim AS build
COPY --from=uv /uv /uvx /bin/
ARG APP
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /src
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=secret,id=ca,required=false \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=apps,target=apps \
    --mount=type=bind,source=packages,target=packages \
    if [ -s /run/secrets/ca ]; then export SSL_CERT_FILE=/run/secrets/ca; fi && \
    uv sync --locked --no-dev --package "kadr-${APP}" --no-install-workspace
COPY pyproject.toml uv.lock ./
COPY packages/py-common packages/py-common
COPY apps apps
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=secret,id=ca,required=false \
    if [ -s /run/secrets/ca ]; then export SSL_CERT_FILE=/run/secrets/ca; fi && \
    uv sync --locked --no-dev --package "kadr-${APP}" --no-editable
RUN mkdir -p /out/app && \
    if [ "${APP}" = "intake" ]; then \
      mkdir -p /out/app/ocr-fonts && \
      cp apps/platform/src/kadr_platform/web/static/fonts/* /out/app/ocr-fonts/ && \
      cp apps/web/public/fonts/Estedad.woff2 apps/web/public/fonts/Estedad-OFL.txt /out/app/ocr-fonts/; \
    fi && \
    if [ -f "apps/${APP}/alembic.ini" ]; then cp -r "apps/${APP}/alembic.ini" "apps/${APP}/migrations" /out/app/; fi && \
    if [ -d "apps/${APP}/prompts" ]; then cp -r "apps/${APP}/prompts" /out/app/prompts; fi
COPY prompts /out/prompts

FROM ${MIRROR}/library/python:${PYTHON_VERSION}-slim AS runtime
ARG APP
ARG APT_PACKAGES=""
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
RUN --mount=type=secret,id=ca,required=false \
    if [ "${APP}" = intake ]; then APT_PACKAGES="${APT_PACKAGES} fonts-dejavu-core fonts-freefont-ttf fonts-noto-core tesseract-ocr tesseract-ocr-eng tesseract-ocr-fas"; fi && \
    if [ -n "${APT_PACKAGES}" ]; then \
      if [ -s /run/secrets/ca ]; then \
        printf 'Acquire::https::CaInfo "/run/secrets/ca";\n' > /etc/apt/apt.conf.d/99ca; \
      fi && \
      apt-get update && \
      printf '%s\n' "${APT_PACKAGES}" > /tmp/resana-packages && \
      xargs -r -a /tmp/resana-packages apt-get install --yes --no-install-recommends -- && \
      rm -rf /var/lib/apt/lists/* /etc/apt/apt.conf.d/99ca /tmp/resana-packages; \
    fi && \
    rm -rf /usr/local/lib/python3*/site-packages/pip /usr/local/lib/python3*/site-packages/pip-* \
      /usr/local/lib/python3*/ensurepip /usr/local/bin/pip* && \
    groupadd --system --gid 10001 app && \
    useradd --system --uid 10001 --gid 10001 --home-dir /nonexistent --shell /usr/sbin/nologin app && \
    install -d -o 10001 -g 10001 /var/lib/platform/files
COPY --from=build --chown=10001:10001 /opt/venv /opt/venv
COPY --from=build --chown=10001:10001 /out/app /app
COPY --from=build --chown=10001:10001 /out/prompts /app/product-prompts
ENV PATH="/opt/venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    XDG_CACHE_HOME=/tmp/cache \
    KADR_MIGRATIONS_ROOT=/app \
    KADR_PROMPTS_DIR=/app/product-prompts/kadr \
    PLATFORM_MIGRATIONS_ROOT=/app \
    PLATFORM_PROMPTS_DIR=/app/prompts
WORKDIR /app
USER 10001:10001
EXPOSE 8000
ENTRYPOINT ["python", "-m"]
CMD ["kadr_api"]
