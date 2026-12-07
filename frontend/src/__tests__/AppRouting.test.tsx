import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "../App";
import * as alertsApi from "../api/alerts";
import * as authApi from "../api/auth";
import * as machinesApi from "../api/machines";
import * as metricsApi from "../api/metrics";
import { AuthProvider } from "../context/AuthContext";

describe("App routing and protection", () => {
  beforeEach(() => {
    window.sessionStorage.clear();
    vi.restoreAllMocks();
  });

  it("redirects unauthenticated users to /login", async () => {
    render(
      <MemoryRouter initialEntries={["/machines"]}>
        <AuthProvider>
          <App />
        </AuthProvider>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText(/administrator sign in/i)).toBeInTheDocument();
    });
  });

  it("renders Fleet Overview for authenticated admin with API data", async () => {
    window.sessionStorage.setItem("cloudpulse_admin_jwt", "valid-jwt");
    vi.spyOn(authApi, "getAdminMe").mockResolvedValue({ username: "admin", role: "admin" });
    vi.spyOn(machinesApi, "listMachines").mockResolvedValue({
      items: [
        {
          id: "11111111-1111-1111-1111-111111111111",
          machine_identifier: "win-guid-01",
          hostname: "PRADNYA-LAPTOP",
          display_name: "Pradnya Windows Laptop",
          description: "Primary workstation",
          os_name: "Windows",
          os_version: "11",
          architecture: "AMD64",
          status: "online",
          agent_token_prefix: "cp_agt_1234",
          heartbeat_timeout_seconds: 45,
          is_active: true,
          registered_at: "2026-12-07T07:00:00Z",
          last_seen_at: "2026-12-07T09:00:00Z",
          active_alert_count: 0,
          latest_metrics: null,
        },
      ],
      total: 1,
    });
    vi.spyOn(alertsApi, "listAlerts").mockResolvedValue({ items: [], total: 0 });
    vi.spyOn(metricsApi, "getMachineHistory").mockResolvedValue({
      machine_id: "11111111-1111-1111-1111-111111111111",
      range: "1h",
      resource: "all",
      aggregation: "raw",
      aggregation_interval_seconds: null,
      window_start: "2026-12-07T08:00:00Z",
      window_end: "2026-12-07T09:00:00Z",
      limit: 1,
      truncated: false,
      summary: {
        sample_count: 1,
        avg_cpu_percent: 25.0,
        avg_ram_percent: 60.0,
        avg_disk_percent: 45.0,
        max_cpu_percent: 25.0,
        max_ram_percent: 60.0,
        max_disk_percent: 45.0,
      },
      points: [
        {
          timestamp: "2026-12-07T09:00:00Z",
          cpu_percent: 25.0,
          ram_percent: 60.0,
          disk_percent: 45.0,
          network_bytes_sent: 1024,
          network_bytes_recv: 2048,
          sample_count: 1,
        },
      ],
    });

    render(
      <MemoryRouter initialEntries={["/"]}>
        <AuthProvider>
          <App />
        </AuthProvider>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText("Fleet Overview")).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText("Pradnya Windows Laptop")).toBeInTheDocument();
    });
    expect(screen.getAllByText("25.0%").length).toBeGreaterThanOrEqual(2);
  });
});
