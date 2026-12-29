FROM python:3.13-slim

# A label for the run stamp, not a secret. Set it at build time: --build-arg APP_VERSION=$(git describe --tags --always)
ARG APP_VERSION=dev
ENV APP_VERSION=${APP_VERSION} \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DEEPEVAL_TELEMETRY_OPT_OUT=YES

RUN useradd --create-home --uid 1000 desk
WORKDIR /app

# Dependencies first, so a code change does not reinstall them. Scoring runs in the container, so both files.
COPY requirements.txt requirements-eval.txt ./
RUN pip install -r requirements-eval.txt

COPY --chown=desk:desk . .
RUN chown desk:desk /app
USER desk

EXPOSE 8501
# OPENAI_API_KEY and OPENAI_BASE_URL are passed at run time (docker run -e NAME), never baked in.
CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true", "--browser.gatherUsageStats=false"]
