# Makefile for ReAct Agent deployment

# Default values
AWS_ACCOUNT_ID ?= 050752611625
AWS_PROFILE ?= okta-bt-genai-infra-dev
AWS_REGION ?= us-west-2
ECR_REPOSITORY ?= langgraph-react-agent
IMAGE_TAG ?= latest

.PHONY: build deploy build-prod help clean
build:
	./build.sh --account-id $(AWS_ACCOUNT_ID) --profile $(AWS_PROFILE) \
			--region $(AWS_REGION) --repository $(ECR_REPOSITORY) \
			--tag $(IMAGE_TAG)

.PHONY: build-prod
build-prod:
	@$(MAKE) build AWS_PROFILE=ProductionProfile IMAGE_TAG=prod-$(shell date +%Y%m%d-%H%M%S)

clean:
	@echo "Cleaning up Docker images..."
	@docker images | grep $(ECR_REPOSITORY) | awk '{print $$3}' | xargs -r docker rmi -f || true

.PHONY: help
help:
	@echo "Available targets:"
	@echo "  make build                    - Build and push Docker image"
	@echo "  make build-prod              - Build production image with timestamp"
	@echo ""
	@echo "Variables:"
	@echo "  AWS_ACCOUNT_ID=$(AWS_ACCOUNT_ID)"
	@echo "  AWS_PROFILE=$(AWS_PROFILE)"
	@echo "  AWS_REGION=$(AWS_REGION)"
	@echo "  ECR_REPOSITORY=$(ECR_REPOSITORY)"
	@echo "  IMAGE_TAG=$(IMAGE_TAG)"
	@echo ""
	@echo "Usage examples:"
	@echo "  make build"
	@echo "  make build AWS_PROFILE=MyProfile IMAGE_TAG=v1.0.0"