# ==============================================================================
# PANOPTES — GKE External Validity Testbed (Phase 2)
# Least-Privilege IAM Service Account for GKE Worker Nodes
# ==============================================================================

locals {
  node_sa_id = trim(
    substr(replace(lower("${var.cluster_name}-sa"), "/[^a-z0-9-]/", "-"), 0, 28),
    "-"
  )

  # Base roles needed for pulling images and reading GCS/Artifact Registry.
  # Cloud Logging/Monitoring writer roles are bound only if GCP managed telemetry is enabled.
  node_sa_base_roles = [
    "roles/artifactregistry.reader",
    "roles/storage.objectViewer",
    "roles/container.defaultNodeServiceAccount",
  ]

  node_sa_gcp_obs_roles = [
    "roles/logging.logWriter",
    "roles/monitoring.metricWriter",
    "roles/monitoring.viewer",
  ]

  node_sa_roles = toset(
    var.disable_gcp_managed_observability
    ? local.node_sa_base_roles
    : concat(local.node_sa_base_roles, local.node_sa_gcp_obs_roles)
  )
}

resource "google_service_account" "gke_nodes" {
  account_id   = local.node_sa_id
  display_name = "PANOPTES GKE Node SA (${var.cluster_name})"
  description  = "Least-privilege service account for PANOPTES GKE experiment worker nodes."

  depends_on = [google_project_service.required]
}

resource "google_project_iam_member" "gke_node_roles" {
  for_each = local.node_sa_roles

  project = var.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.gke_nodes.email}"
}
