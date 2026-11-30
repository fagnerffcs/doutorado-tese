# ==============================================================================
# PANOPTES — GKE External Validity Testbed (Phase 2)
# Terraform & Provider Version Constraints
# ==============================================================================

terraform {
  required_version = ">= 1.6.0"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = ">= 5.30.0, < 7.0.0"
    }
    local = {
      source  = "hashicorp/local"
      version = ">= 2.4.0"
    }
  }

  # Optional: uncomment to store Terraform state remotely in a GCS bucket.
  # Keep local state for isolated single-researcher k=5 teardown campaigns.
  # backend "gcs" {
  #   bucket = "panoptes-tfstate-<project-id>"
  #   prefix = "gke/phase2"
  # }
}
