import { CheckCircle2, Save } from "lucide-react";
import { useCallback, useState, type FormEvent } from "react";

import { listThresholds, upsertThreshold } from "../api/alerts";
import { getErrorMessage } from "../api/client";
import { listMachines } from "../api/machines";
import { EmptyState, ErrorBanner, LoadingState } from "../components/StateViews";
import { usePolling } from "../hooks/usePolling";
import type { MachineListItem, ResourceType, ThresholdResponse } from "../types/api";
import { formatTimestamp } from "../utils/format";

interface ThresholdBundle {
  thresholds: ThresholdResponse[];
  machines: MachineListItem[];
}

export function SettingsPage() {
  const [scopeMachineId, setScopeMachineId] = useState<string>("");
  const [resourceType, setResourceType] = useState<ResourceType>("cpu");
  const [warningInput, setWarningInput] = useState<string>("75");
  const [criticalInput, setCriticalInput] = useState<string>("90");
  const [enabled, setEnabled] = useState<boolean>(true);
  const [saving, setSaving] = useState<boolean>(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const fetcher = useCallback(async (): Promise<ThresholdBundle> => {
    const [threshRes, machinesRes] = await Promise.all([listThresholds(), listMachines()]);
    return { thresholds: threshRes.items, machines: machinesRes.items };
  }, []);

  const { data, error, isLoading, refresh } = usePolling(fetcher);

  const machineMap = new Map(
    (data?.machines ?? []).map((m) => [m.id, m.display_name || m.hostname]),
  );

  const handleLoadIntoForm = (rule: ThresholdResponse) => {
    setScopeMachineId(rule.machine_id ?? "");
    setResourceType(rule.resource_type);
    setWarningInput(rule.warning_threshold !== null ? String(rule.warning_threshold) : "");
    setCriticalInput(String(rule.critical_threshold));
    setEnabled(rule.enabled);
    setFormError(null);
    setSuccessMsg(null);
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    setSuccessMsg(null);

    const parsedCritical = Number(criticalInput);
    if (!Number.isFinite(parsedCritical) || parsedCritical <= 0 || parsedCritical > 100) {
      setFormError("Critical threshold must be a number between 0 (exclusive) and 100.");
      return;
    }

    let parsedWarning: number | null = null;
    if (warningInput.trim() !== "") {
      parsedWarning = Number(warningInput);
      if (!Number.isFinite(parsedWarning) || parsedWarning <= 0 || parsedWarning > 100) {
        setFormError("Warning threshold must be between 0 (exclusive) and 100.");
        return;
      }
      if (parsedCritical < parsedWarning) {
        setFormError("Critical threshold must be greater than or equal to warning threshold.");
        return;
      }
    }

    setSaving(true);
    try {
      await upsertThreshold({
        machine_id: scopeMachineId || null,
        resource_type: resourceType,
        warning_threshold: parsedWarning,
        critical_threshold: parsedCritical,
        enabled,
      });
      setSuccessMsg(
        `Saved ${resourceType.toUpperCase()} threshold for ${
          scopeMachineId ? machineMap.get(scopeMachineId) || scopeMachineId : "Global Defaults"
        }.`,
      );
      await refresh();
    } catch (err) {
      setFormError(getErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  const thresholds = data?.thresholds ?? [];
  const globalRules = thresholds.filter((t) => t.machine_id === null);
  const machineRules = thresholds.filter((t) => t.machine_id !== null);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-100">Alert Thresholds</h1>
        <p className="text-xs text-slate-400">
          Configure global default thresholds and per-machine overrides for CPU, RAM, and disk
        </p>
      </div>

      {error ? <ErrorBanner message={error} onRetry={() => void refresh()} /> : null}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Upsert Form */}
        <section className="rounded-xl border border-slate-800 bg-surface p-5 lg:col-span-1">
          <h2 className="text-sm font-semibold text-slate-100">Update Threshold Rule</h2>
          <p className="mt-1 text-xs text-slate-400">
            Select Global Defaults or a specific machine override.
          </p>

          {formError ? (
            <div
              role="alert"
              className="mt-4 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-200"
            >
              {formError}
            </div>
          ) : null}

          {successMsg ? (
            <div className="mt-4 flex items-center gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
              <span>{successMsg}</span>
            </div>
          ) : null}

          <form onSubmit={handleSubmit} className="mt-4 space-y-4">
            <div>
              <label className="block text-xs font-medium text-slate-300">Scope</label>
              <select
                value={scopeMachineId}
                onChange={(e) => setScopeMachineId(e.target.value)}
                className="mt-1.5 w-full rounded-lg border border-slate-700 bg-canvas px-3 py-2 text-xs text-slate-100 focus:border-indigo-500 focus:outline-none"
              >
                <option value="">Global Default</option>
                {(data?.machines ?? []).map((m) => (
                  <option key={m.id} value={m.id}>
                    Machine: {m.display_name || m.hostname}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-300">Resource</label>
              <select
                value={resourceType}
                onChange={(e) => setResourceType(e.target.value as ResourceType)}
                className="mt-1.5 w-full rounded-lg border border-slate-700 bg-canvas px-3 py-2 text-xs text-slate-100 focus:border-indigo-500 focus:outline-none"
              >
                <option value="cpu">CPU Utilization</option>
                <option value="ram">RAM Utilization</option>
                <option value="disk">Disk Utilization</option>
              </select>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-slate-300">Warning (%)</label>
                <input
                  type="number"
                  step="0.1"
                  min="0.1"
                  max="100"
                  value={warningInput}
                  onChange={(e) => setWarningInput(e.target.value)}
                  placeholder="Optional"
                  className="mt-1.5 w-full rounded-lg border border-slate-700 bg-canvas px-3 py-2 text-xs text-slate-100 focus:border-indigo-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-300">Critical (%) *</label>
                <input
                  type="number"
                  step="0.1"
                  min="0.1"
                  max="100"
                  required
                  value={criticalInput}
                  onChange={(e) => setCriticalInput(e.target.value)}
                  className="mt-1.5 w-full rounded-lg border border-slate-700 bg-canvas px-3 py-2 text-xs text-slate-100 focus:border-indigo-500 focus:outline-none"
                />
              </div>
            </div>

            <label className="flex items-center gap-2 text-xs text-slate-300">
              <input
                type="checkbox"
                checked={enabled}
                onChange={(e) => setEnabled(e.target.checked)}
                className="rounded border-slate-700 bg-canvas text-indigo-600 focus:ring-indigo-500"
              />
              Enable threshold evaluation
            </label>

            <button
              type="submit"
              disabled={saving}
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-60"
            >
              <Save className="h-3.5 w-3.5" />
              {saving ? "Saving..." : "Save Threshold"}
            </button>
          </form>
        </section>

        {/* Configured Rules Tables */}
        <div className="space-y-6 lg:col-span-2">
          {isLoading && !data ? (
            <LoadingState message="Loading configured thresholds..." />
          ) : (
            <>
              <section className="rounded-xl border border-slate-800 bg-surface p-5">
                <h2 className="mb-3 text-sm font-semibold text-slate-100">Global Thresholds</h2>
                {globalRules.length === 0 ? (
                  <EmptyState
                    title="No global thresholds in database"
                    description="Default fallback thresholds (CPU 75/90, RAM 80/90, Disk 85/95) remain active until saved here."
                  />
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-slate-800 text-slate-400">
                        <tr>
                          <th className="py-2.5 pr-4 font-medium">Resource</th>
                          <th className="py-2.5 pr-4 font-medium">Warning</th>
                          <th className="py-2.5 pr-4 font-medium">Critical</th>
                          <th className="py-2.5 pr-4 font-medium">Enabled</th>
                          <th className="py-2.5 pr-4 font-medium">Updated</th>
                          <th className="py-2.5 text-right font-medium">Edit</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/80">
                        {globalRules.map((rule) => (
                          <tr key={rule.id}>
                            <td className="py-3 pr-4 font-semibold uppercase text-slate-200">
                              {rule.resource_type}
                            </td>
                            <td className="py-3 pr-4 tabular-nums text-amber-300">
                              {rule.warning_threshold !== null ? `${rule.warning_threshold}%` : "—"}
                            </td>
                            <td className="py-3 pr-4 tabular-nums text-rose-300">
                              {rule.critical_threshold}%
                            </td>
                            <td className="py-3 pr-4 text-slate-300">
                              {rule.enabled ? "Enabled" : "Disabled"}
                            </td>
                            <td className="py-3 pr-4 tabular-nums text-slate-400">
                              {formatTimestamp(rule.updated_at)}
                            </td>
                            <td className="py-3 text-right">
                              <button
                                type="button"
                                onClick={() => handleLoadIntoForm(rule)}
                                className="text-indigo-400 hover:text-indigo-300"
                              >
                                Edit
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>

              <section className="rounded-xl border border-slate-800 bg-surface p-5">
                <h2 className="mb-3 text-sm font-semibold text-slate-100">
                  Machine-Specific Overrides
                </h2>
                {machineRules.length === 0 ? (
                  <EmptyState
                    title="No machine-specific overrides"
                    description="All machines currently inherit global thresholds. Use the form to set host overrides."
                  />
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-slate-800 text-slate-400">
                        <tr>
                          <th className="py-2.5 pr-4 font-medium">Machine</th>
                          <th className="py-2.5 pr-4 font-medium">Resource</th>
                          <th className="py-2.5 pr-4 font-medium">Warning</th>
                          <th className="py-2.5 pr-4 font-medium">Critical</th>
                          <th className="py-2.5 pr-4 font-medium">Enabled</th>
                          <th className="py-2.5 text-right font-medium">Edit</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/80">
                        {machineRules.map((rule) => (
                          <tr key={rule.id}>
                            <td className="py-3 pr-4 font-medium text-slate-200">
                              {(rule.machine_id && machineMap.get(rule.machine_id)) ||
                                rule.machine_id}
                            </td>
                            <td className="py-3 pr-4 font-semibold uppercase text-slate-200">
                              {rule.resource_type}
                            </td>
                            <td className="py-3 pr-4 tabular-nums text-amber-300">
                              {rule.warning_threshold !== null ? `${rule.warning_threshold}%` : "—"}
                            </td>
                            <td className="py-3 pr-4 tabular-nums text-rose-300">
                              {rule.critical_threshold}%
                            </td>
                            <td className="py-3 pr-4 text-slate-300">
                              {rule.enabled ? "Enabled" : "Disabled"}
                            </td>
                            <td className="py-3 text-right">
                              <button
                                type="button"
                                onClick={() => handleLoadIntoForm(rule)}
                                className="text-indigo-400 hover:text-indigo-300"
                              >
                                Edit
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
