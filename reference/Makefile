.PHONY: check lint format typecheck test generate verify

check: lint typecheck test
	ruff format --check .

lint:
	ruff check .
	PYTHON_CPU_COUNT=1 djlint --lint templates test_browser.html
	biome lint --error-on-warnings --diagnostic-level=warn \
		templates/*.js templates/*.css test_lookup.js test_browser.html

format:
	ruff format .

typecheck:
	ty check
	ty check --python-version 3.7 probe

test:
	python -m unittest -v

generate:
	python generate.py

verify:
	python generate.py --verify
