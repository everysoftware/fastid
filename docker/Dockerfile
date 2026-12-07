ARG APP_DIR=fastid
ARG APP_PATH=/opt/$APP_DIR
ARG PYTHON_VERSION=3.12-bullseye
ARG UV_VERSION=0.13.6
ARG FASTID_VERSION=dev

FROM ghcr.io/astral-sh/uv:$UV_VERSION AS uv

#
# Stage: base
#

FROM python:$PYTHON_VERSION AS base
ARG APP_DIR
ARG APP_PATH

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PYTHONFAULTHANDLER=1

ENV UV_PROJECT_ENVIRONMENT=/opt/venv
ENV UV_PYTHON_DOWNLOADS=never
ENV UV_LINK_MODE=copy
ENV PATH="/opt/venv/bin:$PATH"

# Set environment
ENV APP_DIR=$APP_DIR

COPY --from=uv /uv /uvx /bin/

WORKDIR $APP_PATH
COPY ./uv.lock ./pyproject.toml ./

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-project

#
# Stage: dev
#
FROM base AS dev
ARG APP_DIR
ARG APP_PATH
ARG FASTID_VERSION=dev
ENV FASTID_VERSION=$FASTID_VERSION

# Install development tools into the same environment as runtime dependencies.
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-install-project

# Copy files
WORKDIR $APP_PATH
COPY ./$APP_DIR ./$APP_DIR
COPY ./migrations ./migrations
COPY ./alembic.ini ./
COPY ./templates ./templates
COPY ./static ./static

COPY ./docker/entrypoint-dev.sh /entrypoint-dev.sh
RUN chmod +x /entrypoint-dev.sh
ENTRYPOINT ["/entrypoint-dev.sh"]

#
# Stage: prod
#
FROM python:$PYTHON_VERSION AS prod
ARG APP_DIR
ARG APP_PATH
ARG FASTID_VERSION=dev

ENV PATH="/opt/venv/bin:$PATH"
ENV FASTID_VERSION=$FASTID_VERSION

WORKDIR $APP_PATH
COPY --from=base /opt/venv /opt/venv

# Set environment
ENV APP_DIR=$APP_DIR

# Copy files
COPY ./$APP_DIR ./$APP_DIR
COPY ./migrations ./migrations
COPY ./alembic.ini ./
COPY ./templates ./templates
COPY ./static ./static
COPY ./gunicorn.conf.py ./gunicorn.conf.py

# Entrypoint script
COPY ./docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh
ENTRYPOINT ["/entrypoint.sh"]

# Demo uses one worker because OAuth sessions are stored in memory.
FROM prod AS demo
COPY ./examples ./examples
ENTRYPOINT ["python", "-m", "uvicorn", "examples.demo.app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers", "--forwarded-allow-ips", "*"]

# Keep the default target compatible with existing production builds.
FROM prod AS production
