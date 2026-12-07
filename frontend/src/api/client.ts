import axios, { AxiosError, InternalAxiosRequestConfig } from "axios";

import type { ApiErrorPayload } from "../types/api";

const TOKEN_STORAGE_KEY = "cloudpulse_admin_jwt";

export class ApiClientError extends Error {
  status: number;
  errorCode: string;

  constructor(message: string, status: number, errorCode = "API_ERROR") {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.errorCode = errorCode;
  }
}

export function getApiBaseUrl(): string {
  const raw = import.meta.env.VITE_API_BASE_URL?.trim() ?? "";
  return raw.replace(/\/+$/, "");
}

export function getStoredToken(): string | null {
  try {
    return window.sessionStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setStoredToken(token: string | null): void {
  try {
    if (token) {
      window.sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // Ignore storage errors in restricted environments
  }
}

type UnauthorizedHandler = () => void;
let unauthorizedHandler: UnauthorizedHandler | null = null;

export function registerUnauthorizedHandler(handler: UnauthorizedHandler | null): void {
  unauthorizedHandler = handler;
}

export const apiClient = axios.create({
  timeout: 15_000,
  headers: {
    "Content-Type": "application/json",
  },
});

apiClient.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const baseUrl = getApiBaseUrl();
  if (!baseUrl) {
    return Promise.reject(
      new ApiClientError(
        "VITE_API_BASE_URL is not configured. Set it in frontend/.env.",
        0,
        "MISSING_API_BASE_URL",
      ),
    );
  }
  config.baseURL = baseUrl;

  const token = getStoredToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  (error: unknown) => {
    if (error instanceof ApiClientError) {
      return Promise.reject(error);
    }

    if (axios.isAxiosError(error)) {
      const axiosErr = error as AxiosError<ApiErrorPayload>;
      const status = axiosErr.response?.status ?? 0;
      const requestUrl = axiosErr.config?.url ?? "";
      const payload = axiosErr.response?.data;

      if (status === 401 && !requestUrl.includes("/api/v1/auth/login")) {
        setStoredToken(null);
        unauthorizedHandler?.();
      }

      if (status === 403) {
        return Promise.reject(
          new ApiClientError(
            payload?.detail || "You do not have permission to perform this action.",
            403,
            payload?.error_code || "FORBIDDEN",
          ),
        );
      }

      if (status > 0) {
        const detail =
          typeof payload?.detail === "string"
            ? payload.detail
            : `Request failed with status ${status}.`;
        return Promise.reject(
          new ApiClientError(detail, status, payload?.error_code || "HTTP_ERROR"),
        );
      }

      return Promise.reject(
        new ApiClientError(
          "Unable to reach the CloudPulse backend. Verify it is running and CORS is configured.",
          0,
          "NETWORK_ERROR",
        ),
      );
    }

    return Promise.reject(new ApiClientError("Unexpected request failure.", 0, "UNKNOWN_ERROR"));
  },
);

export function getErrorMessage(error: unknown): string {
  if (error instanceof ApiClientError) {
    return error.message;
  }
  if (error instanceof Error) {
    return error.message;
  }
  return "An unexpected error occurred.";
}
