import {
  ArrowLeft,
  ArrowDownToLine,
  ArrowUpFromLine,
  Check,
  Copy,
  Cpu,
  HardDrive,
  KeyRound,
  MemoryStick,
  Power,
  Trash2,
} from "lucide-react";
import { useCallback, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { listAlerts } from "../api/alerts";
import { getErrorMessage } from "../api/client";
import { deleteMachine, getMachine, rotateMachineToken, updateMachine } from "../api/machines";
import { getMachineHistory } from "../api/metrics";
import { KpiCard } from "../components/KpiCard";
import { MetricCharts } from "../components/MetricCharts";
import { EmptyState, ErrorBanner, LoadingState } from "../components/StateViews";
import { AlertStatusBadge, MachineStatusBadge, SeverityBadge } from "../components/StatusBadge";
import { usePolling } from "../hooks/usePolling";
import type {
  AlertResponse,
  HistoryRange,
  MachineListItem,
  MetricHistoryResponse,
  RotateTokenResponse,
} from "../types/api";
import { formatBytes, formatPercent, formatRelativeTime, formatTimestamp } from "../utils/format";

const TIME_RANGES: Array<{ value: HistoryRange; label: string }> = [
  { value: "15m", label: "15m" },
  { value: "1h", label: "1h" },
  { value: "24h", label: "24h" },
  { value: "7d", label: "7d" },
];

interface MachineDetailBundle {
  machine: MachineListItem;
  history: MetricHistoryResponse;
  alerts: AlertResponse[];
}

export function MachineDetailPage() {
  const { machineId } = useParams<{ machineId: string }>();
  const navigate = useNavigate();

  const [range, setRange] = useState<HistoryRange>("1h");
  const [actionError, setActionError] = useState<string | null>(null);
  const [rotatedToken, setRotatedToken] = useState<RotateTokenResponse | null>(null);
  const [copiedToken, setCopiedToken] = useState(false);
  const [busyAction, setBusyAction] = useState(false);

  const fetcher = useCallback(async (): Promise<MachineDetailBundle> => {
    if (!machineId) {
      throw new Error("Missing machine ID.");
    }
    const [machine, history, alertsRes] = await Promise.all([
      getMachine(machineId),
      getMachineHistory(machineId, { range, limit: 500 }),
      listAlerts({ machine_id: machineId, limit: 15 }),
    ]);
    return { machine, history, alerts: alertsRes.items };
  }, [machineId, range]);

  const { data, error, isLoading, refresh } = usePolling(fetcher, [machineId, range]);

  const handleRotateToken = async () => {
    if (!machineId) return;
    setActionError(null);
    setBusyAction(true);
    try {
      const res = await rotateMachineToken(machineId);
      setRotatedToken(res);
      await refresh();
    } catch (err) {
      setActionError(getErrorMessage(err));
    } finally {
      setBusyAction(false);
    }
  };

  const handleToggleActive = async (currentlyActive: boolean) => {
    if (!machineId) return;
    setActionError(null);
    setBusyAction(true);
    try {
      await updateMachine(machineId, { is_active: !currentlyActive });
      await refresh();
    } catch (err) {
      setActionError(getErrorMessage(err));
    } finally {
      setBusyAction(false);
    }
  };

  const handleDelete = async () => {
    if (!machineId) return;
    if (!window.confirm("Delete this machine and all its historical metrics and alerts?")) {
      return;
    }
    setActionError(null);
    setBusyAction(true);
    try {
      await deleteMachine(machineId);
      navigate("/machines", { replace: true });
    } catch (err) {
      setActionError(getErrorMessage(err));
      setBusyAction(false);
    }
  };

  const copyRotatedToken = async () => {
    if (!rotatedToken) return;
    try {
      await navigator.clipboard.writeText(rotatedToken.agent_token);
      setCopiedToken(true);
      window.setTimeout(() => setCopiedToken(false), 2000);
    } catch {
      // Clipboard may be restricted
    }
  };

  if (isLoading && !data) {
    return <LoadingState message="Loading machine telemetry..." />;
  }

  if (error && !data) {
    return (
      <div className="space-y-4">
        <Link
          to="/machines"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-indigo-400 hover:text-indigo-300"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Machines
        </Link>
        <ErrorBanner message={error} onRetry={() => void refresh()} />
      </div>
    );
  }

  if (!data) return null;

  const { machine, history, alerts } = data;
  const latestPoint =
    history.points.length > 0 ? history.points[history.points.length - 1] : null;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link
            to="/machines"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-indigo-400 hover:text-indigo-300"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Machines
          </Link>
          <div className="mt-2 flex flex-wrap items-center gap-3">
            <h1 className="text-xl font-semibold text-slate-100">
              {machine.display_name || machine.hostname}
            </h1>
            <MachineStatusBadge status={machine.status} />
            {!machine.is_active ? (
              <span className="rounded-md border border-rose-500/30 bg-rose-500/10 px-2 py-0.5 text-xs font-medium text-rose-300">
                Agent Revoked
              </span>
            ) : null}
          </div>
          <p className="mt-1 text-xs text-slate-400">
            {machine.hostname} ·{" "}
            {machine.os_name
              ? `${machine.os_name} ${machine.os_version ?? ""} (${machine.architecture ?? "unknown"})`
              : "OS metadata pending"}{" "}
            · Last heartbeat: {formatRelativeTime(machine.last_seen_at)}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={busyAction}
            onClick={() => void handleRotateToken()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-surface px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-indigo-500/50 disabled:opacity-60"
          >
            <KeyRound className="h-3.5 w-3.5 text-indigo-400" />
            Rotate Token
          </button>
          <button
            type="button"
            disabled={busyAction}
            onClick={() => void handleToggleActive(machine.is_active)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-surface px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-amber-500/50 disabled:opacity-60"
          >
            <Power className="h-3.5 w-3.5 text-amber-400" />
            {machine.is_active ? "Disable Agent" : "Enable Agent"}
          </button>
          <button
            type="button"
            disabled={busyAction}
            onClick={() => void handleDelete()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-1.5 text-xs font-medium text-rose-300 hover:bg-rose-500/20 disabled:opacity-60"
          >
            <Trash2 className="h-3.5 w-3.5" />
            Delete
          </button>
        </div>
      </div>

      {error ? <ErrorBanner message={error} onRetry={() => void refresh()} /> : null}
      {actionError ? <ErrorBanner message={actionError} /> : null}

      {rotatedToken ? (
        <div className="rounded-xl border border-indigo-500/40 bg-indigo-500/10 p-4">
          <p className="text-xs font-semibold text-indigo-200">
            New Agent Token Issued ({rotatedToken.warning})
          </p>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <code className="flex-1 overflow-x-auto rounded-lg border border-slate-700 bg-canvas px-3 py-2 font-mono text-xs text-indigo-300">
              {rotatedToken.agent_token}
            </code>
            <button
              type="button"
              onClick={copyRotatedToken}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-surface px-3 py-2 text-xs font-medium text-slate-200"
            >
              {copiedToken ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
              {copiedToken ? "Copied" : "Copy"}
            </button>
          </div>
        </div>
      ) : null}

      {/* Current Resource & Network KPIs */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <KpiCard
          title="Current CPU"
          value={formatPercent(latestPoint?.cpu_percent)}
          subtitle={`Avg ${formatPercent(history.summary.avg_cpu_percent)} · Max ${formatPercent(history.summary.max_cpu_percent)}`}
          icon={<Cpu className="h-4 w-4" />}
          accent="indigo"
        />
        <KpiCard
          title="Current RAM"
          value={formatPercent(latestPoint?.ram_percent)}
          subtitle={`Avg ${formatPercent(history.summary.avg_ram_percent)} · Max ${formatPercent(history.summary.max_ram_percent)}`}
          icon={<MemoryStick className="h-4 w-4 text-violet-400" />}
        />
        <KpiCard
          title="Current Disk"
          value={formatPercent(latestPoint?.disk_percent)}
          subtitle={`Avg ${formatPercent(history.summary.avg_disk_percent)} · Max ${formatPercent(history.summary.max_disk_percent)}`}
          icon={<HardDrive className="h-4 w-4 text-sky-400" />}
        />
        <KpiCard
          title="Network Sent"
          value={formatBytes(latestPoint?.network_bytes_sent)}
          subtitle="Cumulative outbound"
          icon={<ArrowUpFromLine className="h-4 w-4 text-indigo-400" />}
        />
        <KpiCard
          title="Network Received"
          value={formatBytes(latestPoint?.network_bytes_recv)}
          subtitle="Cumulative inbound"
          icon={<ArrowDownToLine className="h-4 w-4 text-violet-400" />}
        />
      </div>

      {/* Time-Range Selector & Historical Charts */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-surface px-5 py-3.5">
        <div>
          <h2 className="text-sm font-semibold text-slate-100">Historical Telemetry</h2>
          <p className="text-xs text-slate-400">
            {history.summary.sample_count} samples · Aggregation:{" "}
            <span className="font-mono text-slate-300">{history.aggregation}</span>
            {history.truncated ? " (capped to latest points)" : ""}
          </p>
        </div>

        <div className="flex gap-1.5">
          {TIME_RANGES.map((opt) => (
            <button
              key={opt.value}
              type="button"
              onClick={() => setRange(opt.value)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                range === opt.value
                  ? "bg-indigo-600 text-white"
                  : "border border-slate-800 bg-panel text-slate-300 hover:border-slate-700"
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      <MetricCharts points={history.points} range={range} />

      {/* Metadata & Machine Alerts */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-slate-800 bg-surface p-5">
          <h2 className="mb-4 text-sm font-semibold text-slate-100">Machine Metadata</h2>
          <dl className="grid grid-cols-1 gap-3 text-xs sm:grid-cols-2">
            <div>
              <dt className="text-slate-400">Machine ID</dt>
              <dd className="mt-0.5 font-mono text-slate-200">{machine.id}</dd>
            </div>
            <div>
              <dt className="text-slate-400">OS Identifier</dt>
              <dd className="mt-0.5 font-mono text-slate-200">
                {machine.machine_identifier || "Unbound (set on first ingest)"}
              </dd>
            </div>
            <div>
              <dt className="text-slate-400">Token Prefix</dt>
              <dd className="mt-0.5 font-mono text-slate-200">{machine.agent_token_prefix}…</dd>
            </div>
            <div>
              <dt className="text-slate-400">Heartbeat Timeout</dt>
              <dd className="mt-0.5 text-slate-200">
                {machine.heartbeat_timeout_seconds
                  ? `${machine.heartbeat_timeout_seconds}s (override)`
                  : "45s (global default)"}
              </dd>
            </div>
            <div>
              <dt className="text-slate-400">Registered At</dt>
              <dd className="mt-0.5 text-slate-200 tabular-nums">
                {formatTimestamp(machine.registered_at)}
              </dd>
            </div>
            <div>
              <dt className="text-slate-400">Last Heartbeat</dt>
              <dd className="mt-0.5 text-slate-200 tabular-nums">
                {formatTimestamp(machine.last_seen_at)}
              </dd>
            </div>
          </dl>
        </section>

        <section className="rounded-xl border border-slate-800 bg-surface p-5">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-100">Machine Alerts</h2>
            <Link to="/alerts" className="text-xs font-medium text-indigo-400 hover:text-indigo-300">
              All alerts
            </Link>
          </div>
          {alerts.length === 0 ? (
            <EmptyState
              title="No alerts for this machine"
              description="Threshold violations for CPU, RAM, or disk on this host will appear here."
            />
          ) : (
            <div className="space-y-2.5">
              {alerts.map((alert) => (
                <div
                  key={alert.id}
                  className="flex items-center justify-between gap-3 rounded-lg border border-slate-800 bg-panel/60 px-3.5 py-2.5 text-xs"
                >
                  <div className="flex items-center gap-2.5">
                    <SeverityBadge severity={alert.severity} />
                    <div>
                      <span className="font-semibold uppercase text-slate-200">
                        {alert.resource_type}
                      </span>
                      <span className="ml-2 text-slate-400 tabular-nums">
                        {alert.observed_value.toFixed(1)}% (≥ {alert.threshold_value.toFixed(1)}%)
                      </span>
                    </div>
                  </div>
                  <AlertStatusBadge status={alert.status} />
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
