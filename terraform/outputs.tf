output "neon_project_id" {
  description = "Neon project ID"
  value       = neon_project.cloudpulse.id
}

output "neon_database_host" {
  description = "Neon primary PostgreSQL host"
  value       = neon_project.cloudpulse.database_host
}

output "neon_connection_uri" {
  description = "Neon PostgreSQL connection URI (sensitive)"
  value       = neon_project.cloudpulse.connection_uri
  sensitive   = true
}

output "render_service_id" {
  description = "Render backend web service ID"
  value       = render_web_service.backend.id
}

output "render_service_url" {
  description = "Public HTTPS URL of the CloudPulse FastAPI backend on Render"
  value       = render_web_service.backend.url
}

output "vercel_project_id" {
  description = "Vercel frontend project ID"
  value       = vercel_project.frontend.id
}

output "vercel_expected_url" {
  description = "Expected production URL for the Vercel frontend project"
  value       = "https://${vercel_project.frontend.name}.vercel.app"
}
