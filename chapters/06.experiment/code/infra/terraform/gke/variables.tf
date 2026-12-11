# ==============================================================================
# PANOPTES — GKE External Validity Testbed (Phase 2)
# Input Variables & Validation Guards
# ==============================================================================

# ------------------------------------------------------------------------------
# GCP Project & Location
# ------------------------------------------------------------------------------
variable "project_id" {
  description = "Google Cloud Project ID where the PANOPTES GKE testbed will be provisioned."
  type        = string

  validation {
    condition     = length(trimspace(var.project_id)) > 0
    error_message = "project_id must be a non-empty GCP project ID."
  }
}

variable "region" {
  description = "GCP region for VPC, Subnet, Cloud Router, and Cloud NAT (e.g., us-central1 or southamerica-east1)."
  type        = string
  default     = "us-central1"
}

variable "zone" {
  description = "Single GCP zone for the zonal GKE cluster (avoids 3x multi-zone node replication cost and inter-zone latency noise)."
  type        = string
  default     = "us-central1-a"
}

variable "cluster_name" {
  description = "Name of the GKE cluster (override per replication if running concurrent clusters)."
  type        = string
  default     = "panoptes-gke-cluster"
}

variable "environment" {
  description = "Environment label for FinOps cost tracking (e.g., experiment, replication-1, dev)."
  type        = string
  default     = "experiment"
}

# ------------------------------------------------------------------------------
# Kubernetes Version & Release Control (ADR-0006 / Anti-Drift)
# ------------------------------------------------------------------------------
variable "release_channel" {
  description = "GKE release channel (UNSPECIFIED allows pinning kubernetes_version across k=5 replications; otherwise REGULAR or STABLE)."
  type        = string
  default     = "REGULAR"

  validation {
    condition     = contains(["UNSPECIFIED", "RAPID", "REGULAR", "STABLE"], var.release_channel)
    error_message = "release_channel must be one of: UNSPECIFIED, RAPID, REGULAR, STABLE."
  }
}

variable "kubernetes_version" {
  description = "Optional explicit Kubernetes version prefix (e.g., '1.32') to keep control-plane and nodes aligned across replications. Null uses channel default."
  type        = string
  default     = null
}

# ------------------------------------------------------------------------------
# Networking, Private Nodes & Cloud CNI (Dataplane V2 / Cilium eBPF)
# ------------------------------------------------------------------------------
variable "vpc_cidr" {
  description = "Primary CIDR block for the GKE worker node subnet."
  type        = string
  default     = "10.20.0.0/20"
}

variable "pods_cidr" {
  description = "Secondary CIDR block for VPC-native pod IPs."
  type        = string
  default     = "10.24.0.0/16"
}

variable "services_cidr" {
  description = "Secondary CIDR block for Kubernetes Service ClusterIPs."
  type        = string
  default     = "10.28.0.0/20"
}

variable "master_ipv4_cidr_block" {
  description = "Private /28 CIDR block reserved for the managed GKE control plane."
  type        = string
  default     = "172.16.0.0/28"
}

variable "enable_private_nodes" {
  description = "Provision worker nodes without public IPs (outbound internet via Cloud NAT; control plane reachable via Authorized Networks)."
  type        = bool
  default     = true
}

variable "master_authorized_cidr_blocks" {
  description = "List of CIDR blocks permitted to reach the GKE Kubernetes API server (restrict to researcher workstation /32 IP)."
  type = list(object({
    cidr_block   = string
    display_name = string
  }))
  default = []
}

variable "enable_dataplane_v2" {
  description = "Enable GKE Dataplane V2 (Cilium eBPF CNI). Set false for standard VPC-native baseline parity with K3d tc-netem; set true for Phase 2 eBPF/Cilium CNI evaluation."
  type        = bool
  default     = false
}

# ------------------------------------------------------------------------------
# Experimental Internal Validity — GCP Managed Observability Hygiene
# ------------------------------------------------------------------------------
variable "disable_gcp_managed_observability" {
  description = "Disable GKE built-in Cloud Logging, Cloud Monitoring, and Managed Prometheus agents so GCP telemetry overhead does not contaminate PANOPTES H1,3 measurements."
  type        = bool
  default     = true
}

# ------------------------------------------------------------------------------
# Node Pools — Workload & Optional Dedicated Observability Pool
# ------------------------------------------------------------------------------
variable "node_image_type" {
  description = "GKE node OS image. UBUNTU_CONTAINERD is strongly recommended for Chaos Mesh (tc-netem/stress-ng) and Grafana Beyla eBPF probes."
  type        = string
  default     = "UBUNTU_CONTAINERD"

  validation {
    condition     = contains(["UBUNTU_CONTAINERD", "COS_CONTAINERD"], var.node_image_type)
    error_message = "node_image_type must be UBUNTU_CONTAINERD or COS_CONTAINERD."
  }
}

variable "workload_node_count" {
  description = "Number of nodes in the workload pool (default 2 matches K3d's 2-worker Data Plane)."
  type        = number
  default     = 2

  validation {
    condition     = var.workload_node_count >= 1 && var.workload_node_count <= 10
    error_message = "workload_node_count must be between 1 and 10."
  }
}

variable "workload_machine_type" {
  description = "GCE machine type for workload nodes. e2-standard-2 (2 vCPU, 8 GiB) fits unpruned Astronomy Shop; e2-standard-4 (4 vCPU, 16 GiB) fits co-located full stack without ADR-0005 pruning."
  type        = string
  default     = "e2-standard-2"
}

variable "workload_disk_size_gb" {
  description = "Boot disk size (GB) per workload node."
  type        = number
  default     = 50
}

variable "workload_disk_type" {
  description = "Boot disk type for worker nodes (pd-standard minimizes cost; pd-balanced reduces I/O jitter)."
  type        = string
  default     = "pd-balanced"

  validation {
    condition     = contains(["pd-standard", "pd-balanced", "pd-ssd"], var.workload_disk_type)
    error_message = "workload_disk_type must be pd-standard, pd-balanced, or pd-ssd."
  }
}

variable "enable_dedicated_observability_pool" {
  description = "Provision a separate node pool labeled panoptes.io/role=observability to isolate Prometheus, Loki, Tempo, and OTel Collector from application workloads (Chapter 7/8 recommendation)."
  type        = bool
  default     = false
}

variable "observability_node_count" {
  description = "Number of nodes in the dedicated observability pool (used when enable_dedicated_observability_pool = true)."
  type        = number
  default     = 1
}

variable "observability_machine_type" {
  description = "GCE machine type for the dedicated observability pool (e2-standard-2 provides 2 vCPU / 8 GiB RAM, comfortably covering the ~3 GiB PANOPTES working set)."
  type        = string
  default     = "e2-standard-2"
}

variable "taint_observability_pool" {
  description = "Apply a NoSchedule taint (panoptes.io/role=observability:NoSchedule) on the dedicated observability pool so application pods stay strictly on the workload pool."
  type        = bool
  default     = true
}

variable "use_spot_vms" {
  description = "Use GCP Spot VMs for cheaper dry-runs. MUST be false during controlled benchmark/chaos trials to avoid preemption noise."
  type        = bool
  default     = false
}

variable "deletion_protection" {
  description = "Keep false for experimental testbeds so 'terraform destroy' cleanly tears down clusters between k=5 independent deployments (ADR-0003)."
  type        = bool
  default     = false
}

# ------------------------------------------------------------------------------
# Phase 2 Experiment Metadata (Exported to Ansible Extra-Vars)
# ------------------------------------------------------------------------------
variable "trace_sampling_policy" {
  description = "Phase 2 trace-sampling policy exported to Ansible overrides (none = 100% baseline; head_10pct = 10% SDK-level parentbased_traceidratio cutting in-band OTLP CPU; tail_latency_error = 100% SDK export + Collector error/latency tail-sampling)."
  type        = string
  default     = "none"

  validation {
    condition     = contains(["none", "head_10pct", "tail_latency_error"], var.trace_sampling_policy)
    error_message = "trace_sampling_policy must be one of: none, head_10pct, tail_latency_error."
  }
}
