# ==============================================================================
# PANOPTES — GKE External Validity Testbed (Phase 2)
# Isolated VPC, VPC-Native Secondary Ranges, Cloud NAT & Webhook Firewalls
# ==============================================================================

locals {
  pods_range_name     = "${var.cluster_name}-pods"
  services_range_name = "${var.cluster_name}-services"
  node_network_tag    = "${var.cluster_name}-node"
}

resource "google_compute_network" "panoptes" {
  name                    = "${var.cluster_name}-vpc"
  auto_create_subnetworks = false
  routing_mode            = "REGIONAL"

  depends_on = [google_project_service.required]
}

resource "google_compute_subnetwork" "panoptes" {
  name                     = "${var.cluster_name}-subnet"
  region                   = var.region
  network                  = google_compute_network.panoptes.id
  ip_cidr_range            = var.vpc_cidr
  private_ip_google_access = true

  secondary_ip_range {
    range_name    = local.pods_range_name
    ip_cidr_range = var.pods_cidr
  }

  secondary_ip_range {
    range_name    = local.services_range_name
    ip_cidr_range = var.services_cidr
  }
}

# Cloud Router + Cloud NAT enable private GKE worker nodes to pull Helm charts
# and container images (Docker Hub, GHCR, Quay, Registry K8s) without public IPs.
resource "google_compute_router" "panoptes" {
  count = var.enable_private_nodes ? 1 : 0

  name    = "${var.cluster_name}-router"
  region  = var.region
  network = google_compute_network.panoptes.id
}

resource "google_compute_router_nat" "panoptes" {
  count = var.enable_private_nodes ? 1 : 0

  name                               = "${var.cluster_name}-nat"
  router                             = google_compute_router.panoptes[0].name
  region                             = var.region
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"

  log_config {
    enable = false
    filter = "ERRORS_ONLY"
  }
}

# CRITICAL for private GKE clusters: allow the managed control plane to call
# admission webhooks for cert-manager (10250), OpenTelemetry Operator (9443),
# Chaos Mesh controller-manager (9443), and kube-prometheus-stack (8443/10250).
resource "google_compute_firewall" "allow_master_webhooks" {
  count = var.enable_private_nodes ? 1 : 0

  name        = "${var.cluster_name}-allow-master-webhooks"
  network     = google_compute_network.panoptes.name
  description = "Allow GKE control plane to reach admission webhooks (cert-manager, OTel Operator, Chaos Mesh, Prometheus Operator)."
  direction   = "INGRESS"
  priority    = 1000

  source_ranges = [var.master_ipv4_cidr_block]
  target_tags   = [local.node_network_tag]

  allow {
    protocol = "tcp"
    ports    = ["8443", "9443", "10250", "10255"]
  }
}
