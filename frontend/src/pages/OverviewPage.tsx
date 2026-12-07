import { Bell, CheckCircle2, Cpu, HardDrive, MemoryStick, RefreshCw, Server, WifiOff } from "lucide-react";
import { useCallback } from "react";
import { Link } from "react-router-dom";

import { listAlerts } from "../api/alerts";
import { listMachines } from "../api/machines";
import { getMachineHistory } from "../api/metrics";
import { KpiCard } from "../components/KpiCard";
import { EmptyState, ErrorBanner, LoadingState, UsageBar } from "../components/StateViews";
import { AlertStatusBadge, MachineStatusBadge, SeverityBadge } from "../components/StatusBadge";
import { usePolling } from "../hooks/usePolling";
import type { AlertResponse, MachineListItem, MetricHistoryPoint } from "../types/api";
import { formatPercent, formatRelativeTime } from "../utils/format";

interface OverviewData {
  machines: MachineListItem[];
  latestByMachine: Record<string, MetricHistoryPoint | null>;
  activeAlertCount: number;
  recentAlerts: AlertResponse[];
}

function average(values: number[]): number | null {
  if (values.length === 0) return null;
  return values.reduce((acc, v) => acc + v, 0) / values.length;
}

export function OverviewPage() {
  const fetchOverview = useCallback(async (): Promise<OverviewData> => {
    const [machinesRes, activeAlertsRes, recentAlertsRes] = await Promise.all([
      listMachines(),
      listAlerts({ status: "active", limit: 1 }),
      listAlerts({ limit: 8 }),
    ]);

    const reportedMachines = machinesRes.items
      .filter((m) => m.last_seen_at !== null)
      .slice(0, 20);

    const historyResults = await Promise.allSettled(
      reportedMachines.map((m) => getMachineHistory(m.id, { range: "1h", limit: 1 })),
    );

    const latestByMachine: Record<string, MetricHistoryPoint | null> = {};
    reportedMachines.forEach((machine, index) => {
      const result = historyResults[index];
      if (result && result.status === "fulfilled" && result.value.points.length > 0) {
        const pts = result.value.points;
        latestByMachine[machine.id] = pts[pts.length - 1] ?? null;
      } else {
        latestByMachine[machine.id] = null;
      }
    });

    return {
      machines: machinesRes.items,
      latestByMachine,
      activeAlertCount: activeAlertsRes.total,
      recentAlerts: recentAlertsRes.items,
    };
  }, []);

  const { data, error, isLoading, isRefreshing, lastUpdated, refresh } = usePolling(fetchOverview);

  if (isLoading && !data) {
    return <LoadingState message="Loading infrastructure overview..." />;
  }

  const machines = data?.machines ?? [];
  const latestByMachine = data?.latestByMachine ?? {};
  const onlineCount = machines.filter((m) => m.status === "online").length;
  const offlineCount = machines.filter((m) => m.status === "offline").length;
  const neverReportedCount = machines.filter((m) => m.status === "never_reported").length;

  const latestPoints = Object.values(latestByMachine).filter(
    (p): p is MetricHistoryPoint => p !== null,
  );
  const avgCpu = average(
    latestPoints.map((p) => p.cpu_percent).filter((v): v is number => v !== null),
  );
  const avgRam = average(
    latestPoints.map((p) => p.ram_percent).filter((v): v is number => v !== null),
  );
  const avgDisk = average(
    latestPoints.map((p) => p.disk_percent).filter((v): v is number => v !== null),
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-100">Fleet Overview</h1>
          <p className="text-xs text-slate-400">
            Real-time health, utilization averages, and active alert status
          </p>
        </div>

        <div className="flex items-center gap-3">
          {lastUpdated ? (
            <span className="text-xs text-slate-400 tabular-nums">
              Updated {lastUpdated.toLocaleTimeString()}
            </span>
          ) : null}
          <button
            type="button"
            onClick={() => void refresh()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-surface px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-indigo-500/50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${isRefreshing ? "animate-spin text-indigo-400" : ""}`} />
            Refresh
          </button>
        </div>
      </div>

      {error ? <ErrorBanner message={error} onRetry={() => void refresh()} /> : null}

      {/* Fleet KPI Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          title="Total Machines"
          value={machines.length}
          subtitle={`${neverReportedCount} awaiting first report`}
          icon={<Server className="h-4 w-4" />}
          accent="indigo"
        />
        <KpiCard
          title="Online Machines"
          value={onlineCount}
          subtitle="Within heartbeat timeout"
          icon={<CheckCircle2 className="h-4 w-4 text-emerald-400" />}
          accent="emerald"
        />
        <KpiCard
          title="Offline Machines"
          value={offlineCount}
          subtitle="Heartbeat timeout exceeded"
          icon={<WifiOff className="h-4 w-4 text-rose-400" />}
          accent={offlineCount > 0 ? "rose" : "default"}
        />
        <KpiCard
          title="Active Alerts"
          value={data?.activeAlertCount ?? 0}
          subtitle="Unacknowledged threshold breaches"
          icon={<Bell className="h-4 w-4 text-amber-400" />}
          accent={(data?.activeAlertCount ?? 0) > 0 ? "amber" : "default"}
        />
      </div>

      {/* Fleet Resource Summaries */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <div className="rounded-xl border border-slate-800 bg-surface p-5">
          <div className="mb-3 flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
              Fleet CPU Average
            </span>
            <Cpu className="h-4 w-4 text-indigo-400" />
          </div>
          <p className="mb-3 text-2xl font-semibold tabular-nums text-slate-100">
            {formatPercent(avgCpu)}
          </p>
          <UsageBar percent={avgCpu} />
        </div>

        <div className="rounded-xl border border-slate-800 bg-surface p-5">
          <div className="mb-3 flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
              Fleet RAM Average
            </span>
            <MemoryStick className="h-4 w-4 text-violet-400" />
          </div>
          <p className="mb-3 text-2xl font-semibold tabular-nums text-slate-100">
            {formatPercent(avgRam)}
          </p>
          <UsageBar percent={avgRam} />
        </div>

        <div className="rounded-xl border border-slate-800 bg-surface p-5">
          <div className="mb-3 flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
              Fleet Disk Average
            </span>
            <HardDrive className="h-4 w-4 text-sky-400" />
          </div>
          <p className="mb-3 text-2xl font-semibold tabular-nums text-slate-100">
            {formatPercent(avgDisk)}
          </p>
          <UsageBar percent={avgDisk} />
        </div>
      </div>

      {/* Machine Status Overview & Recent Alerts */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-5">
        <section className="rounded-xl border border-slate-800 bg-surface p-5 xl:col-span-3">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-100">Machine Status Overview</h2>
            <Link to="/machines" className="text-xs font-medium text-indigo-400 hover:text-indigo-300">
              View all machines
            </Link>
          </div>

          {machines.length === 0 ? (
            <EmptyState
              title="No machines registered yet"
              description="Register your Windows laptop or Linux server in the Machines view to start receiving telemetry."
              action={
                <Link
                  to="/machines"
                  className="rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-indigo-500"
                >
                  Go to Machines
                </Link>
              }
            />
          ) : (
            <div className="space-y-3">
              {machines.slice(0, 6).map((machine) => {
                const latest = latestByMachine[machine.id];
                return (
                  <Link
                    key={machine.id}
                    to={`/machines/${machine.id}`}
                    className="block rounded-lg border border-slate-800 bg-panel/60 p-4 transition-colors hover:border-indigo-500/40"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="text-sm font-medium text-slate-100">
                          {machine.display_name || machine.hostname}
                        </p>
                        <p className="text-xs text-slate-400">
                          {machine.hostname} · {machine.os_name || "OS pending"} ·{" "}
                          {formatRelativeTime(machine.last_seen_at)}
                        </p>
                      </div>
                      <MachineStatusBadge status={machine.status} />
                    </div>
                    <div className="mt-3 grid grid-cols-3 gap-3">
                      <UsageBar label="CPU" percent={latest?.cpu_percent} />
                      <UsageBar label="RAM" percent={latest?.ram_percent} />
                      <UsageBar label="Disk" percent={latest?.disk_percent} />
                    </div>
                  </Link>
                );
              })}
            </div>
          )}
        </section>

        <section className="rounded-xl border border-slate-800 bg-surface p-5 xl:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-100">Recent Alerts</h2>
            <Link to="/alerts" className="text-xs font-medium text-indigo-400 hover:text-indigo-300">
              Manage alerts
            </Link>
          </div>

          {!data || data.recentAlerts.length === 0 ? (
            <EmptyState
              title="No alerts triggered"
              description="All monitored resources are currently operating within configured thresholds."
            />
          ) : (
            <div className="space-y-3">
              {data.recentAlerts.map((alert) => (
                <div
                  key={alert.id}
                  className="rounded-lg border border-slate-800 bg-panel/60 p-3.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <SeverityBadge severity={alert.severity} />
                      <span className="text-xs font-semibold uppercase text-slate-200">
                        {alert.resource_type}
                      </span>
                    </div>
                    <AlertStatusBadge status={alert.status} />
                  </div>
                  <p className="mt-2 text-xs font-medium text-slate-200">
                    {alert.machine_display_name || alert.machine_hostname}
                  </p>
                  <div className="mt-1 flex items-center justify-between text-[11px] text-slate-400 tabular-nums">
                    <span>
                      Observed {alert.observed_value.toFixed(1)}% (Threshold ≥{" "}
                      {alert.threshold_value.toFixed(1)}%)
                    </span>
                    <span>{formatRelativeTime(alert.triggered_at)}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
