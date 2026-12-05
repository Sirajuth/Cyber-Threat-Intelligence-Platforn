"use client";

import { useCallback, useEffect, useState } from "react";
import { api5, type AIProviderProfile } from "@/lib/api";
import { EmptyState, LoadingView } from "@/components/StateViews";

// Operator token is held in memory only (§3): never localStorage/cookies/source.
export function AIConfigClient() {
  const [profiles, setProfiles] = useState<AIProviderProfile[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  // Session-only operator token; entered by the operator, retained in memory.
  const [operatorToken, setOperatorToken] = useState("");
  const [showEntry, setShowEntry] = useState(false);
  const [form, setForm] = useState({
    display_name: "",
    adapter_type: "openai_compatible",
    base_url: "",
    model_identifier: "",
    credential_reference: "",
  });

  const load = useCallback((token?: string) => {
    setLoading(true);
    setError(null);
    api5
      .listProviders(token)
      .then(setProfiles)
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function act(id: string, action: () => Promise<unknown>, label: string) {
    setBusy(id);
    setError(null);
    setSuccess(null);
    try {
      await action();
      setSuccess(label);
      load(operatorToken || undefined);
    } catch (e) {
      setError(e instanceof Error ? e.message : `${label} failed`);
    } finally {
      setBusy(null);
    }
  }

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    setBusy("create");
    try {
      await api5.createProvider(
        {
          display_name: form.display_name,
          adapter_type: form.adapter_type,
          base_url: form.base_url || undefined,
          model_identifier: form.model_identifier || undefined,
          credential_reference: form.credential_reference || undefined,
        },
        operatorToken,
      );
      setSuccess("Provider profile created");
      setForm({ display_name: "", adapter_type: "openai_compatible", base_url: "", model_identifier: "", credential_reference: "" });
      setShowEntry(false);
      load(operatorToken || undefined);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Create failed");
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-semibold tracking-tight">AI Configuration</h1>
        <div className="flex items-center gap-2">
          <input
            type="password"
            placeholder="Operator token"
            value={operatorToken}
            onChange={(e) => setOperatorToken(e.target.value)}
            className="rounded border border-surface-300 px-2 py-1 text-sm"
          />
          <button
            onClick={() => setShowEntry((v) => !v)}
            className="rounded bg-surface-900 px-3 py-1.5 text-sm text-white hover:bg-surface-800"
          >
            {showEntry ? "Cancel" : "New provider"}
          </button>
        </div>
      </div>

      <p className="text-xs text-surface-700">
        Provider profiles are runtime-editable. Credentials are referenced by name and
        resolved server-side; only <code>credential_reference</code> and{" "}
        <code>secret_configured</code> are shown — never secret values. Mutations
        require the operator token (held in memory for this page only).
      </p>

      {error && (
        <div className="rounded border border-red-200 bg-red-50 p-2 text-sm text-red-700">{error}</div>
      )}
      {success && (
        <div className="rounded border border-green-200 bg-green-50 p-2 text-sm text-green-800">{success}</div>
      )}

      {showEntry && (
        <form
          onSubmit={handleCreate}
          className="grid gap-3 rounded-lg border border-surface-200 bg-white p-4 sm:grid-cols-2"
        >
          <label className="text-sm">
            <span className="mb-1 block font-medium">Display name</span>
            <input required value={form.display_name} onChange={(e) => setForm({ ...form, display_name: e.target.value })} className="w-full rounded border border-surface-300 px-2 py-1" />
          </label>
          <label className="text-sm">
            <span className="mb-1 block font-medium">Adapter</span>
            <select value={form.adapter_type} onChange={(e) => setForm({ ...form, adapter_type: e.target.value })} className="w-full rounded border border-surface-300 px-2 py-1">
              <option value="openai_compatible">OpenAI-compatible</option>
              <option value="disabled">Disabled</option>
            </select>
          </label>
          <label className="text-sm">
            <span className="mb-1 block font-medium">Base URL</span>
            <input value={form.base_url} onChange={(e) => setForm({ ...form, base_url: e.target.value })} className="w-full rounded border border-surface-300 px-2 py-1" />
          </label>
          <label className="text-sm">
            <span className="mb-1 block font-medium">Model identifier</span>
            <input value={form.model_identifier} onChange={(e) => setForm({ ...form, model_identifier: e.target.value })} className="w-full rounded border border-surface-300 px-2 py-1" />
          </label>
          <label className="text-sm">
            <span className="mb-1 block font-medium">Credential reference</span>
            <input value={form.credential_reference} onChange={(e) => setForm({ ...form, credential_reference: e.target.value })} placeholder="AI_SECRET_PRIMARY" className="w-full rounded border border-surface-300 px-2 py-1 font-mono text-sm" />
          </label>
          <div className="sm:col-span-2">
            <button type="submit" disabled={busy === "create"} className="rounded bg-surface-900 px-3 py-1.5 text-sm text-white disabled:opacity-50">
              {busy === "create" ? "Creating..." : "Create provider"}
            </button>
          </div>
        </form>
      )}

      {loading ? (
        <LoadingView />
      ) : profiles.length === 0 ? (
        <EmptyState title="No AI provider profiles" hint="Add a provider profile to enable AI-assisted research." />
      ) : (
        <div className="overflow-x-auto rounded-lg border border-surface-200 bg-white">
          <table className="w-full text-sm">
            <thead className="bg-surface-100 text-left text-surface-700">
              <tr>
                <th className="px-3 py-2 font-medium">Name</th>
                <th className="px-3 py-2 font-medium">Adapter</th>
                <th className="px-3 py-2 font-medium">Model</th>
                <th className="px-3 py-2 font-medium">Secret</th>
                <th className="px-3 py-2 font-medium">Active</th>
                <th className="px-3 py-2 font-medium">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-surface-200">
              {profiles.map((p) => (
                <tr key={p.id}>
                  <td className="px-3 py-2">{p.display_name}</td>
                  <td className="px-3 py-2">{p.adapter_type}</td>
                  <td className="px-3 py-2 font-mono text-xs">{p.model_identifier ?? "—"}</td>
                  <td className="px-3 py-2">
                    {p.credential_reference ? (p.secret_configured ? "configured" : "missing") : "none"}
                  </td>
                  <td className="px-3 py-2">{p.active_for_new_runs ? "yes" : "no"}</td>
                  <td className="px-3 py-2">
                    <div className="flex flex-wrap gap-1">
                      {!p.active_for_new_runs && (
                        <button onClick={() => act(p.id, () => api5.activateProvider(p.id, operatorToken), "Activated")} disabled={busy === p.id} className="rounded border border-surface-300 px-1.5 py-0.5 text-xs hover:bg-surface-100 disabled:opacity-50">
                          Activate
                        </button>
                      )}
                      {p.enabled && (
                        <button onClick={() => act(p.id, () => api5.disableProvider(p.id, operatorToken), "Disabled")} disabled={busy === p.id} className="rounded border border-surface-300 px-1.5 py-0.5 text-xs hover:bg-surface-100 disabled:opacity-50">
                          Disable
                        </button>
                      )}
                      <button onClick={() => act(p.id, () => api5.testProvider(p.id, operatorToken), "Tested")} disabled={busy === p.id} className="rounded border border-surface-300 px-1.5 py-0.5 text-xs hover:bg-surface-100 disabled:opacity-50">
                        Test
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
