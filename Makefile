# Everyday commands. Run `make help` for the list.
COMPOSE := docker compose -f compose.yaml -f compose.dev.yaml
CHART   := deploy/helm/outagewatch

.PHONY: help up down logs test lint fmt venv helm kind-up kind-deploy kind-down load

help:          ## Show this list
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

up:            ## Build and start the whole stack at http://localhost:8080
	$(COMPOSE) up -d --build

down:          ## Stop the stack (data is kept)
	$(COMPOSE) down

logs:          ## Follow api and worker logs
	$(COMPOSE) logs -f api worker

venv:          ## Create .venv with everything needed for tests and lint
	python3 -m venv .venv && .venv/bin/pip install -q -r api/requirements-dev.txt -r worker/requirements-dev.txt ruff==0.17.8

test:          ## Run api and worker tests against Postgres/Redis from the stack
	$(COMPOSE) up -d --wait db redis
	cd api && ../.venv/bin/python -m pytest --cov
	cd worker && ../.venv/bin/python -m pytest --cov

lint:          ## Lint and format-check Python
	.venv/bin/ruff check api worker && .venv/bin/ruff format --check api worker

fmt:           ## Fix formatting
	.venv/bin/ruff check --fix api worker; .venv/bin/ruff format api worker

helm:          ## Lint and render the chart for every environment
	for env in local dev prod; do helm lint $(CHART) -f $(CHART)/values-$$env.yaml && helm template ow $(CHART) -f $(CHART)/values-$$env.yaml >/dev/null || exit 1; done

kind-up:       ## Create the local cluster with ingress and cert-manager (Terraform)
	cd infra/terraform && terraform init -input=false && terraform apply

kind-deploy:   ## Build images, load them into kind and install the chart
	$(COMPOSE) build api worker web
	for c in api worker web; do docker tag outagewatch-$$c:dev local/outagewatch-$$c:dev && kind load docker-image local/outagewatch-$$c:dev --name outagewatch; done
	helm upgrade --install ow $(CHART) -n outagewatch --create-namespace -f $(CHART)/values-local.yaml --wait

kind-down:     ## Delete the local cluster
	cd infra/terraform && terraform destroy

load:          ## k6 load test against the kind ingress (50 users, about 3 minutes)
	k6 run -e BASE_URL=http://outagewatch.localtest.me:8088 loadtest/board.js
