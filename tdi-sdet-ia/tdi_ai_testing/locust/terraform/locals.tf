locals {
  slug_suffix    = "-${var.agent_slug}"
  locust_ui_host = "${var.agent_slug}.tdi-locust.atko.ai"
}
