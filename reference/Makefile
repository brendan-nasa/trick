.PHONY: check lint format format-check typecheck test generate verify

check: lint format-check typecheck test

lint:
	ruff check .
	PYTHON_CPU_COUNT=1 djlint --lint templates test_browser.html
	biome lint --error-on-warnings --diagnostic-level=warn .

format:
	ruff format .
	biome format --write .

format-check:
	ruff format --check .
	biome format .

typecheck:
	ty check
	ty check --python-version 3.7 probe

test:
	python -m unittest -v

generate:
	python generate.py

verify:
	python generate.py --verify
