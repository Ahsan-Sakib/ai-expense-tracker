# Developer commands. Run `make help` for the list.
# Python environments are created with uv (https://docs.astral.sh/uv/).

PYTHON_VERSION ?= 3.12
PY_PROJECTS    := mcp_server backend

.PHONY: help setup setup-python fmt lint test check android-build android-test android-lint android-check test-e2e test-live-ai init-data run-mcp run-backend ai-health

help:
	@echo "setup          Create .venv in mcp_server/ and backend/ and install dev dependencies"
	@echo "fmt            Format Python code (ruff format)"
	@echo "lint           Lint + format check for both Python projects"
	@echo "test           Run pytest for both Python projects"
	@echo "check          lint + test (Python)"
	@echo "android-check  Build debug APK, run unit tests and Android Lint"
	@echo "test-e2e       Run only the end-to-end tests (real MCP server + backend over HTTP)"
	@echo "test-live-ai   Run the opt-in tests that call the real AI API (uses your Claude plan)"
	@echo "init-data      Create (or validate) data/expenses.xlsx"
	@echo "run-mcp        Start the MCP server on 127.0.0.1:8101/mcp"
	@echo "run-backend    Start the FastAPI backend on 127.0.0.1:8100"
	@echo "ai-health      Check that the AI API bridge answers GET /health"

setup: setup-python

setup-python:
	@for p in $(PY_PROJECTS); do \
		echo "==> $$p"; \
		(cd $$p && uv venv -q --allow-existing --python $(PYTHON_VERSION) .venv && \
		 uv pip install -q --python .venv/bin/python -r requirements-dev.txt) || exit 1; \
	done

fmt:
	@for p in $(PY_PROJECTS); do (cd $$p && .venv/bin/ruff format .) || exit 1; done

lint:
	@for p in $(PY_PROJECTS); do \
		echo "==> lint $$p"; \
		(cd $$p && .venv/bin/ruff check . && .venv/bin/ruff format --check .) || exit 1; \
	done

test:
	@for p in $(PY_PROJECTS); do \
		echo "==> test $$p"; \
		(cd $$p && .venv/bin/pytest -q) || exit 1; \
	done

check: lint test

test-e2e:
	cd backend && .venv/bin/pytest -q tests/test_e2e.py

test-live-ai:
	cd backend && RUN_LIVE_AI=1 .venv/bin/pytest -q -k live_ai

android-build:
	cd android && ./gradlew assembleDebug

android-test:
	cd android && ./gradlew testDebugUnitTest

android-lint:
	cd android && ./gradlew lintDebug

android-check:
	cd android && ./gradlew assembleDebug testDebugUnitTest lintDebug

init-data:
	cd mcp_server && .venv/bin/python -m expense_mcp.spreadsheet

run-mcp:
	cd mcp_server && .venv/bin/python -m expense_mcp.server

run-backend:
	cd backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8100 --reload

ai-health:
	@curl -fsS -m 5 "$${AI_API_BASE_URL:-http://127.0.0.1:8791}/health" && echo
