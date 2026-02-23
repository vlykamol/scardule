.PHONY: help install lint format typecheck test run clean

help:
	@echo "Activity Intelligence - Development Commands"
	@echo ""
	@echo "  make install       Install project and dev dependencies"
	@echo "  make lint          Run linting (ruff check)"
	@echo "  make format        Auto-format code (ruff format)"
	@echo "  make typecheck     Run type checking (mypy)"
	@echo "  make test          Run all tests"
	@echo "  make test-cov      Run tests with coverage report"
	@echo "  make run           Run CLI (add ARGS='--camera --weight 75' to override)"
	@echo "  make clean         Remove build artifacts and cache"
	@echo ""

install:
	pip install -e ".[dev]"
	pre-commit install
	@echo "Installation complete!"

lint:
	ruff check src/ tests/

format:
	ruff format src/ tests/
	ruff check src/ tests/ --fix

typecheck:
	mypy src/activity_intelligence

test:
	pytest tests/ -v

test-cov:
	pytest tests/ -v --cov=src/activity_intelligence --cov-report=html --cov-report=term-missing
	@echo "Coverage report generated in htmlcov/index.html"

run:
	python -m activity_intelligence.app.cli $(ARGS)

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .mypy_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .ruff_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name htmlcov -exec rm -rf {} + 2>/dev/null || true
	find . -name .coverage -delete 2>/dev/null || true
	find . -name *.egg-info -type d -exec rm -rf {} + 2>/dev/null || true
	@echo "Cleaned up build artifacts"
