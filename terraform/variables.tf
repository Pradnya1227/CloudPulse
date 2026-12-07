variable "render_owner_id" {
  description = "Render workspace/owner ID (set via TF_VAR_render_owner_id)"
  type        = string
  sensitive   = true
}

variable "vercel_team_id" {
  description = "Optional Vercel team ID (null for personal Hobby accounts)"
  type        = string
  default     = null
}

variable "project_name" {
  description = "Base project name used to name cloud resources"
  type        = string
  default     = "cloudpulse"
}

variable "environment" {
  description = "Backend runtime environment (production or staging)"
  type        = string
  default     = "production"

  validation {
    condition     = contains(["staging", "production"], var.environment)
    error_message = "environment must be either 'staging' or 'production'."
  }
}

variable "github_repo_url" {
  description = "HTTPS URL of the GitHub repository (used by Render Docker builds)"
  type        = string
}

variable "github_repo_slug" {
  description = "GitHub repository slug in owner/repo format (used by Vercel Git integration)"
  type        = string
}

variable "git_branch" {
  description = "Git branch tracked for production deployments"
  type        = string
  default     = "main"
}

variable "neon_region_id" {
  description = "Neon cloud region identifier"
  type        = string
  default     = "aws-us-east-1"
}

variable "neon_pg_version" {
  description = "PostgreSQL major version for Neon"
  type        = number
  default     = 16
}

variable "render_region" {
  description = "Render region for the FastAPI web service"
  type        = string
  default     = "oregon"
}

variable "render_plan" {
  description = "Render instance plan ('free' by default to avoid paid infrastructure)"
  type        = string
  default     = "free"
}

variable "admin_username" {
  description = "Single-admin username configured on the backend"
  type        = string
  default     = "admin"
}

variable "admin_password_hash" {
  description = "Bcrypt password hash for the admin account (set via TF_VAR_admin_password_hash)"
  type        = string
  sensitive   = true
}

variable "jwt_secret_key" {
  description = "JWT signing secret key, min 32 chars (set via TF_VAR_jwt_secret_key)"
  type        = string
  sensitive   = true
}

variable "public_read_only_dashboard" {
  description = "Whether unauthenticated dashboard reads are enabled"
  type        = bool
  default     = false
}

variable "default_heartbeat_timeout_seconds" {
  description = "Default machine heartbeat timeout before marking offline"
  type        = number
  default     = 45
}

variable "metrics_retention_days" {
  description = "Raw telemetry retention window in days"
  type        = number
  default     = 30
}

variable "metrics_auth_token" {
  description = "Optional bearer token guarding GET /metrics (set via TF_VAR_metrics_auth_token)"
  type        = string
  default     = ""
  sensitive   = true
}

variable "cors_origins" {
  description = "Allowed frontend CORS origins; defaults to the provisioned Vercel domain if empty"
  type        = list(string)
  default     = []
}
