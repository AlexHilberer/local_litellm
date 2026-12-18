# CLAUDE.md

LiteLLM gateway of the homelab, see `README.md`. Rules from `/home/pi/CLAUDE.md` apply: one-line imperative commit messages, stage specific files, plain `git push` of the current branch, never commit `.env` or any key, talk to Alexander in German, code and commits in English.

- `docker-compose.yml`: the pinned image (version and digest), port 8040, network `central_postgres`. `config.yaml`: models, no secret values (`os.environ/...` only).
- Every model in `config.yaml` needs a check in `scripts/test_models.py` (`tests/test_config.py` enforces it). Run both after any change; the model test needs the running gateway and `.env`.
- Never print `.env`. The Foundry key is the one the apps also use; rotating it means changing it here.
- A change to this repo redeploys through `.github/workflows/deploy.yml` (rsync, then `docker compose up -d`); `.env` stays on the Pi.
