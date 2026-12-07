import { apiClient } from "./client";
import type { HistoryRange, HistoryResource, MetricHistoryResponse } from "../types/api";

export interface GetMachineHistoryParams {
  range?: HistoryRange;
  resource?: HistoryResource;
  limit?: number;
}

export async function getMachineHistory(
  machineId: string,
  params: GetMachineHistoryParams = {},
): Promise<MetricHistoryResponse> {
  const { data } = await apiClient.get<MetricHistoryResponse>(
    `/api/v1/metrics/${machineId}/history`,
    {
      params: {
        range: params.range || "1h",
        resource: params.resource || "all",
        limit: params.limit ?? 500,
      },
    },
  );
  return data;
}
