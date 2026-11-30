# ==============================================================================
# PANOPTES — GKE External Validity Testbed (Phase 2)
# GKE Standard Cluster & Isolated Node Pools (Workload + Optional Observability)
# ==============================================================================

locals {
  cni_label = var.enable_dataplane_v2 ? "cilium-dpv2" : "vpc-native"
}

resource "google_container_cluster" "panoptes" {
  name                = var.cluster_name
  location            = var.zone
  deletion_protection = var.deletion_protection

  # Standard GKE with separately managed node pools (Autopilot is incompatible
  # with privileged Chaos Mesh tc-netem/stress-ng and Grafana Beyla eBPF probes).
  remove_default_node_pool = true
  initial_node_count       = 1

  network         = google_compute_network.panoptes.id
  subnetwork      = google_compute_subnetwork.panoptes.id
  networking_mode = "VPC_NATIVE"

  # Toggle between standard VPC-native CNI (K3d parity for tc-netem) and
  # GKE Dataplane V2 (Cilium eBPF CNI) for Phase 2 external-validity evaluation.
  datapath_provider = var.enable_dataplane_v2 ? "ADVANCED_DATAPATH" : "LEGACY_DATAPATH"

  ip_allocation_policy {
    cluster_secondary_range_name  = local.pods_range_name
    services_secondary_range_name = local.services_range_name
  }

  release_channel {
    channel = var.release_channel
  }

  min_master_version = var.kubernetes_version

  # Bootstrap node config used only until remove_default_node_pool destroys it.
  node_config {
    service_account = google_service_account.gke_nodes.email
    oauth_scopes    = ["https://www.googleapis.com/auth/cloud-platform"]
    tags            = [local.node_network_tag]
  }

  dynamic "private_cluster_config" {
    for_each = var.enable_private_nodes ? [1] : []
    content {
      enable_private_nodes    = true
      enable_private_endpoint = false
      master_ipv4_cidr_block  = var.master_ipv4_cidr_block
    }
  }

  dynamic "master_authorized_networks_config" {
    for_each = length(var.master_authorized_cidr_blocks) > 0 ? [1] : []
    content {
      dynamic "cidr_blocks" {
        for_each = var.master_authorized_cidr_blocks
        content {
          cidr_block   = cidr_blocks.value.cidr_block
          display_name = cidr_blocks.value.display_name
        }
      }
    }
  }

  workload_identity_config {
    workload_pool = "${var.project_id}.svc.id.goog"
  }

  # Experimental hygiene: disable GCP managed Logging/Monitoring/GMP agents
  # when disable_gcp_managed_observability = true so built-in cloud agents do
  # not distort PANOPTES H1,3 resource-overhead benchmarks.
  logging_config {
    enable_components = var.disable_gcp_managed_observability ? [] : ["SYSTEM_COMPONENTS", "WORKLOADS"]
  }

  monitoring_config {
    enable_components = var.disable_gcp_managed_observability ? [] : ["SYSTEM_COMPONENTS"]

    managed_prometheus {
      enabled = !var.disable_gcp_managed_observability
    }
  }

  addons_config {
    gce_persistent_disk_csi_driver_config {
      enabled = true
    }
    dns_cache_config {
      enabled = true
    }
    horizontal_pod_autoscaling {
      disabled = false
    }
    http_load_balancing {
      disabled = false
    }
  }

  resource_labels = {
    project          = "panoptes"
    environment      = var.environment
    cni              = local.cni_label
    sampling_policy  = var.trace_sampling_policy
    experiment_phase = "phase2-gke"
  }

  depends_on = [
    google_project_service.required,
    google_project_iam_member.gke_node_roles,
    google_compute_subnetwork.panoptes,
  ]
}

# ------------------------------------------------------------------------------
# Workload Node Pool (Target Microservices + Co-Located PANOPTES if dedicated=false)
# ------------------------------------------------------------------------------
resource "google_container_node_pool" "workload" {
  name       = "workload-pool"
  location   = var.zone
  cluster    = google_container_cluster.panoptes.name
  node_count = var.workload_node_count
  version    = var.kubernetes_version

  management {
    auto_repair = true
    # Disabled to prevent mid-campaign Kubernetes version drift (cf. K3s v1.34.5 -> v1.35.5).
    auto_upgrade = false
  }

  node_config {
    machine_type    = var.workload_machine_type
    image_type      = var.node_image_type
    disk_size_gb    = var.workload_disk_size_gb
    disk_type       = var.workload_disk_type
    spot            = var.use_spot_vms
    service_account = google_service_account.gke_nodes.email
    oauth_scopes    = ["https://www.googleapis.com/auth/cloud-platform"]
    tags            = [local.node_network_tag]

    labels = {
      "panoptes.io/role"      = "workload"
      "panoptes.io/substrate" = "gke"
      "panoptes.io/cni"       = local.cni_label
    }

    metadata = {
      disable-legacy-endpoints = "true"
    }

    workload_metadata_config {
      mode = "GKE_METADATA"
    }

    shielded_instance_config {
      enable_secure_boot          = true
      enable_integrity_monitoring = true
    }
  }
}

# ------------------------------------------------------------------------------
# Optional Dedicated Observability Node Pool (Chapter 7/8 Practical Guidance)
# Isolates Prometheus, Loki, Tempo (~2.7-3.2 GiB fixed RAM), Grafana, and OTel
# Collector away from target microservice pods to eliminate resource contention.
# ------------------------------------------------------------------------------
resource "google_container_node_pool" "observability" {
  count = var.enable_dedicated_observability_pool ? 1 : 0

  name       = "observability-pool"
  location   = var.zone
  cluster    = google_container_cluster.panoptes.name
  node_count = var.observability_node_count
  version    = var.kubernetes_version

  management {
    auto_repair  = true
    auto_upgrade = false
  }

  node_config {
    machine_type    = var.observability_machine_type
    image_type      = var.node_image_type
    disk_size_gb    = var.workload_disk_size_gb
    disk_type       = var.workload_disk_type
    spot            = var.use_spot_vms
    service_account = google_service_account.gke_nodes.email
    oauth_scopes    = ["https://www.googleapis.com/auth/cloud-platform"]
    tags            = [local.node_network_tag]

    labels = {
      "panoptes.io/role"      = "observability"
      "panoptes.io/substrate" = "gke"
      "panoptes.io/cni"       = local.cni_label
    }

    dynamic "taint" {
      for_each = var.taint_observability_pool ? [1] : []
      content {
        key    = "panoptes.io/role"
        value  = "observability"
        effect = "NO_SCHEDULE"
      }
    }

    metadata = {
      disable-legacy-endpoints = "true"
    }

    workload_metadata_config {
      mode = "GKE_METADATA"
    }

    shielded_instance_config {
      enable_secure_boot          = true
      enable_integrity_monitoring = true
    }
  }
}
