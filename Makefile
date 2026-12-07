UV ?= uv
RUN = $(UV) run --locked

.PHONY: certs
certs:
	mkdir certs
	openssl rand -hex 32 > certs/secret.key
	openssl genrsa -out certs/jwt-private.pem 2048
	openssl rsa -in certs/jwt-private.pem -pubout -out certs/jwt-public.pem

.PHONY: deps
deps:
	docker compose -f compose.yml -f compose-dev.yml up postgres redis -d --build --remove-orphans --wait

.PHONY: up
up:
	docker compose -f compose.yml -f compose-dev.yml up --build --remove-orphans --wait

.PHONY: recreate
recreate:
	docker compose -f compose.yml -f compose-dev.yml up --build --force-recreate --remove-orphans --wait

.PHONY: start
start:
	docker compose -f compose.yml -f compose-dev.yml start

.PHONY: build
build:
	docker build -t fastid:latest -f docker/Dockerfile .

.PHONY: up-obs
up-obs:
	docker compose -f compose-dev.yml -f compose-observability.yml up --build --remove-orphans --wait

.PHONY: up-prod
up-prod:
	docker compose -f compose.yml -f compose-dev.yml -f compose-prod.yml up --build --remove-orphans --wait

.PHONY: up-prod-obs
up-prod-obs:
	docker compose -f compose.yml -f compose-dev.yml -f compose-prod.yml -f compose-obs.yml up --build --remove-orphans --wait

.PHONY: test
test:
	$(RUN) pytest . -x -s -v --ff -m 'not slow'

.PHONY: testcov
testcov:
	$(RUN) coverage run -m pytest -x --ff -m 'not slow'
	$(RUN) coverage combine
	$(RUN) coverage report --show-missing --skip-covered --sort=cover --precision=2
	$(RUN) coverage html
	rm .coverage*

.PHONY: stop
stop:
	docker compose -f compose.yml -f compose-dev.yml stop

.PHONY: down
down:
	docker compose -f compose.yml -f compose-dev.yml down

.PHONY: restart
restart:
	docker compose -f compose.yml -f compose-dev.yml restart

.PHONY: lint
lint:
	@echo "Running ruff linter (isort, flake, pyupgrade, etc. replacement)..."
	$(RUN) ruff check . --fix
	@echo "Running ruff formatter (black replacement)..."
	$(RUN) ruff format .
	@echo "Running codespell to find typos..."
	$(RUN) codespell .

.PHONY: lint-check
lint-check:
	$(RUN) ruff check .
	$(RUN) ruff format --check .

.PHONY: static
static:
	@echo "Running mypy..."
	$(RUN) mypy .

.PHONY: check
check:
	$(RUN) pre-commit run

.PHONY: check-all
check-all:
	$(RUN) pre-commit run --all-files

.PHONY: generate
generate: deps
	$(RUN) alembic revision -m "$(NAME)" --autogenerate
	$(RUN) alembic upgrade head
	$(RUN) alembic downgrade -1
	$(RUN) alembic upgrade head
	$(RUN) alembic downgrade -1

PHONY: upgrade
upgrade: deps
	$(RUN) alembic upgrade head

PHONY: downgrade
downgrade: deps
	$(RUN) alembic downgrade -1

# Windows only
PHONY: kill
kill:
	TASKKILL /F /IM python.exe
