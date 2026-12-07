import { apiClient } from "./client";
import type {
  MachineListItem,
  MachineListResponse,
  MachineRegisterRequest,
  MachineRegisterResponse,
  MachineResponse,
  MachineStatus,
  MachineUpdateRequest,
  RotateTokenResponse,
} from "../types/api";

export interface ListMachinesParams {
  status?: "all" | MachineStatus;
  search?: string;
}

export async function listMachines(params: ListMachinesParams = {}): Promise<MachineListResponse> {
  const { data } = await apiClient.get<MachineListResponse>("/api/v1/machines", {
    params: {
      status: params.status || "all",
      search: params.search?.trim() || undefined,
    },
  });
  return data;
}

export async function getMachine(machineId: string): Promise<MachineListItem> {
  const { data } = await apiClient.get<MachineListItem>(`/api/v1/machines/${machineId}`);
  return data;
}

export async function registerMachine(
  payload: MachineRegisterRequest,
): Promise<MachineRegisterResponse> {
  const { data } = await apiClient.post<MachineRegisterResponse>(
    "/api/v1/machines/register",
    payload,
  );
  return data;
}

export async function updateMachine(
  machineId: string,
  payload: MachineUpdateRequest,
): Promise<MachineResponse> {
  const { data } = await apiClient.patch<MachineResponse>(
    `/api/v1/machines/${machineId}`,
    payload,
  );
  return data;
}

export async function rotateMachineToken(machineId: string): Promise<RotateTokenResponse> {
  const { data } = await apiClient.post<RotateTokenResponse>(
    `/api/v1/machines/${machineId}/rotate-token`,
  );
  return data;
}

export async function deleteMachine(machineId: string): Promise<void> {
  await apiClient.delete(`/api/v1/machines/${machineId}`);
}
