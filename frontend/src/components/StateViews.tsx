import { AlertTriangle, Loader2 } from "lucide-react";
import type { ReactNode } from "react";

export function LoadingState({ message = "Loading telemetry..." }: { message?: string }) {
  return (
    <div className="flex min-h-[220px] items-center justify-center rounded-xl border border-slate-800 bg-surface p-8">
      <div className="flex items-center gap-3 text-sm text-slate-400">
        <Loader2 className="h-5 w-5 animate-spin text-indigo-400" />
        <span>{message}</span>
      </div>
    </div>
  );
}

export function ErrorBanner({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-200"
    >
      <div className="flex items-center gap-2.5">
        <AlertTriangle className="h-4 w-4 shrink-0 text-rose-400" />
        <span>{message}</span>
      </div>
      {onRetry ? (
        <button
          type="button"
          onClick={onRetry}
          className="rounded-lg border border-rose-500/40 bg-rose-500/20 px-3 py-1 text-xs font-medium text-rose-100 hover:bg-rose-500/30"
        >
          Retry
        </button>
      ) : null}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex min-h-[200px] flex-col items-center justify-center rounded-xl border border-dashed border-slate-800 bg-surface/60 p-8 text-center">
      <p className="text-sm font-medium text-slate-200">{title}</p>
      <p className="mt-1 max-w-md text-xs text-slate-400">{description}</p>
      {action ? <div className="mt-4">{action}</div> : null}
    </div>
  );
}

export function UsageBar({
  label,
  percent,
}: {
  label?: string;
  percent: number | null | undefined;
}) {
  const safePercent =
    percent !== null && percent !== undefined && !Number.isNaN(percent)
      ? Math.max(0, Math.min(100, percent))
      : null;

  let barColor = "bg-indigo-500";
  if (safePercent !== null) {
    if (safePercent >= 90) barColor = "bg-rose-500";
    else if (safePercent >= 75) barColor = "bg-amber-500";
  }

  return (
    <div className="w-full">
      {label ? (
        <div className="mb-1 flex items-center justify-between text-xs">
          <span className="text-slate-400">{label}</span>
          <span className="font-medium tabular-nums text-slate-200">
            {safePercent !== null ? `${safePercent.toFixed(1)}%` : "—"}
          </span>
        </div>
      ) : null}
      <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
        <div
          className={`h-full rounded-full transition-all ${barColor}`}
          style={{ width: `${safePercent ?? 0}%` }}
        />
      </div>
    </div>
  );
}
