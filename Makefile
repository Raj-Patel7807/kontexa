.PHONY: help setup dev up down logs clean \
	test test-backend test-frontend test-integration \
	lint format format-check typecheck coverage check build \
	db-upgrade db-downgrade db-revision db-current db-history db-check db-stamp \
	docker-build docker-up docker-down docker-logs

COMPOSE_FILE := infrastructure/docker/docker-compose.yml

help: ## Display available Makefile commands and descriptions
	@echo "Kontexa Development Commands:"
	@echo "  make setup            - Install backend (uv) and frontend (npm) dependencies"
	@echo "  make dev              - Run the API, the worker and the frontend"
	@echo "  make up / down / logs - Start, stop, or tail Docker Compose services"
	@echo "  make test             - Run backend and frontend test suites"
	@echo "  make test-backend     - Run backend pytest suite"
	@echo "  make test-frontend    - Run frontend test suite"
	@echo "  make test-integration - Run backend integration tests"
	@echo "  make lint             - Run ruff linter (backend) and ESLint (frontend)"
	@echo "  make format           - Format backend Python code with ruff"
	@echo "  make format-check     - Check backend formatting without modifying files"
	@echo "  make typecheck        - Run mypy (backend) and tsc --noEmit (frontend)"
	@echo "  make coverage         - Run backend pytest with coverage report"
	@echo "  make check            - Run lint, format-check, typecheck, and test"
	@echo "  make build            - Build frontend Next.js production bundle"
	@echo "  make db-upgrade       - Apply Alembic migrations to head"
	@echo "  make db-downgrade     - Roll back one Alembic revision (-1)"
	@echo "  make db-revision      - Create a new Alembic revision (MSG='...')"
	@echo "  make db-current       - Show current Alembic revision"
	@echo "  make db-history       - Show Alembic migration history"
	@echo "  make db-check         - Compare the models with the migrated database"
	@echo "  make db-stamp         - Stamp database with head revision"
	@echo "  make docker-build     - Build Docker Compose images"
	@echo "  make docker-up        - Start Docker Compose stack in background"
	@echo "  make docker-down      - Stop Docker Compose stack"
	@echo "  make docker-logs      - Tail Docker Compose logs"

setup: ## Install backend and frontend dependencies
	cd backend && uv sync
	cd frontend && npm install

dev: ## Run development environment locally
	(cd backend && uv run uvicorn kontexa.main:app --reload --port 8000) & \
	(cd backend && uv run python -m kontexa.worker.main) & \
	cd frontend && npm run dev

up: docker-up ## Alias for docker-up
down: docker-down ## Alias for docker-down
logs: docker-logs ## Alias for docker-logs

test: test-backend test-frontend ## Run backend and frontend test suites

test-backend: ## Run backend pytest suite
	cd backend && uv run pytest

test-frontend: ## Run frontend test suite
	cd frontend && npm test

test-integration: ## Run backend integration tests
	cd backend && uv run pytest tests/integration

lint: ## Run code linter checks
	cd backend && uv run ruff check .
	cd frontend && npm run lint

format: ## Format backend codebase
	cd backend && uv run ruff format .

format-check: ## Verify backend formatting
	cd backend && uv run ruff format --check .

typecheck: ## Run static type checks
	cd backend && uv run mypy
	cd frontend && npm run typecheck

coverage: ## Run backend pytest with coverage
	cd backend && uv run pytest --cov=kontexa --cov-report=term-missing

check: lint format-check typecheck test ## Run full verification suite

build: ## Build frontend production application
	cd frontend && npm run build

db-upgrade: ## Apply Alembic migrations
	cd backend && uv run alembic upgrade head

db-downgrade: ## Roll back one Alembic revision
	cd backend && uv run alembic downgrade -1

db-revision: ## Create a new Alembic revision (usage: make db-revision MSG="description")
	cd backend && uv run alembic revision --autogenerate -m "$(MSG)"

db-current: ## Show current Alembic revision
	cd backend && uv run alembic current

db-history: ## Show Alembic migration history
	cd backend && uv run alembic history

db-check: ## Compare the models with the migrated database
	cd backend && uv run alembic check

db-stamp: ## Stamp database with head revision
	cd backend && uv run alembic stamp head

docker-build: ## Build Docker Compose images
	docker compose -f $(COMPOSE_FILE) build

docker-up: ## Start Docker Compose services
	docker compose -f $(COMPOSE_FILE) up -d

docker-down: ## Stop Docker Compose services
	docker compose -f $(COMPOSE_FILE) down

docker-logs: ## Tail Docker Compose logs
	docker compose -f $(COMPOSE_FILE) logs -f

clean: ## Remove caches and build artifacts
	rm -rf backend/.pytest_cache backend/.ruff_cache backend/.mypy_cache frontend/.next
