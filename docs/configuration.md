# Configuration

Generated from the settings classes by `scripts/config_docs.py`; CI fails when it is out of date.
Every Python service reads environment variables with its prefix (and `.env` in development).

## kadr-api

| Variable | Type | Default |
|---|---|---|
| `KADR_ENV` | `str` | `dev` |
| `KADR_ROOT_PATH` | `str` | `` |
| `KADR_PUBLIC_BASE_URL` | `str` | `http://localhost:3000` |
| `KADR_PROMPTS_DIR` | `str | None` | `unset` |
| `KADR_MIGRATIONS_ROOT` | `str | None` | `unset` |
| `KADR_REGISTER_WITH_PLATFORM` | `bool` | `True` |
| `KADR_VIDEO_MEETING_BASE` | `str` | `https://meet.jit.si` |
| `KADR_CAREERS_BASE_URL` | `str` | `http://localhost:3100` |
| `KADR_SHAFAF_API_URL` | `str | None` | `unset` |
| `KADR_SOHBAT_WEB_URL` | `str | None` | `unset` |
| `KADR_TAVAN_WEB_URL` | `str | None` | `unset` |
| `KADR_API_PUBLIC_URL` | `str` | `http://localhost:8000` |
| `KADR_GATEWAY_BASE_URL` | `str | None` | `unset` |
| `KADR_DATABASE_URL` | `str` | `postgresql+asyncpg://kadr_app:kadr_app@localhost:5432/kadr` |
| `KADR_MIGRATION_DATABASE_URL` | `str` | `postgresql+asyncpg://kadr:kadr@localhost:5432/kadr` |
| `KADR_DB_POOL_SIZE` | `int` | `10` |
| `KADR_DB_MAX_OVERFLOW` | `int` | `5` |
| `KADR_REDIS_URL` | `str | None` | `unset` |
| `KADR_KAFKA_BOOTSTRAP` | `str` | `localhost:9092` |
| `KADR_BUS` | `str` | `kafka` |
| `KADR_OIDC_ISSUER` | `str` | `http://localhost:8080` |
| `KADR_OIDC_JWKS_URL` | `str` | `http://localhost:8080/.well-known/jwks.json` |
| `KADR_OIDC_AUDIENCE` | `str` | `kadr` |
| `KADR_PLATFORM_API_URL` | `str` | `http://localhost:8080/platform/v1` |
| `KADR_PLATFORM_TOKEN_URL` | `str` | `http://localhost:8080/oauth/token` |
| `KADR_PLATFORM_CLIENT_ID` | `str` | `kadr` |
| `KADR_PLATFORM_CLIENT_SECRET` | `SecretStr` | `secret` |
| `KADR_PLATFORM_AI_TIMEOUT` | `float` | `120.0` |
| `KADR_COMPACT_JOB_DRAFT` | `bool` | `False` |
| `KADR_TRUSTED_SERVICE_CLIENTS` | `list[str]` | `["kadr", "kadr-publisher", "kadr-intake", "kadr-screening"]` |
| `KADR_ENCRYPTION_MASTER_KEY` | `SecretStr` | `secret` |
| `KADR_PORTAL_TOKEN_TTL_DAYS` | `int` | `90` |
| `KADR_EMBEDDED_RELAY` | `bool` | `True` |
| `KADR_OTEL_ENDPOINT` | `str | None` | `unset` |
| `KADR_LOG_LEVEL` | `str` | `INFO` |
| `KADR_LOG_JSON` | `bool` | `True` |
| `KADR_CORS_ORIGINS` | `list[str]` | `["http://localhost:3000", "http://localhost:3100"]` |
| `KADR_INTAKE_MAX_ZIP_FILES` | `int` | `2000` |
| `KADR_CAPTCHA_DIFFICULTY` | `int` | `16` |
| `KADR_RATELIMIT_READ_PER_MINUTE` | `int` | `600` |
| `KADR_RATELIMIT_WRITE_PER_MINUTE` | `int` | `120` |
| `KADR_RATELIMIT_APPLY_PER_MINUTE` | `int` | `5` |
| `KADR_RATELIMIT_UPLOADS_PER_APPLY` | `int` | `4` |
| `KADR_RATELIMIT_PORTAL_LINKS_PER_HOUR` | `int` | `10` |
| `KADR_RATELIMIT_TRACKING_PER_MINUTE` | `int` | `120` |
| `KADR_RATELIMIT_CAPTCHA_PER_MINUTE` | `int` | `60` |
| `KADR_RATELIMIT_PORTAL_PER_MINUTE` | `int` | `30` |
| `KADR_RATELIMIT_PUBLIC_READ_PER_MINUTE` | `int` | `240` |
| `KADR_RATELIMIT_AI_PER_MINUTE` | `int` | `20` |
| `KADR_PAY_LIMITS_TOMAN` | `dict[str, tuple[int, int]]` | `{"month": [2000000, 200000000], "hour": [20000, 10000000]…` |
| `KADR_TRUSTED_PROXY_CIDRS` | `list[str]` | `["127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0…` |

## kadr-intake

| Variable | Type | Default |
|---|---|---|
| `KADR_INTAKE_ENV` | `str` | `dev` |
| `KADR_INTAKE_KAFKA_BOOTSTRAP` | `str` | `localhost:9092` |
| `KADR_INTAKE_API_URL` | `str` | `http://localhost:8000` |
| `KADR_INTAKE_PLATFORM_API_URL` | `str` | `http://localhost:8080/platform/v1` |
| `KADR_INTAKE_PLATFORM_TOKEN_URL` | `str` | `http://localhost:8080/oauth/token` |
| `KADR_INTAKE_CLIENT_ID` | `str` | `kadr-intake` |
| `KADR_INTAKE_CLIENT_SECRET` | `SecretStr` | `secret` |
| `KADR_INTAKE_DATABASE_URL` | `str | None` | `unset` |
| `KADR_INTAKE_DB_POOL_SIZE` | `int` | `4` |
| `KADR_INTAKE_DB_MAX_OVERFLOW` | `int` | `5` |
| `KADR_INTAKE_PORT` | `int` | `8011` |
| `KADR_INTAKE_LOG_LEVEL` | `str` | `INFO` |
| `KADR_INTAKE_LOG_JSON` | `bool` | `True` |
| `KADR_INTAKE_OTEL_ENDPOINT` | `str | None` | `unset` |
| `KADR_INTAKE_MAX_ATTEMPTS` | `int` | `5` |
| `KADR_INTAKE_MAX_FILE_BYTES` | `int` | `10485760` |
| `KADR_INTAKE_MAX_ZIP_FILES` | `int` | `2000` |
| `KADR_INTAKE_ZIP_PARALLELISM` | `int` | `2` |
| `KADR_INTAKE_VAGHT_SOURCE` | `str` | `https://vaght.resana.ai` |
| `KADR_INTAKE_SOHBAT_SOURCE` | `str` | `https://sohbat.resana.ai` |
| `KADR_INTAKE_PAZIRA_SOURCE` | `str` | `https://pazira.resana.ai` |
| `KADR_INTAKE_TAVAN_SOURCE` | `str` | `https://tavan.resana.ai` |

## kadr-screening

| Variable | Type | Default |
|---|---|---|
| `KADR_SCREENING_ENV` | `str` | `dev` |
| `KADR_SCREENING_KAFKA_BOOTSTRAP` | `str` | `localhost:9092` |
| `KADR_SCREENING_API_URL` | `str` | `http://localhost:8000` |
| `KADR_SCREENING_PLATFORM_API_URL` | `str` | `http://localhost:8080/platform/v1` |
| `KADR_SCREENING_PLATFORM_TOKEN_URL` | `str` | `http://localhost:8080/oauth/token` |
| `KADR_SCREENING_CLIENT_ID` | `str` | `kadr-screening` |
| `KADR_SCREENING_CLIENT_SECRET` | `SecretStr` | `secret` |
| `KADR_SCREENING_DATABASE_URL` | `str | None` | `unset` |
| `KADR_SCREENING_DB_POOL_SIZE` | `int` | `4` |
| `KADR_SCREENING_DB_MAX_OVERFLOW` | `int` | `5` |
| `KADR_SCREENING_PORT` | `int` | `8012` |
| `KADR_SCREENING_LOG_LEVEL` | `str` | `INFO` |
| `KADR_SCREENING_LOG_JSON` | `bool` | `True` |
| `KADR_SCREENING_OTEL_ENDPOINT` | `str | None` | `unset` |
| `KADR_SCREENING_MAX_ATTEMPTS` | `int` | `5` |
| `KADR_SCREENING_RETRY_INTERVAL_SECONDS` | `int` | `300` |
| `KADR_SCREENING_RETRY_WINDOW_HOURS` | `int` | `24` |
| `KADR_SCREENING_RESCREEN_PER_MINUTE` | `int` | `60` |

## kadr-publisher

| Variable | Type | Default |
|---|---|---|
| `KADR_PUBLISHER_ENV` | `str` | `dev` |
| `KADR_PUBLISHER_KAFKA_BOOTSTRAP` | `str` | `localhost:9092` |
| `KADR_PUBLISHER_API_URL` | `str` | `http://localhost:8000` |
| `KADR_PUBLISHER_PLATFORM_API_URL` | `str` | `http://localhost:8080/platform/v1` |
| `KADR_PUBLISHER_PLATFORM_TOKEN_URL` | `str` | `http://localhost:8080/oauth/token` |
| `KADR_PUBLISHER_CLIENT_ID` | `str` | `kadr-publisher` |
| `KADR_PUBLISHER_CLIENT_SECRET` | `SecretStr` | `secret` |
| `KADR_PUBLISHER_DATABASE_URL` | `str | None` | `unset` |
| `KADR_PUBLISHER_DB_POOL_SIZE` | `int` | `4` |
| `KADR_PUBLISHER_DB_MAX_OVERFLOW` | `int` | `5` |
| `KADR_PUBLISHER_PORT` | `int` | `8013` |
| `KADR_PUBLISHER_LOG_LEVEL` | `str` | `INFO` |
| `KADR_PUBLISHER_LOG_JSON` | `bool` | `True` |
| `KADR_PUBLISHER_OTEL_ENDPOINT` | `str | None` | `unset` |
| `KADR_PUBLISHER_MAX_ATTEMPTS` | `int` | `5` |
| `KADR_PUBLISHER_STATS_INTERVAL_SECONDS` | `int` | `3600` |
| `KADR_PUBLISHER_SCHEDULE_INTERVAL_SECONDS` | `int` | `30` |
| `KADR_PUBLISHER_COMPANION_SYNC_INTERVAL_SECONDS` | `int` | `900` |
| `KADR_PUBLISHER_ATTEMPTS` | `int` | `3` |
| `KADR_PUBLISHER_CAREERS_REVALIDATE_URL` | `str | None` | `unset` |
| `KADR_PUBLISHER_CAREERS_REVALIDATE_SECRET` | `SecretStr` | `required` |

## kadr-platform

| Variable | Type | Default |
|---|---|---|
| `PLATFORM_ENV` | `Literal['dev', 'test', 'e2e', 'staging', 'production']` | `dev` |
| `PLATFORM_ISSUER` | `str` | `http://localhost:8080` |
| `PLATFORM_PUBLIC_URL` | `str` | `http://localhost:8080` |
| `PLATFORM_BRAND_NAME_FA` | `str` | `رسانا` |
| `PLATFORM_BRAND_NAME_EN` | `str` | `Resana` |
| `PLATFORM_SUPPORT_EMAIL` | `str` | `support@localhost` |
| `PLATFORM_DATABASE_URL` | `str` | `postgresql+asyncpg://platform:platform@localhost:5432/platform` |
| `PLATFORM_REDIS_URL` | `str | None` | `unset` |
| `PLATFORM_KAFKA_BOOTSTRAP` | `str | None` | `unset` |
| `PLATFORM_SECRET_KEY` | `SecretStr` | `required` |
| `PLATFORM_SESSION_COOKIE` | `str` | `resana_session` |
| `PLATFORM_SESSION_DAYS` | `int` | `30` |
| `PLATFORM_ACCESS_TOKEN_TTL` | `int` | `900` |
| `PLATFORM_REFRESH_TOKEN_DAYS` | `int` | `30` |
| `PLATFORM_SERVICE_TOKEN_TTL` | `int` | `3600` |
| `PLATFORM_LOGIN_CODE_TTL_MINUTES` | `int` | `10` |
| `PLATFORM_OTP_TTL_MINUTES` | `int` | `5` |
| `PLATFORM_SECURE_COOKIES` | `bool` | `False` |
| `PLATFORM_CLIENTS` | `list[ClientConfig]` | `[]` |
| `PLATFORM_ALLOW_DYNAMIC_REGISTRATION` | `bool` | `True` |
| `PLATFORM_STAFF_EMAILS` | `list[str]` | `[]` |
| `PLATFORM_SMTP_HOST` | `str | None` | `unset` |
| `PLATFORM_SMTP_PORT` | `int` | `587` |
| `PLATFORM_SMTP_USERNAME` | `str | None` | `unset` |
| `PLATFORM_SMTP_PASSWORD` | `SecretStr | None` | `unset` |
| `PLATFORM_SMTP_STARTTLS` | `bool` | `True` |
| `PLATFORM_SMTP_TLS` | `bool` | `False` |
| `PLATFORM_MAIL_FROM` | `str` | `Resana <no-reply@localhost>` |
| `PLATFORM_INBOUND_DOMAIN` | `str` | `in.localhost` |
| `PLATFORM_INBOUND_SMTP_HOST` | `str` | `0.0.0.0` |
| `PLATFORM_INBOUND_SMTP_PORT` | `int` | `2525` |
| `PLATFORM_INBOUND_MAX_BYTES` | `int` | `15728640` |
| `PLATFORM_SMS_PROVIDER` | `Literal['kavenegar', 'smsir'] | None` | `unset` |
| `PLATFORM_SMS_API_KEY` | `SecretStr | None` | `unset` |
| `PLATFORM_SMS_SENDER` | `str | None` | `unset` |
| `PLATFORM_SMS_TEMPLATE` | `str | None` | `unset` |
| `PLATFORM_TELEGRAM_API_BASE` | `str` | `https://api.telegram.org` |
| `PLATFORM_BALE_API_BASE` | `str` | `https://tapi.bale.ai` |
| `PLATFORM_EITAA_API_BASE` | `str` | `https://eitaayar.ir/api` |
| `PLATFORM_INTEGRATION_APPS` | `dict[str, dict[str, str]]` | `{}` |
| `PLATFORM_INTEGRATION_URLS` | `dict[str, str]` | `{}` |
| `PLATFORM_INTEGRATION_RETURN_ORIGINS` | `list[str]` | `[]` |
| `PLATFORM_STORAGE_BACKEND` | `Literal['filesystem', 's3']` | `filesystem` |
| `PLATFORM_STORAGE_PATH` | `str` | `./var/files` |
| `PLATFORM_S3_ENDPOINT` | `str | None` | `unset` |
| `PLATFORM_S3_BUCKET` | `str` | `resana-files` |
| `PLATFORM_S3_REGION` | `str` | `us-east-1` |
| `PLATFORM_S3_ACCESS_KEY` | `SecretStr | None` | `unset` |
| `PLATFORM_S3_SECRET_KEY` | `SecretStr | None` | `unset` |
| `PLATFORM_MAX_UPLOAD_BYTES` | `int` | `15728640` |
| `PLATFORM_CLAMD_HOST` | `str | None` | `unset` |
| `PLATFORM_CLAMD_PORT` | `int` | `3310` |
| `PLATFORM_REQUIRE_MALWARE_SCAN` | `bool` | `False` |
| `PLATFORM_LLM_PROVIDERS` | `list[LlmProvider]` | `[]` |
| `PLATFORM_LLM_PATIENCE_SECONDS` | `float` | `20.0` |
| `PLATFORM_LLM_DEADLINE_SECONDS` | `float` | `100.0` |
| `PLATFORM_EMBEDDING_PROVIDER` | `EmbeddingProvider | None` | `unset` |
| `PLATFORM_QDRANT_URL` | `str | None` | `unset` |
| `PLATFORM_QDRANT_API_KEY` | `SecretStr | None` | `unset` |
| `PLATFORM_QDRANT_COLLECTION` | `str` | `resana_vectors` |
| `PLATFORM_AI_PII_MASKING` | `bool` | `True` |
| `PLATFORM_AI_MAX_RETRIES` | `int` | `1` |
| `PLATFORM_AI_ASSIST_BUDGET_SECONDS` | `float` | `20.0` |
| `PLATFORM_COPILOT_ENGINE` | `Literal['structured', 'native']` | `structured` |
| `PLATFORM_COPILOT_MODE` | `Literal['steps', 'deep']` | `steps` |
| `PLATFORM_COPILOT_CHECKPOINTER` | `Literal['postgres', 'memory']` | `postgres` |
| `PLATFORM_PROMPTS_DIR` | `str | None` | `unset` |
| `PLATFORM_MIGRATIONS_ROOT` | `str | None` | `unset` |
| `PLATFORM_OCR_COMMAND` | `str | None` | `tesseract` |
| `PLATFORM_OCR_LANGUAGES` | `str` | `fas+eng` |
| `PLATFORM_ZARINPAL_MERCHANT_ID` | `SecretStr | None` | `unset` |
| `PLATFORM_ZARINPAL_SANDBOX` | `bool` | `True` |
| `PLATFORM_GOOGLE_CLIENT_ID` | `str | None` | `unset` |
| `PLATFORM_GOOGLE_CLIENT_SECRET` | `SecretStr | None` | `unset` |
| `PLATFORM_SSO` | `SsoProvider | None` | `unset` |
| `PLATFORM_PRODUCT_GATEWAY_TIMEOUT_SECONDS` | `float` | `8.0` |
| `PLATFORM_WEBHOOK_ALLOW_PRIVATE` | `bool` | `False` |
| `PLATFORM_WEBHOOK_TIMEOUT_SECONDS` | `float` | `10.0` |
| `PLATFORM_WEBHOOK_MAX_AGE_HOURS` | `int` | `24` |
| `PLATFORM_CORS_ORIGINS` | `list[str]` | `[]` |
| `PLATFORM_RATELIMIT_LOGIN_PER_MINUTE` | `int` | `10` |
| `PLATFORM_LOG_LEVEL` | `str` | `INFO` |
| `PLATFORM_LOG_JSON` | `bool` | `True` |
| `PLATFORM_OTEL_ENDPOINT` | `str | None` | `unset` |
| `PLATFORM_WORKERS_EMBEDDED` | `bool` | `False` |

## kadr-platform model catalog (start-up)

| Variable | Type | Default |
|---|---|---|
| `KADR_MODEL_CATALOG_MAX_MODELS` | `int` | `6` |
| `KADR_MODEL_CATALOG_MAX_EMBEDDING_MODELS` | `int` | `3` |
| `KADR_MODEL_CATALOG_MIN_CONTEXT` | `int` | `32768` |
| `KADR_MODEL_CATALOG_ALLOW_TOOL_ONLY` | `bool` | `True` |
| `KADR_MODEL_CATALOG_LOW_REASONING` | `bool` | `False` |
| `KADR_MODEL_CATALOG_CHAT_ALLOWLIST` | `list[str]` | `[]` |
| `KADR_MODEL_CATALOG_PREFER` | `list[str]` | `[]` |
| `KADR_MODEL_CATALOG_DENY` | `list[str]` | `[]` |
| `KADR_MODEL_CATALOG_TIMEOUT_SECONDS` | `float` | `20.0` |
| `KADR_MODEL_CATALOG_REQUIRED` | `bool` | `False` |

## kadr-web and kadr-careers

| Variable | Default | Used by |
|---|---|---|
| `KADR_API_INTERNAL_URL` | `http://localhost:8000` | kadr-web, kadr-careers |
| `OIDC_ISSUER` | `http://localhost:8080` | kadr-web |
| `OIDC_INTERNAL_URL` | `OIDC_ISSUER` | kadr-web |
| `OIDC_CLIENT_ID` | `kadr-web` | kadr-web |
| `OIDC_CLIENT_SECRET` | `required` | kadr-web |
| `WEB_PUBLIC_URL` | `http://localhost:3000` | kadr-web |
| `CAREERS_PUBLIC_URL` | `http://localhost:3100` | kadr-web, kadr-careers |
| `CAREERS_UPLOAD_ORIGINS` | `platform origin` | kadr-careers |
| `COOKIE_SECURE` | `true` | kadr-web, kadr-careers |
