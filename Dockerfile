# Build: compile the dependencies (mysqlclient needs gcc) into a virtualenv with uv
FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim AS build

RUN apt-get update && apt-get install -y --no-install-recommends gcc pkg-config default-libmysqlclient-dev \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /usr/src/app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=0

RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --frozen --no-dev


# Runtime: same Python, only the MySQL client library (and curl for the Coolify healthcheck)
FROM python:3.14-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends libmariadb3 curl \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /usr/src/app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/usr/src/app/.venv/bin:$PATH" \
    DJANGO_SETTINGS_MODULE=cla_votes.settings.coolify

COPY --from=build /usr/src/app/.venv .venv
COPY . .

RUN chmod +x entrypoint.sh
EXPOSE 8000
CMD ["/usr/src/app/entrypoint.sh"]
