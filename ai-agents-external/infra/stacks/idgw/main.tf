# =============================================================================
# IDGW (IDENTITY GATEWAY) STACK
# =============================================================================
# Self-contained stack for the idgw service — an internal-only FastAPI service
# handling OAuth2/OIDC flows (authorize, token exchange, session validation).
#
# Resources managed here:
#   - IAM role + EKS Pod Identity for idgw pods (SSM + Secrets Manager access)
#   - Secrets Manager entries for sensitive credentials (cookie signing key,
#     OAuth client credentials)
#   - SSM Parameter Store entries for non-sensitive service configuration
#
# What this stack does NOT manage (internal-only service):
#   - No CloudFront distribution (no external traffic)
#   - No API Gateway / VPC Link / NLB (no ingress from outside the cluster)
#   - No WAF rules (not internet-facing)
#
# Kubernetes resources (Deployment, ClusterIP Service, NetworkPolicy) are
# managed by litellm-infra-external.  The k8s Service name is ai-agents-idgw
# in the ai-agents namespace, reachable at:
#   http://ai-agents-idgw.ai-agents.svc.cluster.local:8003
#
# =============================================================================
# INTRA-CLUSTER ACCESS CONTROL
# -----------------------------------------------------------------------------
# IDGW is internal-only — all callers reside within the same EKS cluster.
# No external ingress (NLB, API Gateway, etc.) is needed.
#
# To restrict which in-cluster services can reach IDGW, apply a Kubernetes
# NetworkPolicy to the idgw pods.  Example (managed by litellm-infra-external):
#
#   apiVersion: networking.k8s.io/v1
#   kind: NetworkPolicy
#   metadata:
#     name: idgw-allow-only-api
#     namespace: ai-agents
#   spec:
#     podSelector:
#       matchLabels:
#         app: ai-agents-idgw
#     policyTypes:
#       - Ingress
#     ingress:
#       - from:
#           - namespaceSelector:
#               matchLabels:
#                 kubernetes.io/metadata.name: ai-agents
#             podSelector:
#               matchLabels:
#                 app: ai-agents-api
#         ports:
#           - protocol: TCP
#             port: 8003
#
# Prerequisites:
#   - The EKS VPC CNI must have NetworkPolicy support enabled
#     (ENABLE_NETWORK_POLICY=true on the aws-node DaemonSet).
#
# For stronger guarantees (cryptographic pod identity, L7 path/method
# filtering), consider Istio mTLS with an AuthorizationPolicy restricting
# callers to the api service account principal:
#   principal: cluster.local/ns/ai-agents/sa/ai-agents-api-sa
# =============================================================================
