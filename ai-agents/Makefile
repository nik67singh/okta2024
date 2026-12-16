# ========================
# MCP ECS Deployment Makefile
# ========================

# === CONFIG ===
AWS_REGION       ?= us-west-2
PROJECT_NAME     ?= mcp
CLUSTER_NAME     ?= okta-mcp-cluster
IMAGE_TAG        ?= latest  # Changed to always use 'latest' for faster iteration

# ECS networking (set once)
SUBNET_IDS       ?= subnet-0076b41b359f8db7f,subnet-05a3319c45839f74d
SECURITY_GROUP_IDS ?= sg-07e80fdaa50bb92e0

# ALB configuration (optional - leave empty to deploy without ALB)
ALB_ARN          ?= arn:aws:elasticloadbalancing:us-west-2:050752611625:loadbalancer/app/enhanced-kendra-mcp-alb/bb0ed400f5c19d90
ALB_LISTENER_ARN ?= arn:aws:elasticloadbalancing:us-west-2:050752611625:listener/app/enhanced-kendra-mcp-alb/bb0ed400f5c19d90/95ab8651ccd82bb5
PRIORITY_START   ?= 100

# IAM roles (auto-created by make roles)
EXECUTION_ROLE_NAME ?= ecsTaskExecutionRole
TASK_ROLE_NAME       ?= ecsTaskRole
EXECUTION_ROLE_ARN   := $(shell aws iam get-role --role-name $(EXECUTION_ROLE_NAME) --query 'Role.Arn' --output text 2>/dev/null || echo "")
TASK_ROLE_ARN        := $(shell aws iam get-role --role-name $(TASK_ROLE_NAME) --query 'Role.Arn' --output text 2>/dev/null || echo "")

# === PATHS ===
ROOT_DIR := $(shell pwd)
SCRIPTS  := $(ROOT_DIR)/scripts

# === RULES ===

.PHONY: all roles cluster build push deploy deploy-all deploy-with-alb clean help show-albs build-no-cache

all: build deploy-all

help:
	@echo "Available targets:"
	@echo "  make roles          - Create ECS IAM roles"
	@echo "  make cluster        - Create ECS cluster"
	@echo "  make build          - Build & push all Docker images"
	@echo "  make build-no-cache - Build & push all Docker images without cache"
	@echo "  make deploy-all     - Deploy all MCP servers to ECS (without ALB)"
	@echo "  make deploy-with-alb - Deploy all MCP servers with ALB integration"
	@echo "  make show-albs      - List available ALBs and their listeners"
	@echo "  make clean          - Cleanup Docker cache"
	@echo ""
	@echo "ALB Configuration:"
	@echo "  Set ALB_ARN and ALB_LISTENER_ARN to use existing ALB:"
	@echo "  make deploy-with-alb ALB_ARN=arn:aws:elasticloadbalancing:us-west-2:123:loadbalancer/app/my-alb/xyz ALB_LISTENER_ARN=arn:aws:elasticloadbalancing:us-west-2:123:listener/app/my-alb/xyz/abc"

roles:
	@echo "🔧 Creating IAM roles..."
	@$(SCRIPTS)/create_roles.sh

cluster:
	@echo "☁️  Creating ECS cluster..."
	@AWS_REGION=$(AWS_REGION) CLUSTER_NAME=$(CLUSTER_NAME) $(SCRIPTS)/create_cluster.sh

build:
	@echo "🏗️  Building & pushing all images..."
	@AWS_REGION=$(AWS_REGION) PROJECT_NAME=$(PROJECT_NAME) IMAGE_TAG=$(IMAGE_TAG) $(SCRIPTS)/build_push.sh

build-no-cache:
	@echo "🏗️  Building & pushing all images (NO CACHE)..."
	@AWS_REGION=$(AWS_REGION) PROJECT_NAME=$(PROJECT_NAME) IMAGE_TAG=$(IMAGE_TAG) NO_CACHE=1 $(SCRIPTS)/build_push.sh

deploy-all: roles cluster build
	@echo "🚀 Deploying all MCP servers to ECS (without ALB)..."
	@AWS_REGION=$(AWS_REGION) \
		PROJECT_NAME=$(PROJECT_NAME) \
		IMAGE_TAG=$(IMAGE_TAG) \
		CLUSTER_NAME=$(CLUSTER_NAME) \
		SUBNET_IDS=$(SUBNET_IDS) \
		SECURITY_GROUP_IDS=$(SECURITY_GROUP_IDS) \
		EXECUTION_ROLE_ARN=$(EXECUTION_ROLE_ARN) \
		TASK_ROLE_ARN=$(TASK_ROLE_ARN) \
		$(SCRIPTS)/deploy_all.sh

deploy-with-alb: roles cluster build
	@if [ -z "$(ALB_ARN)" ] || [ -z "$(ALB_LISTENER_ARN)" ]; then \
		echo "❌ ERROR: ALB_ARN and ALB_LISTENER_ARN must be set for ALB deployment"; \
		echo "   Use: make show-albs to see available ALBs"; \
		echo "   Then: make deploy-with-alb ALB_ARN=... ALB_LISTENER_ARN=..."; \
		exit 1; \
	fi
	@echo "🚀 Deploying all MCP servers to ECS with ALB integration..."
	@echo "   ALB: $(ALB_ARN)"
	@echo "   Listener: $(ALB_LISTENER_ARN)"
	@AWS_REGION=$(AWS_REGION) \
		PROJECT_NAME=$(PROJECT_NAME) \
		IMAGE_TAG=$(IMAGE_TAG) \
		CLUSTER_NAME=$(CLUSTER_NAME) \
		SUBNET_IDS=$(SUBNET_IDS) \
		SECURITY_GROUP_IDS=$(SECURITY_GROUP_IDS) \
		EXECUTION_ROLE_ARN=$(EXECUTION_ROLE_ARN) \
		TASK_ROLE_ARN=$(TASK_ROLE_ARN) \
		ALB_ARN=$(ALB_ARN) \
		ALB_LISTENER_ARN=$(ALB_LISTENER_ARN) \
		PRIORITY_START=$(PRIORITY_START) \
		$(SCRIPTS)/deploy_all.sh

show-albs:
	@echo "📋 Available Application Load Balancers:"
	@echo ""
	@aws elbv2 describe-load-balancers \
		--region $(AWS_REGION) \
		--query 'LoadBalancers[?Type==`application`].[LoadBalancerName,LoadBalancerArn,DNSName,State.Code]' \
		--output json 2>/dev/null || echo "No ALBs found or AWS CLI error"
	@echo ""
	@echo "To see listeners for a specific ALB, run:"
	@echo "  aws elbv2 describe-listeners --load-balancer-arn ALB_ARN_HERE --region $(AWS_REGION)"

alb-health-check:
	@echo "🔍 Checking ALB health..."
	@aws elbv2 describe-load-balancers \
		--load-balancer-arns $(ALB_ARN) \
		--region $(AWS_REGION) \
		--query 'LoadBalancers[0].{State:State.Code,DNS:DNSName}' \
		--output table
	@echo ""
	@echo "🔍 Checking ALB Listener Rules..."
	@aws elbv2 describe-rules \
		--listener-arn $(ALB_LISTENER_ARN) \
		--region $(AWS_REGION) \
		--query 'Rules[].{Priority:Priority,PathPattern:Conditions[0].Values[0]}' \
		--output table
	@echo ""
	@echo "🎯 Target Groups Health..."
	@for tg in $$(aws elbv2 describe-rules \
		--listener-arn $(ALB_LISTENER_ARN) \
		--region $(AWS_REGION) \
		--query 'Rules[].Actions[0].TargetGroupArn' \
		--output text); do \
		if [ "$$tg" != "None" ] && [ "$$tg" != "null" ]; then \
			echo "Target Group: $$tg"; \
			aws elbv2 describe-target-health \
				--target-group-arn "$$tg" \
				--region $(AWS_REGION) \
				--query 'TargetHealthDescriptions[].{Target:Target.Id,Port:Target.Port,Health:TargetHealth.State}' \
				--output table; \
			echo ""; \
		fi; \
	done


test-endpoints:
	@echo "🧪 Testing endpoints..."
	@ALB_DNS=$$(aws elbv2 describe-load-balancers \
		--load-balancer-arns $(ALB_ARN) \
		--region $(AWS_REGION) \
		--query 'LoadBalancers[0].DNSName' \
		--output text); \
	echo "ALB DNS: $$ALB_DNS"; \
	echo ""; \
	echo "Testing base ALB (should return 404):"; \
	curl -I "http://$$ALB_DNS/" --connect-timeout 10 --max-time 30 || echo "Connection failed"; \
	echo ""; \
	echo "═══════════════════════════════════════════════════════"; \
	echo "📚 KENDRA MCP SERVER"; \
	echo "═══════════════════════════════════════════════════════"; \
	echo "Testing kendra health endpoint:"; \
	curl -I "http://$$ALB_DNS/kendra/health" --connect-timeout 10 --max-time 30 || echo "Health endpoint failed"; \
	echo ""; \
	echo "Testing kendra tools endpoint:"; \
	curl -I "http://$$ALB_DNS/kendra/tools/inspect" --connect-timeout 10 --max-time 30 || echo "Tools endpoint failed"; \
	echo ""; \
	echo "═══════════════════════════════════════════════════════"; \
	echo "🔍 WEBSEARCH MCP SERVER"; \
	echo "═══════════════════════════════════════════════════════"; \
	echo "Testing websearch health endpoint:"; \
	curl -I "http://$$ALB_DNS/websearch/health" --connect-timeout 10 --max-time 30 || echo "Health endpoint failed"; \
	echo ""; \
	echo "Testing websearch tools endpoint:"; \
	curl -I "http://$$ALB_DNS/websearch/tools/inspect" --connect-timeout 10 --max-time 30 || echo "Tools endpoint failed"

tunnel-via-ecs:
	@echo "🔗 Creating tunnel to internal ALB via ECS instance..."
	ALB_DNS=$$(aws elbv2 describe-load-balancers \
		--load-balancer-arns $(ALB_ARN) \
		--region $(AWS_REGION) \
		--query 'LoadBalancers[0].DNSName' \
		--output text); \
	
	echo "Using ECS instance: $(INSTANCE_ID)"; \
	echo "ALB DNS: $(ALB_DNS)"; \
	echo "Starting port forwarding session..."; \
	echo "Internal ALB will be accessible at: http://localhost:8080"; \
	echo "Press Ctrl+C to stop the tunnel"; \
	aws ssm start-session \
		--target $(INSTANCE_ID)\
		--document-name AWS-StartPortForwardingSessionToRemoteHost \
		--parameters "{\"host\":[\"$(ALB_DNS)\"],\"portNumber\":[\"80\"],\"localPortNumber\":[\"8080\"]}" \
		--region $(AWS_REGION); \

clean:
	@echo "🧹 Cleaning Docker build cache..."
	@docker system prune -f

help:
	@echo "Available targets:"
	@echo "  make roles          - Create ECS IAM roles"
	@echo "  make cluster        - Create ECS cluster"
	@echo "  make build          - Build & push all Docker images"
	@echo "  make deploy-all     - Deploy all MCP servers to ECS (without ALB)"
	@echo "  make deploy-with-alb - Deploy all MCP servers with ALB integration"
	@echo "  make update-code    - Rebuild/push images and force ECS service redeploy (no ALB/resource creation)"
	@echo "  make show-albs      - List available ALBs and their listeners"
	@echo "  make clean          - Cleanup Docker cache"


update-code: build
	@echo "♻️  Updating ECS services with new task definitions..."
	@AWS_REGION=$(AWS_REGION) \
		PROJECT_NAME=$(PROJECT_NAME) \
		IMAGE_TAG=$(IMAGE_TAG) \
		CLUSTER_NAME=$(CLUSTER_NAME) \
		$(SCRIPTS)/update_code.sh