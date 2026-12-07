import type { ReactNode } from "react";

interface KpiCardProps {
  title: string;
  value: string | number;
  subtitle?: string;
  icon?: ReactNode;
  accent?: "default" | "indigo" | "emerald" | "rose" | "amber";
}

const ACCENT_MAP = {
  default: "text-slate-100",
  indigo: "text-indigo-400",
  emerald: "text-emerald-400",
  rose: "text-rose-400",
  amber: "text-amber-400",
};

export function KpiCard({ title, value, subtitle, icon, accent = "default" }: KpiCardProps) {
  return (
    <div className="rounded-xl border border-slate-800 bg-surface p-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-medium uppercase tracking-wider text-slate-400">{title}</p>
          <p className={`mt-2 text-2xl font-semibold tabular-nums ${ACCENT_MAP[accent]}`}>
            {value}
          </p>
          {subtitle ? <p className="mt-1 text-xs text-slate-400">{subtitle}</p> : null}
        </div>
        {icon ? (
          <div className="rounded-lg border border-slate-800 bg-panel p-2.5 text-indigo-400">
            {icon}
          </div>
        ) : null}
      </div>
    </div>
  );
}
