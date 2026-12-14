SYS_PYTHON ?= python3

VENV   := venv
PYTHON := $(VENV)/bin/python
PIP    := $(PYTHON) -m pip

DEPS := pygame-ce flake8 mypy pytest

MAP ?= maps/medium/02_circular_loop.txt

MYPY_FLAGS := --warn-return-any --warn-unused-ignores --ignore-missing-imports \
              --disallow-untyped-defs --check-untyped-defs

.PHONY: install run visual debug lint lint-strict test clean fclean

install:
	@$(SYS_PYTHON) -c 'import sys; sys.exit(sys.version_info < (3, 10))' \
		|| { echo "Error: Python >= 3.10 is required, '$(SYS_PYTHON)' is" \
			"$$($(SYS_PYTHON) --version 2>&1)" >&2; exit 1; }
	$(SYS_PYTHON) -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install $(DEPS)

run:
	$(PYTHON) main.py $(MAP)

visual:
	$(PYTHON) main.py $(MAP) --visual

debug:
	$(PYTHON) -m pdb main.py $(MAP)

lint:
	$(PYTHON) -m flake8 .
	$(PYTHON) -m mypy . $(MYPY_FLAGS)

lint-strict:
	$(PYTHON) -m flake8 .
	$(PYTHON) -m mypy . --strict

test:
	$(PYTHON) -m pytest -q

clean:
	find . -path ./$(VENV) -prune -o -type d -name __pycache__ -exec rm -rf {} +
	rm -rf .mypy_cache .pytest_cache

fclean: clean
	rm -rf $(VENV)
