import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { HistoryRange, MetricHistoryPoint } from "../types/api";
import { formatBytes, formatChartAxisTime, formatTimestamp } from "../utils/format";
import { EmptyState } from "./StateViews";

interface MetricChartsProps {
  points: MetricHistoryPoint[];
  range: HistoryRange;
}

interface UtilizationChartProps {
  title: string;
  subtitle: string;
  dataKey: "cpu_percent" | "ram_percent" | "disk_percent";
  color: string;
  gradientId: string;
  points: MetricHistoryPoint[];
  range: HistoryRange;
}

function UtilizationChartCard({
  title,
  subtitle,
  dataKey,
  color,
  gradientId,
  points,
  range,
}: UtilizationChartProps) {
  const hasValues = points.some((p) => p[dataKey] !== null && p[dataKey] !== undefined);

  return (
    <div className="rounded-xl border border-slate-800 bg-surface p-5">
      <div className="mb-4 flex items-baseline justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-slate-100">{title}</h3>
          <p className="text-xs text-slate-400">{subtitle}</p>
        </div>
      </div>

      {!hasValues ? (
        <EmptyState
          title="No telemetry points in this window"
          description="Waiting for the monitoring agent to report samples for this time range."
        />
      ) : (
        <div className="h-60 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={points} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
              <defs>
                <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor={color} stopOpacity={0.28} />
                  <stop offset="95%" stopColor={color} stopOpacity={0.0} />
                </linearGradient>
              </defs>
              <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" vertical={false} />
              <XAxis
                dataKey="timestamp"
                tickFormatter={(val: string) => formatChartAxisTime(val, range)}
                stroke="#64748b"
                fontSize={11}
                minTickGap={24}
              />
              <YAxis
                domain={[0, 100]}
                tickFormatter={(val: number) => `${val}%`}
                stroke="#64748b"
                fontSize={11}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: "#0f172a",
                  borderColor: "#334155",
                  borderRadius: "0.5rem",
                  fontSize: "12px",
                  color: "#f1f5f9",
                }}
                labelFormatter={(label) => formatTimestamp(String(label))}
                formatter={(value) => [
                  typeof value === "number" ? `${value.toFixed(2)}%` : "—",
                  title,
                ]}
              />
              <Area
                type="monotone"
                dataKey={dataKey}
                stroke={color}
                strokeWidth={2}
                fillOpacity={1}
                fill={`url(#${gradientId})`}
                isAnimationActive={false}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}

export function MetricCharts({ points, range }: MetricChartsProps) {
  const hasNetwork = points.some(
    (p) => p.network_bytes_sent !== null || p.network_bytes_recv !== null,
  );

  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
      <UtilizationChartCard
        title="CPU Utilization"
        subtitle="Processor load percentage"
        dataKey="cpu_percent"
        color="#6366f1"
        gradientId="cpuGrad"
        points={points}
        range={range}
      />
      <UtilizationChartCard
        title="RAM Utilization"
        subtitle="Physical memory consumption"
        dataKey="ram_percent"
        color="#8b5cf6"
        gradientId="ramGrad"
        points={points}
        range={range}
      />
      <UtilizationChartCard
        title="Disk Utilization"
        subtitle="Primary storage volume usage"
        dataKey="disk_percent"
        color="#38bdf8"
        gradientId="diskGrad"
        points={points}
        range={range}
      />

      <div className="rounded-xl border border-slate-800 bg-surface p-5">
        <div className="mb-4">
          <h3 className="text-sm font-semibold text-slate-100">Network Activity</h3>
          <p className="text-xs text-slate-400">Cumulative bytes sent and received</p>
        </div>

        {!hasNetwork ? (
          <EmptyState
            title="No network telemetry in this window"
            description="Network counters appear once the monitoring agent submits readings."
          />
        ) : (
          <div className="h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={points} margin={{ top: 8, right: 12, left: 4, bottom: 0 }}>
                <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" vertical={false} />
                <XAxis
                  dataKey="timestamp"
                  tickFormatter={(val: string) => formatChartAxisTime(val, range)}
                  stroke="#64748b"
                  fontSize={11}
                  minTickGap={24}
                />
                <YAxis
                  tickFormatter={(val: number) => formatBytes(val)}
                  stroke="#64748b"
                  fontSize={11}
                  width={70}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0f172a",
                    borderColor: "#334155",
                    borderRadius: "0.5rem",
                    fontSize: "12px",
                    color: "#f1f5f9",
                  }}
                  labelFormatter={(label) => formatTimestamp(String(label))}
                  formatter={(value, name) => [
                    typeof value === "number" ? formatBytes(value) : "—",
                    name === "network_bytes_sent" ? "Bytes Sent" : "Bytes Received",
                  ]}
                />
                <Legend
                  wrapperStyle={{ fontSize: "12px", color: "#cbd5e1" }}
                  formatter={(val) =>
                    val === "network_bytes_sent" ? "Bytes Sent" : "Bytes Received"
                  }
                />
                <Line
                  type="monotone"
                  dataKey="network_bytes_sent"
                  stroke="#6366f1"
                  strokeWidth={2}
                  dot={false}
                  isAnimationActive={false}
                />
                <Line
                  type="monotone"
                  dataKey="network_bytes_recv"
                  stroke="#a78bfa"
                  strokeWidth={2}
                  dot={false}
                  isAnimationActive={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>
    </div>
  );
}
