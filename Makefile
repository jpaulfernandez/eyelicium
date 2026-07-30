.PHONY: doctor bootstrap autonomous test-unit lint typecheck test-integration-fixtures release-validate clean

PYTHON := uv run python
pytest := uv run pytest

doctor:
	@python3 -m thumbnail_signal.cli doctor

bootstrap:
	@python3 -m thumbnail_signal.cli bootstrap

autonomous:
	@python3 -m thumbnail_signal.cli run --stage autonomous

test-unit:
	@uv run pytest tests/unit/ -v

test-integration-fixtures:
	@uv run pytest tests/integration/ -v

lint:
	@uv run ruff check src/ tests/

typecheck:
	@uv run mypy src/

release-validate: lint typecheck test-unit test-integration-fixtures
	@python3 -m thumbnail_signal.cli validate-release

clean:
	rm -rf .venv artifacts/ .state/
