.PHONY: check lint format format-check typecheck test generate verify

DJLINT = PYTHON_CPU_COUNT=1 djlint

check: lint format-check typecheck test

lint:
	ruff check .
	$(DJLINT) --lint templates test_browser.html
	biome lint --error-on-warnings --diagnostic-level=warn .

format:
	ruff format .
	biome format --write .
	# djLint otherwise exits with 1 after successfully rewriting files.
	$(DJLINT) --reformat --warn --quiet templates

format-check:
	ruff format --check .
	biome format .
	$(DJLINT) --check templates

typecheck:
	ty check
	ty check --python-version 3.7 probe

test:
	python -m unittest -v

generate:
	python generate.py

verify:
	python generate.py --verify
