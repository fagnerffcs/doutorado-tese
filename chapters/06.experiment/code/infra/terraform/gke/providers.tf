# ==============================================================================
# PANOPTES — GKE External Validity Testbed (Phase 2)
# Google Cloud Provider Configuration & FinOps Billing Labels
# ==============================================================================

provider "google" {
  project = var.project_id
  region  = var.region
  zone    = var.zone

  default_labels = {
    project          = "panoptes"
    managed_by       = "terraform"
    environment      = var.environment
    experiment_phase = "phase2-gke"
  }
}
