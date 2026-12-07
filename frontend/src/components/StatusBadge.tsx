import type { AlertSeverity, AlertStatus, MachineStatus } from "../types/api";

const MACHINE_STATUS_STYLES: Record<MachineStatus, { label: string; badge: string; dot: string }> = {
  online: {
    label: "Online",
    badge: "bg-emerald-500/10 text-emerald-300 border-emerald-500/25",
    dot: "bg-emerald-400",
  },
  offline: {
    label: "Offline",
    badge: "bg-rose-500/10 text-rose-300 border-rose-500/25",
    dot: "bg-rose-400",
  },
  never_reported: {
    label: "Never Reported",
    badge: "bg-amber-500/10 text-amber-300 border-amber-500/25",
    dot: "bg-amber-400",
  },
};

const SEVERITY_STYLES: Record<AlertSeverity, string> = {
  warning: "bg-amber-500/10 text-amber-300 border-amber-500/25",
  critical: "bg-rose-500/10 text-rose-300 border-rose-500/25",
};

const ALERT_STATUS_STYLES: Record<AlertStatus, string> = {
  active: "bg-rose-500/10 text-rose-300 border-rose-500/25",
  acknowledged: "bg-indigo-500/10 text-indigo-300 border-indigo-500/25",
  resolved: "bg-emerald-500/10 text-emerald-300 border-emerald-500/25",
};

export function MachineStatusBadge({ status }: { status: MachineStatus }) {
  const cfg = MACHINE_STATUS_STYLES[status];
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${cfg.badge}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${cfg.dot}`} />
      {cfg.label}
    </span>
  );
}

export function SeverityBadge({ severity }: { severity: AlertSeverity }) {
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium uppercase tracking-wide ${SEVERITY_STYLES[severity]}`}
    >
      {severity}
    </span>
  );
}

export function AlertStatusBadge({ status }: { status: AlertStatus }) {
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium capitalize ${ALERT_STATUS_STYLES[status]}`}
    >
      {status}
    </span>
  );
}
