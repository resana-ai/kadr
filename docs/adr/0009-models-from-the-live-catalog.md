# 0009 · Free models come from the provider's live catalog, not from a list in the repository

- **Status:** accepted
- **Date:** 2026-12-07
- **Amends:** [0004](0004-free-models-behind-the-ai-gateway.md)

## Context

The free model ids listed in `.env.dev` and the test configuration were retired by OpenRouter within weeks (`minimax/minimax-m3.1-flash:free`, `liquid/lfm-2.5-2.6b:free`, `liquid/lfm-2.5-embedding-350m:free`). Every retirement broke AI features until someone edited the list. Model ids are configuration that changes outside our control.

## Decision

- A provider in `PLATFORM_LLM_PROVIDERS` or `PLATFORM_EMBEDDING_PROVIDER` with an empty `models` list is filled at start-up from the provider's own catalog (`GET {base_url}/models`, `GET {base_url}/embeddings/models`) by `python -m kadr_common.model_catalog exec <module> …`, which then starts the platform with the resolved configuration. Compose and the Helm chart start `kadr_platform serve` and `kadr_platform worker` this way.
- Selection is deterministic and needs no list: free models only when `require_free` is on, no aliases, text output, at least `KADR_MODEL_CATALOG_MIN_CONTEXT` tokens, structured output support ranked `json_schema` (structured outputs) before `json_object` (response format) before tool calling, then longer context and newer models first. `KADR_MODEL_CATALOG_PREFER` and `KADR_MODEL_CATALOG_DENY` take glob patterns; `KADR_MODEL_CATALOG_MAX_MODELS` caps the list.
- A provider that lists models explicitly is left as it is.
- For a reproducible test, `KADR_MODEL_CATALOG_CHAT_ALLOWLIST` takes a JSON array of exact IDs. Empty means unrestricted. A listed ID must still be present, satisfy all other filters, and have entirely zero pricing when `require_free` is enabled. A missing selection does not silently authorize a different model. Embedding selection is unchanged.
- `KADR_MODEL_CATALOG_LOW_REASONING=true` opts into low reasoning effort and the provider's default temperature on OpenRouter models advertising the reasoning parameter. Other providers and models retain their sampling configuration. Enabling `KADR_TEST_FREE_CHAT_ONLY=1` for the integration harness selects this mode, disables provider data collection, and avoids reading the development environment file or configuring embeddings.
- When the catalog cannot be reached the provider is dropped and AI features take their non-AI paths, unless `KADR_MODEL_CATALOG_REQUIRED` is on, in which case start-up fails.
- Integration tests and prompt evals resolve the dev providers against the same live catalog.

## Consequences

- A retired model disappears from the catalog and from the next start-up without a code change. The router's 404 cool-down covers models retired while a process runs.
- Quality is protected by the JSON-schema validation, repair and fallback of 0004, not by hand-picking models; evals keep running against whatever the catalog yields.
- Resana Core v2's router (catalog snapshot, routes such as `fast` and `smart`) replaces this start-up step in phase 2.

## When a free embedding model retires

The [embedding catalogue](https://openrouter.ai/api/v1/embeddings/models) and the chat catalogue change independently. A successful embedding response can contain only paid models. In that case, keep `require_free` enabled. The resolver emits `model_catalog.embeddings_disabled` with the provider name, catalogue size and reason `no_eligible_models`. It clears the embedding setting and retains eligible chat models. A failed HTTP request still stops startup when the catalogue is required.

In the platform, the direct embedding endpoint returns HTTP 503 with `ai_unavailable` until a provider is configured. Vector collections can still use the local hashing embedder. That retrieval path does not call a paid provider. When a qualifying free model returns, restart the platform and worker to refresh both catalogues. Check the reported model before comparing search results.

The live integration suite compares each selection against the prices and capabilities in the same response. A separate retirement test covers ordering, limits, removal and return of a free model even when the current catalogue only offers paid models.

## Short job drafts on slower models

For a single-language job composed of 2–12 distinct short lines, `KADR_COMPACT_JOB_DRAFT=1` enables one structured response that assigns each numbered line to duties, required skills, preferences or omissions. Each source number must appear exactly once. The application preserves the editor's wording, renders localised section titles and checks the original lines for unsafe wording. It keeps the model and prompt version with the draft. There are no invented salary figures, contact links or automatic rejection questions. A recruiter must confirm suggestions.

This option defaults to off. Translation, long lists and narrative notes keep the full writer. If compact output is missing, duplicated or malformed, the normal retry policy applies. The original notes and intervening edits stay available. To disable the short mode, remove the setting and restart the draft worker. Register the `prompts/kadr/job_brief` version with the selected platform before enabling the option.
