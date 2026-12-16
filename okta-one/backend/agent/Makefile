.DEFAULT_GOAL := help
SHELL         := /bin/bash

.PHONY: help chat chat-stream eval-local eval-local-no-judge eval-local-known-bad eval-remote eval-flows eval-hr-case eval-hr-case-smoke eval-hr-case-download eval-hr-case-rerun eval-it-case eval-it-case-smoke eval-it-case-download eval-it-case-rerun eval-smoke seed-dataset seed-known-bad refresh-dry refresh-approve build-phase2 build-phase2-dry eval-pr-regression

help: ## Show available make targets
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-22s\033[0m %s\n", $$1, $$2}'

chat: ## Start interactive CLI chat session (non-streaming) against local dev server
	python3 -m evals.chat

chat-stream: ## Start interactive CLI chat session (streaming with interim status events)
	python3 -m evals.chat --stream

eval-local: ## Run local evaluation against the sanity-small dataset
	python3 -m evals.run_local

eval-local-no-judge: ## Run local eval without G-Eval (faster, no Bedrock cost)
	EVAL_LLM_JUDGE_CAP=0 python3 -m evals.run_local

eval-local-known-bad: ## Run main eval + known-bad regression dataset
	python3 -m evals.run_local --known-bad

eval-remote: ## Run evals against deployed agent (requires LANGGRAPH_URL)
	python3 -m evals.run_local --remote

eval-flows: ## Run graph flow regression eval against local dev server (requires LANGGRAPH_DEV_URL)
	python3 -m evals.run_flows

eval-hr-case: ## Run HR-case evals on a LangSmith dataset (real MCP, no tickets created; DATASET=train|test)
	python3 -m evals.mcp.servicenow.hr_case.run_hr_case $(if $(DATASET),--dataset $(DATASET),)

eval-hr-case-smoke: ## Smoke one random HR-case row before a full run (DATASET=train|test)
	python3 -m evals.mcp.servicenow.hr_case.run_hr_case --limit 1 $(if $(DATASET),--dataset $(DATASET),)

eval-hr-case-download: ## Download an HR-case experiment's runs + feedback as JSON (EXPERIMENT=<id>)
	@test -n "$(EXPERIMENT)" || (echo "Usage: make eval-hr-case-download EXPERIMENT=<experiment-id>" && exit 2)
	python3 -m evals.mcp.servicenow.hr_case.run_hr_case --download-experiment $(EXPERIMENT)

eval-hr-case-rerun: ## Re-run an HR-case experiment's errored rows, then merge (EXPERIMENT=<id>)
	@test -n "$(EXPERIMENT)" || (echo "Usage: make eval-hr-case-rerun EXPERIMENT=<experiment-id>" && exit 2)
	python3 -m evals.mcp.servicenow.hr_case.run_hr_case --rerun-experiment $(EXPERIMENT)

eval-it-case: ## Run IT-case evals on a LangSmith dataset (real MCP, no incidents created; DATASET=train|test)
	python3 -m evals.mcp.servicenow.it_case.run_it_case $(if $(DATASET),--dataset $(DATASET),)

eval-it-case-smoke: ## Smoke one random IT-case row before a full run (DATASET=train|test)
	python3 -m evals.mcp.servicenow.it_case.run_it_case --limit 1 $(if $(DATASET),--dataset $(DATASET),)

eval-it-case-download: ## Download an IT-case experiment's runs + feedback as JSON (EXPERIMENT=<id>)
	@test -n "$(EXPERIMENT)" || (echo "Usage: make eval-it-case-download EXPERIMENT=<experiment-id>" && exit 2)
	python3 -m evals.mcp.servicenow.it_case.run_it_case --download-experiment $(EXPERIMENT)

eval-it-case-rerun: ## Re-run an IT-case experiment's errored rows, then merge (EXPERIMENT=<id>)
	@test -n "$(EXPERIMENT)" || (echo "Usage: make eval-it-case-rerun EXPERIMENT=<experiment-id>" && exit 2)
	python3 -m evals.mcp.servicenow.it_case.run_it_case --rerun-experiment $(EXPERIMENT)

eval-smoke: ## Run single-turn smoke test against local dev server
	python3 -m evals.smoke

seed-dataset: ## Seed the LangSmith sanity-small dataset with hand-crafted examples
	python3 -m evals.datasets.seed_datasets

seed-known-bad: ## Seed the known-bad regression dataset
	python3 -m evals.datasets.create_known_bad

extract-prod: ## Extract production conversations into LangSmith eval datasets
	python3 -m evals.datasets.extract_production

extract-prod-dry: ## Preview production extraction without uploading
	python3 -m evals.datasets.extract_production --dry-run

refresh-dry: ## Preview reference answer refresh (old vs new, no changes)
	python3 -m evals.datasets.refresh_references --dry-run

refresh-approve: ## Update dataset references with current agent outputs
	python3 -m evals.datasets.refresh_references --approve

build-phase2-dry: ## Preview Phase 2 dataset composition without uploading
	python3 -m evals.datasets.build_phase2 --dry-run

build-phase2: ## Build Phase 2 datasets (pr-regression + trajectory-regression)
	python3 -m evals.datasets.build_phase2

eval-pr-regression: ## Run evals on Phase 2 pr-regression dataset (remote)
	python3 -m evals.run_local --remote --dataset pr-regression
