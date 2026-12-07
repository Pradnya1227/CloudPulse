# Provider credentials are read strictly from environment variables:
# - NEON_API_KEY
# - RENDER_API_KEY (and RENDER_OWNER_ID / var.render_owner_id)
# - VERCEL_API_TOKEN

provider "neon" {}

provider "render" {
  owner_id = var.render_owner_id
}

provider "vercel" {
  team = var.vercel_team_id
}
