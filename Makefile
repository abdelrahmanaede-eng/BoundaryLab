.PHONY: help install dev test lint typecheck e2e docker-up docker-down demo migrate

help:
	@echo "BoundaryLab development commands"
	@echo "  install       Install backend and frontend dependencies"
	@echo "  dev           Start API (:8000) and frontend (:3000)"
	@echo "  test          Run backend pytest and frontend vitest"
	@echo "  e2e           Run Playwright end-to-end user journey"
	@echo "  lint          Run ruff and next lint"
	@echo "  typecheck     Run mypy and tsc"
	@echo "  migrate       Run Alembic migrations"
	@echo "  docker-up     Start full stack with Docker Compose"
	@echo "  docker-down   Stop Docker Compose stack"

install:
	python -m venv .venv
	.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
	cd frontend && npm install

dev-api:
	cd backend && DEMO_AUTO_LOAD=true ../.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8000

dev-web:
	cd frontend && npm run dev

dev:
	$(MAKE) dev-api & $(MAKE) dev-web

test:
	cd backend && ../.venv/Scripts/python.exe -m pytest -q
	cd frontend && npm test

e2e:
	cd frontend && npm run test:e2e

lint:
	cd backend && ../.venv/Scripts/python.exe -m ruff check app tests
	cd frontend && npm run lint

typecheck:
	cd backend && ../.venv/Scripts/python.exe -m mypy app --ignore-missing-imports
	cd frontend && npx tsc --noEmit

migrate:
	cd backend && ../.venv/Scripts/python.exe -m alembic upgrade head

docker-up:
	docker compose up --build

docker-down:
	docker compose down

demo:
	curl -X POST http://localhost:8000/api/demo/load
