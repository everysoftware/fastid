ARG APP_DIR=fastid
ARG APP_PATH=/opt/$APP_DIR
ARG PYTHON_VERSION=3.12-bullseye
ARG POETRY_VERSION=2.2.1

#
# Stage: base
#

FROM python:$PYTHON_VERSION AS base
ARG APP_DIR
ARG APP_PATH
ARG POETRY_VERSION

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PYTHONFAULTHANDLER=1

ENV POETRY_VERSION=$POETRY_VERSION
ENV POETRY_HOME="/opt/poetry"
ENV POETRY_VIRTUALENVS_IN_PROJECT=true
ENV POETRY_NO_INTERACTION=1

# Set environment
ENV APP_DIR=$APP_DIR

RUN pip install "poetry==$POETRY_VERSION"
ENV PATH="$POETRY_HOME/bin:$PATH"

WORKDIR $APP_PATH
COPY ./poetry.lock ./pyproject.toml ./

RUN poetry self add poetry-plugin-export
RUN poetry install --only main --no-root
RUN poetry export --without-hashes --only main -f requirements.txt -o requirements.txt

#
# Stage: dev
#
FROM base AS dev
ARG APP_DIR
ARG APP_PATH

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

ENV PIP_NO_CACHE_DIR=on
ENV PIP_DISABLE_PIP_VERSION_CHECK=on
ENV PIP_DEFAULT_TIMEOUT=100

WORKDIR $APP_PATH
COPY --from=base $APP_PATH/requirements.txt ./
RUN python -m pip install -r requirements.txt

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
