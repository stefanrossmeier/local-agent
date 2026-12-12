FROM ghcr.io/astral-sh/uv:0.13.14 AS uv
FROM python:3.12.12-slim-bookworm
COPY --from=uv /uv /usr/local/bin/uv
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false \
    ANONYMIZED_TELEMETRY=false LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false
RUN apt-get update && apt-get install -y --no-install-recommends iproute2 util-linux && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project && \
    useradd --create-home --uid 1000 agent && \
    mkdir /storage /sessions && chown agent:agent /storage /sessions
COPY app.py agent.py rag.py sessions.py ./
COPY tests ./tests
COPY LICENSE THIRD_PARTY_NOTICES.md ./
COPY third_party ./third_party
COPY .streamlit/config.toml ./.streamlit/config.toml
COPY --chmod=755 entrypoint.sh /usr/local/bin/local-agent-entrypoint
ENV HOME=/home/agent
ENTRYPOINT ["local-agent-entrypoint"]
EXPOSE 8501
CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true", "--browser.gatherUsageStats=false", "--client.toolbarMode=minimal"]
