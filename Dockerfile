# LiteLLM plus the MLflow client, so the "mlflow" callback can write traces. Same version and digest as before.
FROM ghcr.io/berriai/litellm:v1.114.1@sha256:978a6546f3789c5632eed2416c3fd9e908632d7ce330ab9ba3d48fe1022029d6
USER root
RUN python -m ensurepip --upgrade >/dev/null 2>&1; python -m pip install --no-cache-dir mlflow-skinny==3.19.0 \
 && python -c "import mlflow, litellm; print(mlflow.__version__)"
USER nonroot
