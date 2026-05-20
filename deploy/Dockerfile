# closegate hosted-demo image
#
# Stateless read-only demo seeded with the `saas` synthetic pack. The agent
# loop is in canned-response mode by default so the image does NOT need an
# Anthropic API key to boot. Set CLOSEGATE_LIVE_LLM=1 + ANTHROPIC_API_KEY at
# runtime to switch to live model calls.
#
# Build:
#   docker build -t closegate/demo -f deploy/Dockerfile .
#
# Run:
#   docker run --rm -p 8000:8000 -p 8001:8001 -p 5173:5173 closegate/demo
#
# Or fly.io / Render / Railway via deploy/fly.toml.

FROM python:3.12-slim AS base

# uv for the Python workspace, Node for the Vue UI.
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl \
        nodejs npm \
        sqlite3 \
    && rm -rf /var/lib/apt/lists/* \
    && curl -LsSf https://astral.sh/uv/install.sh | sh \
    && mv /root/.local/bin/uv /usr/local/bin/uv

WORKDIR /app

# Copy lockfile + workspace pyprojects first for layer caching.
COPY pyproject.toml uv.lock README.md ./
COPY packages/closegate_policy/pyproject.toml ./packages/closegate_policy/
COPY packages/closegate_engine/pyproject.toml ./packages/closegate_engine/
COPY packages/closegate_agent/pyproject.toml ./packages/closegate_agent/
COPY web/package.json web/package-lock.json ./web/

# Install workspace dependencies (no source code yet — fast rebuild on code changes).
RUN uv sync --frozen --no-install-workspace
RUN cd web && npm ci

# Now copy the rest of the source.
COPY . .

# Install the workspace itself (now that source is present).
RUN uv sync --frozen

# Build the web UI ahead of time so the runtime container is fast.
RUN cd web && npm run build

# Seed the demo database from the saas pack.
ENV CLOSEGATE_DB_PATH=/app/data/recon.db
ENV CLOSEGATE_SEED_DIR=/app/seed
RUN mkdir -p /app/data && uv run closegate-engine seed

# Hosted-demo defaults: canned responses, no live API calls, rate-limited.
ENV CLOSEGATE_LIVE_LLM=0
ENV CLOSEGATE_AGENT_PORT=8000
ENV CLOSEGATE_ENGINE_PORT=8001
ENV CLOSEGATE_WEB_PORT=5173

EXPOSE 8000 8001 5173

# Healthcheck probes the agent service.
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl --fail http://127.0.0.1:8000/healthz || exit 1

# Launch all three services in the foreground via the Makefile demo target.
CMD ["make", "demo"]
