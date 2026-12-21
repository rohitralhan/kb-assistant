# Commands for the KB assistant (CLAUDE.md "Commands"). Services (make up/down) come in phase 3.
SPLIT ?= dev
RUNS ?= 3
KIND ?= --kind article --kind solution

.PHONY: test lint selftest fetch parse eval eval-search

test:
	uv run pytest -q

lint:
	uv run ruff format --check src tests eval
	uv run ruff check src tests eval

selftest:
	uv run python eval/run_eval.py --self-test

fetch:
	uv run kba fetch $(KIND)

parse:
	uv run kba parse $(KIND)

eval:
	uv run python eval/run_eval.py --split $(SPLIT) --runs $(RUNS)

eval-search:
	uv run python eval/run_eval.py --mode search --split $(SPLIT)
