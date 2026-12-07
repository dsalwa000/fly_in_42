SYS_PYTHON ?= python3.10

VENV   := venv
PYTHON := $(VENV)/bin/python
PIP    := $(PYTHON) -m pip

DEPS := pygame-ce flake8 mypy pytest

MAP ?= maps/hard/02_capacity_hell.txt

MYPY_FLAGS := --warn-return-any --warn-unused-ignores --ignore-missing-imports \
              --disallow-untyped-defs --check-untyped-defs

.PHONY: install run visual demo debug lint lint-strict test clean fclean

install:
	$(SYS_PYTHON) -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install $(DEPS)

run:
	$(PYTHON) main.py $(MAP)

visual:
	$(PYTHON) main.py $(MAP) --visual

demo:
	$(PYTHON) main.py maps/easy/02_simple_fork.txt --demo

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
