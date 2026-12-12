.DEFAULT_GOAL := help
Q ?= Quel est le chiffre d'affaires total en 2025 ?

help: ## affiche cette aide
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

setup: ## installe l'environnement (uv) + genere les fixtures
	uv sync
	uv run python fixtures/make_data.py

data: ## regenere fixtures/ventes.csv (deterministe)
	uv run python fixtures/make_data.py

smoke: ## verifie env + duckdb + appel LLM + tracing
	uv run python scripts/smoke.py

run: ## une question. make run Q="..."
	uv run python -c "import sys; sys.path.insert(0,'.'); from src.graph import answer; import json; print(json.dumps(answer(sys.argv[1]), ensure_ascii=False, indent=2))" "$(Q)"

eval: ## eval du graphe custom
	uv run python scripts/run_eval.py --target src.graph:answer --tag graph

eval-prebuilt: ## eval de la version create_agent (S11)
	uv run python scripts/run_eval.py --target src.prebuilt:answer --tag prebuilt

eval-fast: ## eval sur 3 exemples, pour debugger le harness
	uv run python scripts/run_eval.py --limit 3 --tag debug

sql: ## requete SQL directe. make sql S="SELECT ..."
	uv run python -c "import sys; sys.path.insert(0,'.'); from src.db import run_sql, format_result; print(format_result(run_sql(sys.argv[1])))" "$(S)"

clean: ## supprime les resultats d'eval
	rm -rf results .ruff_cache

.PHONY: help setup data smoke run eval eval-prebuilt eval-fast sql clean
