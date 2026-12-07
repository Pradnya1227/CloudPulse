export type MachineStatus = "online" | "offline" | "never_reported";
export type ResourceType = "cpu" | "ram" | "disk";
export type AlertSeverity = "warning" | "critical";
export type AlertStatus = "active" | "acknowledged" | "resolved";
export type HistoryRange = "15m" | "1h" | "24h" | "7d";
export type HistoryResource = "all" | "cpu" | "ram" | "disk" | "network";

export interface ApiErrorPayload {
  detail: string;
  error_code?: string;
  timestamp?: string;
}

export interface AdminLoginRequest {
  username: string;
  password: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
}

export interface AdminUserResponse {
  username: string;
  role: "admin";
}

export interface MachineResponse {
  id: string;
  machine_identifier: string | null;
  hostname: string;
  display_name: string | null;
  description: string | null;
  os_name: string | null;
  os_version: string | null;
  architecture: string | null;
  status: MachineStatus;
  agent_token_prefix: string;
  heartbeat_timeout_seconds: number | null;
  is_active: boolean;
  registered_at: string;
  last_seen_at: string | null;
}

export interface LatestMetricsSnapshot {
  recorded_at?: string;
  cpu_percent?: number | null;
  ram_percent?: number | null;
  disk_percent?: number | null;
  network_bytes_sent?: number | null;
  network_bytes_recv?: number | null;
}

export interface MachineListItem extends MachineResponse {
  active_alert_count: number;
  latest_metrics: LatestMetricsSnapshot | null;
}

export interface MachineListResponse {
  items: MachineListItem[];
  total: number;
}

export interface MachineRegisterRequest {
  hostname: string;
  display_name?: string;
  os_name?: string;
  os_version?: string;
  architecture?: string;
  description?: string;
  machine_identifier?: string;
  heartbeat_timeout_seconds?: number;
}

export interface MachineRegisterResponse {
  machine: MachineResponse;
  agent_token: string;
  warning: string;
}

export interface MachineUpdateRequest {
  display_name?: string | null;
  description?: string | null;
  heartbeat_timeout_seconds?: number | null;
  is_active?: boolean;
}

export interface RotateTokenResponse {
  machine_id: string;
  agent_token_prefix: string;
  agent_token: string;
  warning: string;
}

export interface MetricHistorySummary {
  sample_count: number;
  avg_cpu_percent: number | null;
  avg_ram_percent: number | null;
  avg_disk_percent: number | null;
  max_cpu_percent: number | null;
  max_ram_percent: number | null;
  max_disk_percent: number | null;
}

export interface MetricHistoryPoint {
  timestamp: string;
  cpu_percent: number | null;
  ram_percent: number | null;
  disk_percent: number | null;
  network_bytes_sent: number | null;
  network_bytes_recv: number | null;
  sample_count: number;
}

export interface MetricHistoryResponse {
  machine_id: string;
  range: HistoryRange;
  resource: HistoryResource;
  aggregation: "raw" | "bucket_5m" | "bucket_1h";
  aggregation_interval_seconds: number | null;
  window_start: string;
  window_end: string;
  limit: number;
  truncated: boolean;
  summary: MetricHistorySummary;
  points: MetricHistoryPoint[];
}

export interface AlertResponse {
  id: string;
  machine_id: string;
  machine_hostname: string;
  machine_display_name: string | null;
  resource_type: ResourceType;
  severity: AlertSeverity;
  status: AlertStatus;
  observed_value: number;
  threshold_value: number;
  triggered_at: string;
  acknowledged_at: string | null;
  resolved_at: string | null;
  resolved_by: "system_recovery" | "user" | null;
  resolution_note: string | null;
}

export interface AlertListResponse {
  items: AlertResponse[];
  total: number;
}

export interface AlertActionRequest {
  note?: string;
}

export interface ThresholdUpsertRequest {
  machine_id: string | null;
  resource_type: ResourceType;
  warning_threshold: number | null;
  critical_threshold: number;
  enabled: boolean;
}

export interface ThresholdResponse {
  id: string;
  machine_id: string | null;
  resource_type: ResourceType;
  warning_threshold: number | null;
  critical_threshold: number;
  enabled: boolean;
  created_at: string;
  updated_at: string;
}

export interface ThresholdListResponse {
  items: ThresholdResponse[];
  total: number;
}
