import { Check, Copy, KeyRound, X } from "lucide-react";
import { useState, type FormEvent } from "react";

import { getErrorMessage } from "../api/client";
import { registerMachine } from "../api/machines";
import type { MachineRegisterResponse } from "../types/api";

interface RegisterMachineModalProps {
  isOpen: boolean;
  onClose: () => void;
  onRegistered: () => void;
}

export function RegisterMachineModal({
  isOpen,
  onClose,
  onRegistered,
}: RegisterMachineModalProps) {
  const [hostname, setHostname] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [osName, setOsName] = useState("");
  const [description, setDescription] = useState("");
  const [timeoutSeconds, setTimeoutSeconds] = useState("45");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [created, setCreated] = useState<MachineRegisterResponse | null>(null);
  const [copied, setCopied] = useState(false);

  if (!isOpen) return null;

  const resetAndClose = () => {
    setHostname("");
    setDisplayName("");
    setOsName("");
    setDescription("");
    setTimeoutSeconds("45");
    setError(null);
    setCreated(null);
    setCopied(false);
    onClose();
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);

    const trimmedHost = hostname.trim();
    if (!trimmedHost) {
      setError("Hostname is required.");
      return;
    }

    const parsedTimeout = timeoutSeconds.trim() ? Number(timeoutSeconds) : undefined;
    if (parsedTimeout !== undefined && (!Number.isInteger(parsedTimeout) || parsedTimeout <= 0)) {
      setError("Heartbeat timeout must be a positive integer.");
      return;
    }

    setSubmitting(true);
    try {
      const response = await registerMachine({
        hostname: trimmedHost,
        display_name: displayName.trim() || undefined,
        os_name: osName.trim() || undefined,
        description: description.trim() || undefined,
        heartbeat_timeout_seconds: parsedTimeout,
      });
      setCreated(response);
      onRegistered();
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  const copyToken = async () => {
    if (!created) return;
    try {
      await navigator.clipboard.writeText(created.agent_token);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard may be restricted in non-HTTPS contexts
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
      <div className="w-full max-w-lg rounded-xl border border-slate-800 bg-surface p-6 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 pb-4">
          <h2 className="text-base font-semibold text-slate-100">
            {created ? "Machine Registered" : "Register Monitored Machine"}
          </h2>
          <button
            type="button"
            onClick={resetAndClose}
            className="rounded-lg p-1 text-slate-400 hover:bg-panel hover:text-slate-200"
            aria-label="Close modal"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {created ? (
          <div className="mt-5 space-y-4">
            <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200">
              {created.warning}
            </div>

            <div>
              <p className="text-xs font-medium text-slate-400">Machine ID</p>
              <p className="mt-1 font-mono text-xs text-slate-200">{created.machine.id}</p>
            </div>

            <div>
              <p className="text-xs font-medium text-slate-400">One-Time Agent Token</p>
              <div className="mt-1.5 flex items-center gap-2">
                <code className="flex-1 overflow-x-auto rounded-lg border border-slate-700 bg-canvas px-3 py-2 font-mono text-xs text-indigo-300">
                  {created.agent_token}
                </code>
                <button
                  type="button"
                  onClick={copyToken}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-panel px-3 py-2 text-xs font-medium text-slate-200 hover:border-indigo-500/50"
                >
                  {copied ? (
                    <>
                      <Check className="h-3.5 w-3.5 text-emerald-400" />
                      Copied
                    </>
                  ) : (
                    <>
                      <Copy className="h-3.5 w-3.5" />
                      Copy
                    </>
                  )}
                </button>
              </div>
            </div>

            <div className="rounded-lg border border-slate-800 bg-canvas p-3">
              <div className="mb-1.5 flex items-center gap-1.5 text-xs font-medium text-slate-300">
                <KeyRound className="h-3.5 w-3.5 text-indigo-400" />
                <span>agent/.env snippet</span>
              </div>
              <pre className="overflow-x-auto font-mono text-[11px] text-slate-400">
                {`CLOUDPULSE_AGENT_TOKEN=${created.agent_token}\nCLOUDPULSE_MACHINE_ID=${created.machine.id}`}
              </pre>
            </div>

            <div className="flex justify-end pt-2">
              <button
                type="button"
                onClick={resetAndClose}
                className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500"
              >
                Done
              </button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="mt-5 space-y-4">
            {error ? (
              <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
                {error}
              </div>
            ) : null}

            <div>
              <label className="block text-xs font-medium text-slate-300">Hostname *</label>
              <input
                type="text"
                required
                value={hostname}
                onChange={(e) => setHostname(e.target.value)}
                placeholder="e.g. PRADNYA-LAPTOP"
                className="mt-1.5 w-full rounded-lg border border-slate-700 bg-canvas px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
              />
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-medium text-slate-300">Display Name</label>
                <input
                  type="text"
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  placeholder="Windows Dev Laptop"
                  className="mt-1.5 w-full rounded-lg border border-slate-700 bg-canvas px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-300">Operating System</label>
                <input
                  type="text"
                  value={osName}
                  onChange={(e) => setOsName(e.target.value)}
                  placeholder="Windows / Linux"
                  className="mt-1.5 w-full rounded-lg border border-slate-700 bg-canvas px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-medium text-slate-300">
                  Heartbeat Timeout (s)
                </label>
                <input
                  type="number"
                  min={1}
                  max={86400}
                  value={timeoutSeconds}
                  onChange={(e) => setTimeoutSeconds(e.target.value)}
                  className="mt-1.5 w-full rounded-lg border border-slate-700 bg-canvas px-3 py-2 text-sm text-slate-100 focus:border-indigo-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-300">Description</label>
                <input
                  type="text"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Optional role or location"
                  className="mt-1.5 w-full rounded-lg border border-slate-700 bg-canvas px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
                />
              </div>
            </div>

            <div className="flex justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={resetAndClose}
                className="rounded-lg border border-slate-700 px-4 py-2 text-sm font-medium text-slate-300 hover:bg-panel"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-60"
              >
                {submitting ? "Registering..." : "Register Machine"}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
