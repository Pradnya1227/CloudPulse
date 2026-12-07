import { Check, CheckCheck } from "lucide-react";
import { useCallback, useState } from "react";
import { Link } from "react-router-dom";

import { acknowledgeAlert, listAlerts, resolveAlert } from "../api/alerts";
import { getErrorMessage } from "../api/client";
import { listMachines } from "../api/machines";
import { EmptyState, ErrorBanner, LoadingState } from "../components/StateViews";
import { AlertStatusBadge, SeverityBadge } from "../components/StatusBadge";
import { usePolling } from "../hooks/usePolling";
import type {
  AlertListResponse,
  AlertSeverity,
  AlertStatus,
  MachineListItem,
  ResourceType,
} from "../types/api";
import { formatTimestamp } from "../utils/format";

interface AlertsBundle {
  alerts: AlertListResponse;
  machines: MachineListItem[];
}

export function AlertsPage() {
  const [statusFilter, setStatusFilter] = useState<"all" | AlertStatus>("all");
  const [machineId, setMachineId] = useState<string>("");
  const [resourceType, setResourceType] = useState<"" | ResourceType>("");
  const [severity, setSeverity] = useState<"" | AlertSeverity>("");
  const [actionError, setActionError] = useState<string | null>(null);
  const [busyAlertId, setBusyAlertId] = useState<string | null>(null);

  const fetcher = useCallback(async (): Promise<AlertsBundle> => {
    const [alerts, machinesRes] = await Promise.all([
      listAlerts({
        status: statusFilter,
        machine_id: machineId || undefined,
        resource_type: resourceType || undefined,
        severity: severity || undefined,
        limit: 100,
      }),
      listMachines(),
    ]);
    return { alerts, machines: machinesRes.items };
  }, [statusFilter, machineId, resourceType, severity]);

  const { data, error, isLoading, refresh } = usePolling(fetcher, [
    statusFilter,
    machineId,
    resourceType,
    severity,
  ]);

  const handleAcknowledge = async (alertId: string) => {
    setActionError(null);
    setBusyAlertId(alertId);
    try {
      await acknowledgeAlert(alertId);
      await refresh();
    } catch (err) {
      setActionError(getErrorMessage(err));
    } finally {
      setBusyAlertId(null);
    }
  };

  const handleResolve = async (alertId: string) => {
    setActionError(null);
    setBusyAlertId(alertId);
    try {
      await resolveAlert(alertId);
      await refresh();
    } catch (err) {
      setActionError(getErrorMessage(err));
    } finally {
      setBusyAlertId(null);
    }
  };

  const machines = data?.machines ?? [];
  const alerts = data?.alerts.items ?? [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-100">Alerts</h1>
        <p className="text-xs text-slate-400">
          Threshold violations across CPU, RAM, and disk utilization with lifecycle tracking
        </p>
      </div>

      {/* Filters */}
      <div className="grid grid-cols-1 gap-3 rounded-xl border border-slate-800 bg-surface p-4 sm:grid-cols-2 lg:grid-cols-4">
        <div>
          <label className="block text-[11px] font-medium uppercase tracking-wider text-slate-400">
            Status
          </label>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as "all" | AlertStatus)}
            className="mt-1.5 w-full rounded-lg border border-slate-700 bg-canvas px-3 py-2 text-xs text-slate-100 focus:border-indigo-500 focus:outline-none"
          >
            <option value="all">All Statuses</option>
            <option value="active">Active</option>
            <option value="acknowledged">Acknowledged</option>
            <option value="resolved">Resolved</option>
          </select>
        </div>

        <div>
          <label className="block text-[11px] font-medium uppercase tracking-wider text-slate-400">
            Machine
          </label>
          <select
            value={machineId}
            onChange={(e) => setMachineId(e.target.value)}
            className="mt-1.5 w-full rounded-lg border border-slate-700 bg-canvas px-3 py-2 text-xs text-slate-100 focus:border-indigo-500 focus:outline-none"
          >
            <option value="">All Machines</option>
            {machines.map((m) => (
              <option key={m.id} value={m.id}>
                {m.display_name || m.hostname}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="block text-[11px] font-medium uppercase tracking-wider text-slate-400">
            Resource
          </label>
          <select
            value={resourceType}
            onChange={(e) => setResourceType(e.target.value as "" | ResourceType)}
            className="mt-1.5 w-full rounded-lg border border-slate-700 bg-canvas px-3 py-2 text-xs text-slate-100 focus:border-indigo-500 focus:outline-none"
          >
            <option value="">All Resources</option>
            <option value="cpu">CPU</option>
            <option value="ram">RAM</option>
            <option value="disk">Disk</option>
          </select>
        </div>

        <div>
          <label className="block text-[11px] font-medium uppercase tracking-wider text-slate-400">
            Severity
          </label>
          <select
            value={severity}
            onChange={(e) => setSeverity(e.target.value as "" | AlertSeverity)}
            className="mt-1.5 w-full rounded-lg border border-slate-700 bg-canvas px-3 py-2 text-xs text-slate-100 focus:border-indigo-500 focus:outline-none"
          >
            <option value="">All Severities</option>
            <option value="warning">Warning</option>
            <option value="critical">Critical</option>
          </select>
        </div>
      </div>

      {error ? <ErrorBanner message={error} onRetry={() => void refresh()} /> : null}
      {actionError ? <ErrorBanner message={actionError} /> : null}

      {isLoading && !data ? (
        <LoadingState message="Loading alerts..." />
      ) : alerts.length === 0 ? (
        <EmptyState
          title="No alerts match the selected filters"
          description="Alerts are generated automatically when incoming telemetry exceeds configured thresholds."
        />
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-800 bg-surface">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 bg-panel/70 text-xs uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-4 py-3.5 font-medium">Severity</th>
                  <th className="px-4 py-3.5 font-medium">Status</th>
                  <th className="px-4 py-3.5 font-medium">Machine</th>
                  <th className="px-4 py-3.5 font-medium">Resource</th>
                  <th className="px-4 py-3.5 font-medium">Observed / Threshold</th>
                  <th className="px-4 py-3.5 font-medium">Triggered</th>
                  <th className="px-4 py-3.5 font-medium text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80 text-xs">
                {alerts.map((alert) => {
                  const isBusy = busyAlertId === alert.id;
                  return (
                    <tr key={alert.id} className="hover:bg-panel/40">
                      <td className="px-4 py-3.5">
                        <SeverityBadge severity={alert.severity} />
                      </td>
                      <td className="px-4 py-3.5">
                        <AlertStatusBadge status={alert.status} />
                      </td>
                      <td className="px-4 py-3.5">
                        <Link
                          to={`/machines/${alert.machine_id}`}
                          className="font-medium text-slate-100 hover:text-indigo-300"
                        >
                          {alert.machine_display_name || alert.machine_hostname}
                        </Link>
                      </td>
                      <td className="px-4 py-3.5 font-semibold uppercase text-slate-300">
                        {alert.resource_type}
                      </td>
                      <td className="px-4 py-3.5 tabular-nums text-slate-200">
                        <span className="font-semibold">{alert.observed_value.toFixed(1)}%</span>
                        <span className="text-slate-400">
                          {" "}
                          / ≥ {alert.threshold_value.toFixed(1)}%
                        </span>
                      </td>
                      <td className="px-4 py-3.5 tabular-nums text-slate-400">
                        {formatTimestamp(alert.triggered_at)}
                      </td>
                      <td className="px-4 py-3.5 text-right">
                        <div className="inline-flex items-center gap-2">
                          {alert.status === "active" ? (
                            <button
                              type="button"
                              disabled={isBusy}
                              onClick={() => void handleAcknowledge(alert.id)}
                              className="inline-flex items-center gap-1 rounded-md border border-indigo-500/40 bg-indigo-500/15 px-2.5 py-1 font-medium text-indigo-200 hover:bg-indigo-500/25 disabled:opacity-50"
                            >
                              <Check className="h-3 w-3" />
                              Acknowledge
                            </button>
                          ) : null}
                          {alert.status !== "resolved" ? (
                            <button
                              type="button"
                              disabled={isBusy}
                              onClick={() => void handleResolve(alert.id)}
                              className="inline-flex items-center gap-1 rounded-md border border-emerald-500/40 bg-emerald-500/15 px-2.5 py-1 font-medium text-emerald-200 hover:bg-emerald-500/25 disabled:opacity-50"
                            >
                              <CheckCheck className="h-3 w-3" />
                              Resolve
                            </button>
                          ) : (
                            <span className="text-[11px] text-slate-500">
                              {alert.resolved_by === "system_recovery" ? "Auto-recovered" : "Resolved"}
                            </span>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
