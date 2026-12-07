import { apiClient } from "./client";
import type { AdminLoginRequest, AdminUserResponse, TokenResponse } from "../types/api";

export async function loginAdmin(payload: AdminLoginRequest): Promise<TokenResponse> {
  const { data } = await apiClient.post<TokenResponse>("/api/v1/auth/login", payload);
  return data;
}

export async function getAdminMe(): Promise<AdminUserResponse> {
  const { data } = await apiClient.get<AdminUserResponse>("/api/v1/auth/me");
  return data;
}
