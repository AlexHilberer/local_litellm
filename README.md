# local_litellm

[LiteLLM](https://docs.litellm.ai) as the one gateway for every LLM of the homelab. Apps call it (OpenAI-compatible) with their own LiteLLM key instead of Microsoft Foundry directly.

| What | Where |
|------|-------|
| API and admin UI | `https://litellm.hilberer.dev`, host port 8040 |
| State (keys, spend, request logs) | central PostgreSQL, schema and role `litellm` (`central_postgres/schemas/litellm`) |
| Admin UI login | OIDC through authentik (`local-authentik/blueprints/litellm.yaml`), only group `homelab-admins` |
| API login | LiteLLM keys; the master key (`LITELLM_MASTER_KEY` in `.env`) creates one virtual key per app in the UI |
| Models | `config.yaml`: `gpt-6-luna`, `gpt-6.1-terra` (chat and Responses API), `text-embedding-3-small` (embeddings), all at Foundry (`FOUNDRY_API_BASE` is the resource address plus `/openai/v1`); `prebuilt-read` (Azure Document Intelligence OCR, `/v1/ocr`, address and key in `DOCINT_API_BASE` / `DOCINT_API_KEY`) |

The model names are the deployment names the apps send today, so switching an app later means a new base URL and key, nothing else. Document Intelligence is OCR rather than an LLM, but it is registered too (Expense-Tracker uses `prebuilt-read` on the free F0 tier; the model test spends one page of that quota). The admin UI is at `/ui/`; `/` redirects there, the API docs moved to `/docs`, and the login page goes straight to authentik.

## Apps

Containers reach the gateway at `http://host.docker.internal:8040` (`extra_hosts: host.docker.internal:host-gateway`); each app has its own virtual key (created in the admin UI or with `POST /key/generate`, restricted to the models it needs) in its git-ignored `.env`:

| App | Settings | Models |
|-----|----------|--------|
| SkillAtlas (jobs container) | `MODEL_ENDPOINT=http://host.docker.internal:8040`, `MODEL_API_PATH=/v1`, `MODEL_API_KEY` | `gpt-6-luna`, `text-embedding-3-small` |
| Expense-Tracker | `LLM_ENDPOINT=http://host.docker.internal:8040/v1/responses`, `LLM_API_KEY` | `gpt-6-luna`, `gpt-6.1-terra`, `text-embedding-3-small` |
| CertPrepper | `MODEL_PROVIDER=openai`, `MODEL_ENDPOINT=http://host.docker.internal:8040/v1`, `MODEL_API_KEY` | `gpt-6-luna`, `gpt-6.1-terra`, `text-embedding-3-small` |

Expense-Tracker's Document Intelligence (`AZURE_DOCINT_*`) is not routed through the gateway: the app needs Azure's native result (words, coordinates), which `/v1/ocr` does not return, and a pass-through route cannot be limited per key without a LiteLLM Enterprise licence. `prebuilt-read` stays registered for OCR use.

## Setup

1. `central_postgres/scripts/create-project.sh litellm`, then `docker compose run --rm schemas` there (creates the schema, the role and `secrets/litellm.password`).
2. `cp .env.example .env` (git-ignored, mode 600) and fill it in: a master key and a salt key (`sk-` plus random characters; **never change the salt key afterwards**, it encrypts stored keys), the database password from the secret above, the Foundry address and key, and `GENERIC_CLIENT_SECRET` (the same value as `LITELLM_CLIENT_SECRET` in `local-authentik/.env`).
3. `docker compose up -d`. The first start creates about 280 tables and indexes, which takes minutes on the Pi.
4. `python3 scripts/test_models.py` calls every model through the gateway in the shapes the apps use (chat, Responses API with a strict JSON schema, embeddings with `dimensions`) and prints one line each.

## Rotating the Foundry key

Change `FOUNDRY_API_KEY` in `.env` and run `docker compose up -d`. Apps never see this key once they use the gateway.

## Metrics

`callbacks: ["prometheus"]` exposes `/metrics` (requests, tokens, spend, latency per model). The endpoint needs a key; the Prometheus of `local-monitoring` uses a key limited to that route. A change to `config.yaml` needs `docker compose restart litellm`.

## MLflow traces

`callbacks: [..., "mlflow"]` writes every call (prompt, answer, model, tokens, latency) as a trace to experiment `litellm-gateway` in `local_mlflow` (tab Traces). The gateway reaches MLflow over `host.docker.internal:8130` (`MLFLOW_PORT`). Prompts and answers are stored in plain text, so the traces hold receipt and exam content too. The stock image has no MLflow client, so the `Dockerfile` adds `mlflow-skinny` (same version as the server). After a change to the `Dockerfile` run `docker compose build` before `up -d`, the deploy workflow does not build.

## Tests

`python3 -m unittest discover -s tests` checks offline that every configured model is covered by the model test, that the config holds no secret values and that the base image is pinned. `scripts/test_models.py` needs the running gateway.

## Updates

The image is pinned to a version and digest on purpose (a gateway holds the model key; no automatic updates). To update, read the release notes, change both in the `Dockerfile`, rebuild, push, and run `scripts/test_models.py`.

## Pitfalls

- A first start creates indexes with `CREATE INDEX CONCURRENTLY`, which waits for every older transaction in the database. A long transaction of another project (an idle `pg_try_advisory_xact_lock` session) stalls it for its whole duration, and LiteLLM retries for 10 minutes at a time. Start the gateway for the first time while no long job runs, or build the indexes without `CONCURRENTLY` in schema `litellm` by hand (the tables are empty).
- The config is a bind mount, so the deploy recreates the container to pick up changes (about a minute without the gateway).
- SSO is free for up to five users (LiteLLM licence); a licence key is not needed for a single admin.
