# closegate container image
#
# Single image, three services. The container's role is picked by the
# SERVICE env var (engine | agent | web | demo) and the auto-seed
# behavior is controlled by CLOSEGATE_SEED_PACK. See deploy/entrypoint.sh
# for the full branching logic.
#
# Build:
#   docker build -t closegate -f deploy/Dockerfile .
#
# Run as a consolidated demo (engine + agent + web in one container,
# the fly.io / Render / Railway one-click path):
#   docker run --rm -p 8000:8000 -p 8001:8001 -p 5173:5173 closegate
#
# Run as part of docker-compose (three services, one image each):
#   docker compose up
# (see docker-compose.yml at the repo root)

FROM python:3.12-slim AS base

# uv for the Python workspace, Node for the Vue UI build, sqlite3 for the
# auto-seed empty-DB probe in entrypoint.sh.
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

# Defaults — overridable at run time via -e or docker-compose env.
ENV CLOSEGATE_DB_PATH=/app/data/recon.db
ENV CLOSEGATE_SEED_DIR=/app/seed
ENV CLOSEGATE_SEED_PACK=saas
ENV CLOSEGATE_LIVE_LLM=0
ENV CLOSEGATE_ENV=dev
ENV CLOSEGATE_AGENT_PORT=8000
ENV CLOSEGATE_ENGINE_PORT=8001
ENV CLOSEGATE_WEB_PORT=5173
ENV SERVICE=demo

EXPOSE 8000 8001 5173

# Healthcheck probes the agent service. Adjust internal port if changed.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl --fail "http://127.0.0.1:${CLOSEGATE_AGENT_PORT}/healthz" || exit 1

# Install the entrypoint and branch on SERVICE env var. Auto-seeds on first
# start when the DB is empty (controlled by CLOSEGATE_SEED_PACK).
COPY deploy/entrypoint.sh /usr/local/bin/closegate-entrypoint
RUN chmod +x /usr/local/bin/closegate-entrypoint

ENTRYPOINT ["closegate-entrypoint"]
