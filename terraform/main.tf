locals {
  frontend_default_origin = "https://${var.project_name}-frontend.vercel.app"
  effective_cors_origins  = length(var.cors_origins) > 0 ? var.cors_origins : [local.frontend_default_origin]
  sqlalchemy_database_url = replace(
    neon_project.cloudpulse.connection_uri,
    "/^postgres(ql)?:\\/\\//",
    "postgresql+psycopg://",
  )
}

resource "neon_project" "cloudpulse" {
  name                      = var.project_name
  region_id                 = var.neon_region_id
  pg_version                = var.neon_pg_version
  store_password            = "yes"
  history_retention_seconds = 21600

  branch {
    name          = "main"
    database_name = "cloudpulse"
    role_name     = "cloudpulse"
  }

  primary_compute {
    autoscaling_limit_min_cu = 0.25
    autoscaling_limit_max_cu = 0.5
    suspend_timeout_seconds  = 300
  }
}

resource "render_web_service" "backend" {
  name              = "${var.project_name}-backend"
  plan              = var.render_plan
  region            = var.render_region
  health_check_path = "/health/ready"

  runtime_source = {
    docker = {
      repo_url        = var.github_repo_url
      branch          = var.git_branch
      context         = "./backend"
      dockerfile_path = "./backend/Dockerfile"
      auto_deploy     = true
    }
  }

  env_vars = {
    PORT = {
      value = "10000"
    }
    ENVIRONMENT = {
      value = var.environment
    }
    DATABASE_URL = {
      value = local.sqlalchemy_database_url
    }
    SECRET_KEY = {
      value = var.jwt_secret_key
    }
    JWT_ALGORITHM = {
      value = "HS256"
    }
    ACCESS_TOKEN_EXPIRE_MINUTES = {
      value = "60"
    }
    ADMIN_USERNAME = {
      value = var.admin_username
    }
    ADMIN_PASSWORD_HASH = {
      value = var.admin_password_hash
    }
    PUBLIC_READ_ONLY_DASHBOARD = {
      value = tostring(var.public_read_only_dashboard)
    }
    DEFAULT_HEARTBEAT_TIMEOUT_SECONDS = {
      value = tostring(var.default_heartbeat_timeout_seconds)
    }
    CORS_ORIGINS = {
      value = jsonencode(local.effective_cors_origins)
    }
    METRICS_RETENTION_DAYS = {
      value = tostring(var.metrics_retention_days)
    }
    METRICS_AUTH_TOKEN = {
      value = var.metrics_auth_token
    }
  }
}

resource "vercel_project" "frontend" {
  name             = "${var.project_name}-frontend"
  framework        = "vite"
  root_directory   = "frontend"
  install_command  = "npm ci"
  build_command    = "npm run build"
  output_directory = "dist"
  node_version     = "22.x"

  git_repository = {
    type              = "github"
    repo              = var.github_repo_slug
    production_branch = var.git_branch
  }
}

resource "vercel_project_environment_variable" "api_base_url" {
  project_id = vercel_project.frontend.id
  key        = "VITE_API_BASE_URL"
  value      = render_web_service.backend.url
  target     = ["production", "preview"]
  sensitive  = false
}
