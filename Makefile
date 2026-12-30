.PHONY: dev seed down lint test integration e2e evals load docs

COMPOSE ?= docker compose
MAILPIT ?= http://localhost:8025

dev:
	$(COMPOSE) up --build --detach --wait
	$(MAKE) seed

seed:
	uv run --locked --package kadr-api python scripts/seed_demo.py --mailpit $(MAILPIT)

down:
	$(COMPOSE) down

lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy -p kadr_api -p kadr_common -p kadr_publisher -p kadr_intake -p kadr_screening -p kadr_platform
	uv run python scripts/check_no_comments.py
	uv run python scripts/check_platform_locales.py
	pnpm -r lint
	pnpm -r typecheck

test:
	uv run pytest -m "not integration and not contract and not e2e"
	pnpm --filter @kadr/web --filter @kadr/careers test

integration:
	uv run pytest -m integration

e2e:
	pnpm --filter @kadr/e2e exec playwright test --project=desktop --project=mobile

evals:
	uv run pytest prompts -o python_files=eval.py -p no:cacheprovider

load:
	pnpm load:smoke

docs:
	uv run --group docs python docs/diagrams/render.py
	uv run python scripts/config_docs.py
	uv run python -m kadr_common.event_schemas contracts/events
	pnpm --filter @kadr/e2e exec playwright test --project=demo
	docs/make-gifs.sh
