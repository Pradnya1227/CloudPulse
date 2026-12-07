import { apiClient } from "./client";
import type {
  AlertActionRequest,
  AlertListResponse,
  AlertResponse,
  AlertSeverity,
  AlertStatus,
  ResourceType,
  ThresholdListResponse,
  ThresholdResponse,
  ThresholdUpsertRequest,
} from "../types/api";

export interface ListAlertsParams {
  status?: "all" | AlertStatus;
  machine_id?: string;
  resource_type?: ResourceType;
  severity?: AlertSeverity;
  limit?: number;
  offset?: number;
}

export async function listAlerts(params: ListAlertsParams = {}): Promise<AlertListResponse> {
  const { data } = await apiClient.get<AlertListResponse>("/api/v1/alerts", {
    params: {
      status: params.status || "all",
      machine_id: params.machine_id || undefined,
      resource_type: params.resource_type || undefined,
      severity: params.severity || undefined,
      limit: params.limit ?? 50,
      offset: params.offset ?? 0,
    },
  });
  return data;
}

export async function acknowledgeAlert(
  alertId: string,
  payload?: AlertActionRequest,
): Promise<AlertResponse> {
  const { data } = await apiClient.post<AlertResponse>(
    `/api/v1/alerts/${alertId}/acknowledge`,
    payload ?? {},
  );
  return data;
}

export async function resolveAlert(
  alertId: string,
  payload?: AlertActionRequest,
): Promise<AlertResponse> {
  const { data } = await apiClient.post<AlertResponse>(
    `/api/v1/alerts/${alertId}/resolve`,
    payload ?? {},
  );
  return data;
}

export async function listThresholds(machineId?: string): Promise<ThresholdListResponse> {
  const { data } = await apiClient.get<ThresholdListResponse>("/api/v1/thresholds", {
    params: machineId ? { machine_id: machineId } : undefined,
  });
  return data;
}

export async function upsertThreshold(
  payload: ThresholdUpsertRequest,
): Promise<ThresholdResponse> {
  const { data } = await apiClient.put<ThresholdResponse>("/api/v1/thresholds", payload);
  return data;
}
