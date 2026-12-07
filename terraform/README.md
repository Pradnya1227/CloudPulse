# CloudPulse Terraform Infrastructure as Code

This directory defines declarative infrastructure for the CloudPulse managed cloud deployment stack:
- **Database:** Neon Serverless PostgreSQL (`kislerdm/neon`)
- **Backend:** Render Docker Web Service (`render-oss/render`)
- **Frontend:** Vercel Vite/React Project (`vercel/vercel`)

> **Important:** All resources target free-tier configurations by default (`render_plan = "free"`, `primary_compute` `0.25–0.5 CU` with 5-minute auto-suspend, Vercel Hobby project). Never commit `terraform.tfvars` or `*.tfstate*` files.

---

## 1. Providers & Credentials

Set provider credentials and sensitive variables via environment variables—never hardcode them in `.tf` files:

| Environment Variable | Purpose |
|---|---|
| `NEON_API_KEY` | Neon API authentication |
| `RENDER_API_KEY` | Render API authentication |
| `VERCEL_API_TOKEN` | Vercel API authentication |
| `TF_VAR_render_owner_id` | Render user/team owner ID (`usr-...` / `tea-...`) |
| `TF_VAR_jwt_secret_key` | 32+ character JWT signing secret |
| `TF_VAR_admin_password_hash` | Bcrypt hash for single-admin login |
| `TF_VAR_metrics_auth_token` | Optional bearer token protecting `GET /metrics` |

---

## 2. Known Provider Capabilities & Limitations

1. **Neon Connection URI in State (`kislerdm/neon`):**
   - `store_password = "yes"` exposes `connection_uri` so Terraform can wire `DATABASE_URL` directly into `render_web_service`, meaning the Terraform state file contains the database credential. Always use an encrypted remote state backend or strictly local encrypted storage if applying.
   - Neon Free Tier limits branch history retention to `24h` (`history_retention_seconds = 21600` = 6 hours fits comfortably).
2. **Render GitHub Integration & Cold Starts (`render-oss/render`):**
   - `render_web_service` expects the GitHub repository to be connected/authorized in your Render account beforehand (for private repos or Render GitHub App permissions).
   - `plan = "free"` spins down after 15 minutes of inactivity (~30–50s cold start on wake).
3. **Vercel Git Integration & Domain Output (`vercel/vercel`):**
   - `vercel_project` requires the Vercel GitHub App to be installed on `github_repo_slug` before `apply`.
   - `vercel_project` does not expose a dynamic `.url` attribute at plan/create time for auto-generated `.vercel.app` aliases; `vercel_expected_url` and default `cors_origins` assume `https://<project_name>-frontend.vercel.app` (customize `cors_origins` if Vercel assigns a suffix or custom domain).
4. **Prometheus & Grafana:**
   - Not provisioned in cloud free-tier Terraform; local Docker Compose runs Prometheus and Grafana for backend observability.

---

## 3. Safe Usage (Format, Init, Validate, Plan)

```powershell
cd terraform
Copy-Item terraform.tfvars.example terraform.tfvars
# Edit non-secret values in terraform.tfvars; export secret env vars

terraform fmt -check -recursive
terraform init -backend=false
terraform validate

# Only after setting API keys + TF_VAR_* secrets:
terraform init
terraform plan
```

Do **not** run `terraform apply` without reviewing the plan and confirming all free-tier settings.
