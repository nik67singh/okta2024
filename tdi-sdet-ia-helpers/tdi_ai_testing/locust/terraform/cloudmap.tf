resource "aws_service_discovery_private_dns_namespace" "locust" {
  name = "locust${local.slug_suffix}.internal"
  vpc  = var.vpc_id

  tags = { Name = "tdi-locust${local.slug_suffix}" }
}

# Workers resolve master at master.locust.internal:5557
resource "aws_service_discovery_service" "master" {
  name = "master"

  dns_config {
    namespace_id = aws_service_discovery_private_dns_namespace.locust.id

    dns_records {
      ttl  = 10
      type = "A"
    }

    routing_policy = "MULTIVALUE"
  }
}