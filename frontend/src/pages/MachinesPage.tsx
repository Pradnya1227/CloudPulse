import { ChevronRight, Plus, Search } from "lucide-react";
import { useCallback, useState } from "react";
import { Link } from "react-router-dom";

import { listMachines } from "../api/machines";
import { RegisterMachineModal } from "../components/RegisterMachineModal";
import { EmptyState, ErrorBanner, LoadingState } from "../components/StateViews";
import { MachineStatusBadge } from "../components/StatusBadge";
import { usePolling } from "../hooks/usePolling";
import type { MachineStatus } from "../types/api";
import { formatRelativeTime, formatTimestamp } from "../utils/format";

const STATUS_OPTIONS: Array<{ value: "all" | MachineStatus; label: string }> = [
  { value: "all", label: "All" },
  { value: "online", label: "Online" },
  { value: "offline", label: "Offline" },
  { value: "never_reported", label: "Never Reported" },
];

export function MachinesPage() {
  const [statusFilter, setStatusFilter] = useState<"all" | MachineStatus>("all");
  const [search, setSearch] = useState("");
  const [modalOpen, setModalOpen] = useState(false);

  const fetcher = useCallback(
    () => listMachines({ status: statusFilter, search }),
    [statusFilter, search],
  );

  const { data, error, isLoading, refresh } = usePolling(fetcher, [statusFilter, search]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-100">Machines</h1>
          <p className="text-xs text-slate-400">
            Registered computers, servers, and virtual machines reporting to CloudPulse
          </p>
        </div>

        <button
          type="button"
          onClick={() => setModalOpen(true)}
          className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-3.5 py-2 text-sm font-medium text-white hover:bg-indigo-500"
        >
          <Plus className="h-4 w-4" />
          Register Machine
        </button>
      </div>

      {/* Filters */}
      <div className="flex flex-col gap-3 rounded-xl border border-slate-800 bg-surface p-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative flex-1 sm:max-w-xs">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search name or hostname..."
            className="w-full rounded-lg border border-slate-700 bg-canvas py-2 pl-9 pr-3 text-sm text-slate-100 placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <div className="flex flex-wrap gap-1.5">
          {STATUS_OPTIONS.map((opt) => (
            <button
              key={opt.value}
              type="button"
              onClick={() => setStatusFilter(opt.value)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                statusFilter === opt.value
                  ? "bg-indigo-600 text-white"
                  : "border border-slate-800 bg-panel text-slate-300 hover:border-slate-700"
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      {error ? <ErrorBanner message={error} onRetry={() => void refresh()} /> : null}

      {isLoading && !data ? (
        <LoadingState message="Loading registered machines..." />
      ) : !data || data.items.length === 0 ? (
        <EmptyState
          title="No matching machines found"
          description="Register a machine to generate its one-time agent token, or adjust your search and status filters."
          action={
            <button
              type="button"
              onClick={() => setModalOpen(true)}
              className="rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-indigo-500"
            >
              Register Machine
            </button>
          }
        />
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-800 bg-surface">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 bg-panel/70 text-xs uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-5 py-3.5 font-medium">Machine</th>
                  <th className="px-5 py-3.5 font-medium">Hostname</th>
                  <th className="px-5 py-3.5 font-medium">Operating System</th>
                  <th className="px-5 py-3.5 font-medium">Status</th>
                  <th className="px-5 py-3.5 font-medium">Last Seen</th>
                  <th className="px-5 py-3.5 font-medium text-right">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {data.items.map((machine) => (
                  <tr key={machine.id} className="hover:bg-panel/40">
                    <td className="px-5 py-4">
                      <Link
                        to={`/machines/${machine.id}`}
                        className="font-medium text-slate-100 hover:text-indigo-300"
                      >
                        {machine.display_name || machine.hostname}
                      </Link>
                      {machine.description ? (
                        <p className="mt-0.5 text-xs text-slate-400">{machine.description}</p>
                      ) : null}
                    </td>
                    <td className="px-5 py-4 font-mono text-xs text-slate-300">
                      {machine.hostname}
                    </td>
                    <td className="px-5 py-4 text-xs text-slate-300">
                      {machine.os_name
                        ? `${machine.os_name}${machine.os_version ? ` ${machine.os_version}` : ""}${
                            machine.architecture ? ` (${machine.architecture})` : ""
                          }`
                        : "Awaiting first report"}
                    </td>
                    <td className="px-5 py-4">
                      <MachineStatusBadge status={machine.status} />
                    </td>
                    <td
                      className="px-5 py-4 text-xs text-slate-300 tabular-nums"
                      title={formatTimestamp(machine.last_seen_at)}
                    >
                      {formatRelativeTime(machine.last_seen_at)}
                    </td>
                    <td className="px-5 py-4 text-right">
                      <Link
                        to={`/machines/${machine.id}`}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1 text-xs font-medium text-slate-200 hover:border-indigo-500/50 hover:text-indigo-300"
                      >
                        Inspect
                        <ChevronRight className="h-3.5 w-3.5" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <RegisterMachineModal
        isOpen={modalOpen}
        onClose={() => setModalOpen(false)}
        onRegistered={() => void refresh()}
      />
    </div>
  );
}
