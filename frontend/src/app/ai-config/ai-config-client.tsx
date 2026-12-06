"use client";

import { useCallback, useEffect, useState } from "react";
import { api5, type AIProviderProfile } from "@/lib/api";
import { mapBackendError } from "@/lib/errors";
import { EmptyState, LoadingView } from "@/components/StateViews";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { useToast } from "@/components/Toast";
import { useAdminAccess } from "@/components/AdminAccessProvider";

/**
 * AI Provider Configuration UI.
 *
 * Operators configure providers completely here. The provider API key is entered
 * in the form and sent ONLY over the request body (HTTPS in production) to the
 * backend, which encrypts it at rest. The key is never persisted in browser
 * storage and the API-key field is cleared immediately after submission. The UI
 * shows only "Configured"/"Not configured" and a masked suffix — never the stored
 * value.
 *
 * The administrator token lives in memory only (Administrator Access dialog);
 * it is cleared on 401, lock/logout, navigation away, and page reload.
 */

interface FormState {
  display_name: string;
  adapter_type: string;
  base_url: string;
  model_identifier: string;
  api_key: string;
  credential_reference: string;
  request_timeout_seconds: string;
  maximum_output_tokens: string;
  default_temperature: string;
  enabled: boolean;
}

const EMPTY_FORM: FormState = {
  display_name: "",
  adapter_type: "openai_compatible",
  base_url: "",
  model_identifier: "",
  api_key: "",
  credential_reference: "",
  request_timeout_seconds: "60",
  maximum_output_tokens: "2048",
  default_temperature: "0.2",
  enabled: true,
};

type ConfirmAction =
  | { kind: "activate"; id: string; name: string }
  | { kind: "disable"; id: string; name: string }
  | { kind: "rotate"; id: string; name: string; apiKey: string }
  | { kind: "remove"; id: string; name: string }
  | null;

export function AIConfigClient() {
  const toast = useToast();
  const admin = useAdminAccess();

  const [profiles, setProfiles] = useState<AIProviderProfile[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState<AIProviderProfile | null>(null);
  const [form, setForm] = useState<FormState>(EMPTY_FORM);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [showApiKey, setShowApiKey] = useState(false);
  const [showAdminDialog, setShowAdminDialog] = useState(false);
  const [adminInput, setAdminInput] = useState("");
  const [adminError, setAdminError] = useState<string | null>(null);
  const [unlocking, setUnlocking] = useState(false);
  const [confirmAction, setConfirmAction] = useState<ConfirmAction>(null);

  // Clear the admin token if the operator navigates away from this page.
  useEffect(() => {
    return () => admin.clear();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Reads the provider list. The token (if any) is read live from the admin
  // context so this never acts on a stale render-scope value.
  const load = useCallback(async () => {
    setLoading(true);
    try {
      const current = admin.getToken();
      const rows = await api5.listProviders(current ?? undefined);
      setProfiles(rows);
    } catch (e) {
      // Only a confirmed administrative 401 relocks the session.
      if (/API 401/.test(e instanceof Error ? e.message : "")) {
        admin.invalidate();
      }
      toast.error(mapBackendError(e));
    } finally {
      setLoading(false);
    }
  }, [admin, toast]);

  useEffect(() => {
    load();
  }, [load]);

  // --- Administrator Access dialog -----------------------------------------

  function openAdminDialog() {
    setAdminInput("");
    setAdminError(null);
    setShowAdminDialog(true);
  }

  async function unlock() {
    const candidate = adminInput.trim();
    if (!candidate) {
      setAdminError("Enter the administrator token to unlock.");
      return;
    }
    setUnlocking(true);
    setAdminError(null);
    const ok = await admin.unlock(candidate);
    setUnlocking(false);
    if (!ok) {
      // Invalid token: keep the dialog open; safe message only.
      setAdminError("Invalid administrator token.");
      return;
    }
    setAdminInput("");
    setAdminError(null);
    setShowAdminDialog(false);
    toast.success("Administrator access unlocked for this session.");
    await load();
  }

  function lock() {
    admin.clear();
    toast.info("Administrator access locked.");
  }

  // Handle 401 by locking + prompting re-unlock (never showing the raw body).
  async function withAdmin<T>(fn: (t: string) => Promise<T>): Promise<T | null> {
    const t = admin.getToken();
    if (!t) {
      openAdminDialog();
      return null;
    }
    try {
      return await fn(t);
    } catch (e) {
      const msg = e instanceof Error ? e.message : "";
      if (/API 401/.test(msg)) {
        // Only a confirmed administrative 401 relocks.
        admin.invalidate();
        openAdminDialog();
        toast.error("Administrator access denied.");
        return null;
      }
      // Network / validation / unrelated failures never relock.
      toast.error(mapBackendError(e));
      return null;
    }
  }

  // --- Form ----------------------------------------------------------------

  function startCreate() {
    setEditing(null);
    setForm(EMPTY_FORM);
    setFieldErrors({});
    setShowApiKey(false);
    setShowForm(true);
  }

  function startEdit(p: AIProviderProfile) {
    setEditing(p);
    setForm({
      display_name: p.display_name,
      adapter_type: p.adapter_type,
      base_url: p.base_url ?? "",
      model_identifier: p.model_identifier ?? "",
      api_key: "", // never prefill; leave blank to keep the existing key
      credential_reference: p.credential_reference ?? "",
      request_timeout_seconds: String(p.request_timeout_seconds),
      maximum_output_tokens: String(p.maximum_output_tokens),
      default_temperature: String(p.default_temperature),
      enabled: p.enabled,
    });
    setFieldErrors({});
    setShowApiKey(false);
    setShowForm(true);
  }

  function validate(): boolean {
    const errors: Record<string, string> = {};
    if (!form.display_name.trim()) errors.display_name = "Display name is required.";
    if (form.adapter_type === "openai_compatible" && !form.base_url.trim()) {
      errors.base_url = "Base URL is required for OpenAI-compatible providers.";
    } else if (form.base_url.trim() && !/^https?:\/\//i.test(form.base_url.trim())) {
      errors.base_url = "Base URL must start with http:// or https://.";
    }
    if (!editing) {
      const hasKey = form.api_key.trim().length > 0;
      const hasRef = form.credential_reference.trim().length > 0;
      if (!hasKey && !hasRef) {
        errors.api_key = "Enter a provider API key (or switch to an environment reference).";
      }
      if (hasKey && hasRef) {
        errors.api_key = "Provide either an API key or an environment reference, not both.";
      }
    }
    const timeout = Number(form.request_timeout_seconds);
    if (!Number.isFinite(timeout) || timeout < 1 || timeout > 600) {
      errors.request_timeout_seconds = "Timeout must be between 1 and 600 seconds.";
    }
    const tokens = Number(form.maximum_output_tokens);
    if (!Number.isInteger(tokens) || tokens < 1 || tokens > 200000) {
      errors.maximum_output_tokens = "Max output tokens must be 1–200000.";
    }
    const temp = Number(form.default_temperature);
    if (!Number.isFinite(temp) || temp < 0 || temp > 2) {
      errors.default_temperature = "Temperature must be between 0 and 2.";
    }
    setFieldErrors(errors);
    return Object.keys(errors).length === 0;
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!validate()) {
      toast.error("Please correct the highlighted fields.");
      return;
    }
    setBusy(editing ? "update" : "create");
    const numeric = {
      request_timeout_seconds: Number(form.request_timeout_seconds),
      maximum_output_tokens: Number(form.maximum_output_tokens),
      default_temperature: Number(form.default_temperature),
    };
    try {
      if (editing) {
        await withAdmin((t) =>
          api5.updateProvider(
            editing.id,
            {
              display_name: form.display_name.trim(),
              adapter_type: form.adapter_type,
              base_url: form.base_url.trim() || null,
              model_identifier: form.model_identifier.trim() || null,
              enabled: form.enabled,
              ...numeric,
            },
            t,
          ),
        );
        toast.success("Provider configuration updated.");
      } else {
        await withAdmin((t) =>
          api5.createProvider(
            {
              display_name: form.display_name.trim(),
              adapter_type: form.adapter_type,
              base_url: form.base_url.trim() || null,
              model_identifier: form.model_identifier.trim() || null,
              api_key: form.api_key.trim() || undefined,
              credential_reference: form.credential_reference.trim() || undefined,
              credential_source: form.credential_reference.trim()
                ? "environment_reference"
                : "encrypted_database",
              enabled: form.enabled,
              ...numeric,
            },
            t,
          ),
        );
        toast.success("Provider created.");
      }
      // Clear the API-key field immediately after submission.
      setForm((f) => ({ ...f, api_key: "" }));
      setShowApiKey(false);
      setShowForm(false);
      setEditing(null);
      await load();
    } finally {
      setBusy(null);
    }
  }

  // --- Row actions ---------------------------------------------------------

  async function doActivate(id: string) {
    setBusy(id);
    const res = await withAdmin((t) => api5.activateProvider(id, t));
    if (res) toast.success("Provider activated.");
    setBusy(null);
    setConfirmAction(null);
    await load();
  }

  async function doDisable(id: string) {
    setBusy(id);
    const res = await withAdmin((t) => api5.disableProvider(id, t));
    if (res) toast.success("Provider disabled.");
    setBusy(null);
    setConfirmAction(null);
    await load();
  }

  async function doRotate(id: string, apiKey: string) {
    setBusy(id);
    const res = await withAdmin((t) => api5.rotateApiKey(id, apiKey, t));
    if (res) toast.success("API key replaced.");
    setBusy(null);
    setConfirmAction(null);
    await load();
  }

  async function doRemove(id: string) {
    setBusy(id);
    const res = await withAdmin((t) => api5.removeApiKey(id, t));
    if (res) toast.success("API key removed.");
    setBusy(null);
    setConfirmAction(null);
    await load();
  }

  async function doTest(id: string) {
    setBusy(id);
    const res = await withAdmin((t) => api5.testProvider(id, t));
    if (res) {
      if (res.status === "ok") toast.success("Connection test succeeded.");
      else toast.error(res.reason || "Connection test failed.");
    }
    setBusy(null);
    await load();
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-semibold tracking-tight">AI Configuration</h1>
        <div className="flex items-center gap-2">
          {/* Locked / Unlocked status only — never the token value. */}
          <span
            data-testid="admin-status"
            className={`rounded px-2 py-1 text-xs ${
              admin.status === "unlocked"
                ? "bg-green-100 text-green-800"
                : "bg-surface-100 text-surface-700"
            }`}
          >
            {admin.status === "unlocked" ? "Unlocked" : "Locked"}
          </span>
          {admin.status === "unlocked" ? (
            <button
              onClick={lock}
              className="rounded border border-surface-300 px-3 py-1.5 text-sm hover:bg-surface-100"
            >
              Lock
            </button>
          ) : (
            <button
              onClick={openAdminDialog}
              className="rounded border border-surface-300 px-3 py-1.5 text-sm hover:bg-surface-100"
            >
              Unlock
            </button>
          )}
          <button
            onClick={startCreate}
            className="rounded bg-surface-900 px-3 py-1.5 text-sm text-white hover:bg-surface-800"
          >
            New provider
          </button>
        </div>
      </div>

      <p className="text-xs text-surface-700">
        Provider API keys are encrypted at rest and never displayed. The browser sends
        the key only over HTTPS to the backend, which stores it encrypted. Only
        &ldquo;Configured&rdquo;/&ldquo;Not configured&rdquo; and a masked suffix are shown.
        Changes require administrator access (held in memory for this session only).
      </p>

      {loading ? (
        <LoadingView />
      ) : profiles.length === 0 ? (
        <EmptyState
          title="No AI provider profiles"
          hint="Add a provider profile and its API key to enable AI-assisted research."
        />
      ) : (
        <div className="overflow-x-auto rounded-lg border border-surface-200 bg-white">
          <table className="w-full text-sm">
            <thead className="bg-surface-100 text-left text-surface-700">
              <tr>
                <th className="px-3 py-2 font-medium">Name</th>
                <th className="px-3 py-2 font-medium">Adapter</th>
                <th className="px-3 py-2 font-medium">Model</th>
                <th className="px-3 py-2 font-medium">API key</th>
                <th className="px-3 py-2 font-medium">Enabled</th>
                <th className="px-3 py-2 font-medium">Active</th>
                <th className="px-3 py-2 font-medium">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-surface-200">
              {profiles.map((p) => (
                <tr key={p.id}>
                  <td className="px-3 py-2">{p.display_name}</td>
                  <td className="px-3 py-2 text-xs">{p.adapter_type}</td>
                  <td className="px-3 py-2 font-mono text-xs">{p.model_identifier ?? "—"}</td>
                  <td className="px-3 py-2 text-xs">
                    {p.secret_configured ? (
                      <span className="text-green-700">
                        Configured
                        {p.credential_masked_suffix ? (
                          <span className="ml-1 font-mono">{p.credential_masked_suffix}</span>
                        ) : null}
                      </span>
                    ) : (
                      <span className="text-surface-600">Not configured</span>
                    )}
                  </td>
                  <td className="px-3 py-2 text-xs">{p.enabled ? "yes" : "no"}</td>
                  <td className="px-3 py-2 text-xs">{p.active_for_new_runs ? "yes" : "no"}</td>
                  <td className="px-3 py-2">
                    <div className="flex flex-wrap gap-1">
                      {!p.active_for_new_runs && (
                        <button
                          onClick={() =>
                            setConfirmAction({ kind: "activate", id: p.id, name: p.display_name })
                          }
                          disabled={busy === p.id}
                          className="rounded border border-surface-300 px-1.5 py-0.5 text-xs hover:bg-surface-100 disabled:opacity-50"
                        >
                          Activate
                        </button>
                      )}
                      {p.enabled && (
                        <button
                          onClick={() =>
                            setConfirmAction({ kind: "disable", id: p.id, name: p.display_name })
                          }
                          disabled={busy === p.id}
                          className="rounded border border-surface-300 px-1.5 py-0.5 text-xs hover:bg-surface-100 disabled:opacity-50"
                        >
                          Disable
                        </button>
                      )}
                      <button
                        onClick={() => doTest(p.id)}
                        disabled={busy === p.id}
                        className="rounded border border-surface-300 px-1.5 py-0.5 text-xs hover:bg-surface-100 disabled:opacity-50"
                      >
                        Test
                      </button>
                      <button
                        onClick={() => startEdit(p)}
                        disabled={busy === p.id}
                        className="rounded border border-surface-300 px-1.5 py-0.5 text-xs hover:bg-surface-100 disabled:opacity-50"
                      >
                        Edit
                      </button>
                      <button
                        onClick={() =>
                          setConfirmAction({
                            kind: "rotate",
                            id: p.id,
                            name: p.display_name,
                            apiKey: "",
                          })
                        }
                        disabled={busy === p.id}
                        className="rounded border border-surface-300 px-1.5 py-0.5 text-xs hover:bg-surface-100 disabled:opacity-50"
                      >
                        Replace key
                      </button>
                      {p.secret_configured && (
                        <button
                          onClick={() =>
                            setConfirmAction({ kind: "remove", id: p.id, name: p.display_name })
                          }
                          disabled={busy === p.id}
                          className="rounded border border-red-200 px-1.5 py-0.5 text-xs text-red-700 hover:bg-red-50 disabled:opacity-50"
                        >
                          Remove key
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Provider form (create / edit). */}
      {showForm && (
        <form
          onSubmit={submit}
          noValidate
          className="grid gap-3 rounded-lg border border-surface-200 bg-white p-4 sm:grid-cols-2"
        >
          <h2 className="text-lg font-semibold sm:col-span-2">
            {editing ? `Edit ${editing.display_name}` : "New provider"}
          </h2>

          <Field
            label="Display name"
            value={form.display_name}
            onChange={(v) => setForm({ ...form, display_name: v })}
            error={fieldErrors.display_name}
            required
          />

          <label className="text-sm">
            <span className="mb-1 block font-medium">Adapter type</span>
            <select
              value={form.adapter_type}
              onChange={(e) => setForm({ ...form, adapter_type: e.target.value })}
              className="w-full rounded border border-surface-300 px-2 py-1"
            >
              <option value="openai_compatible">OpenAI-compatible</option>
              <option value="disabled">Disabled</option>
            </select>
          </label>

          <Field
            label="Base URL"
            value={form.base_url}
            onChange={(v) => setForm({ ...form, base_url: v })}
            error={fieldErrors.base_url}
            placeholder="https://provider.example.com/v1"
          />

          <Field
            label="Model identifier"
            value={form.model_identifier}
            onChange={(v) => setForm({ ...form, model_identifier: v })}
            error={fieldErrors.model_identifier}
          />

          {/* API key with visibility toggle (create mode only; blank keeps existing). */}
          <label className="text-sm">
            <span className="mb-1 block font-medium">
              Provider API key{" "}
              {editing ? (
                <span className="font-normal text-surface-600">
                  (leave blank to keep the existing key)
                </span>
              ) : null}
            </span>
            <span className="relative block">
              <input
                type={showApiKey ? "text" : "password"}
                value={form.api_key}
                onChange={(e) => setForm({ ...form, api_key: e.target.value })}
                autoComplete="off"
                className="w-full rounded border border-surface-300 px-2 py-1 pr-10 font-mono text-sm"
              />
              <button
                type="button"
                onClick={() => setShowApiKey((v) => !v)}
                aria-label={showApiKey ? "Hide API key" : "Show API key"}
                className="absolute right-1 top-1 rounded px-1.5 py-0.5 text-xs text-surface-600 hover:bg-surface-100"
              >
                {showApiKey ? "Hide" : "Show"}
              </button>
            </span>
            {fieldErrors.api_key ? (
              <span className="mt-1 block text-xs text-red-700">{fieldErrors.api_key}</span>
            ) : null}
          </label>

          <Field
            label="Timeout (seconds)"
            value={form.request_timeout_seconds}
            onChange={(v) => setForm({ ...form, request_timeout_seconds: v })}
            error={fieldErrors.request_timeout_seconds}
          />

          <Field
            label="Maximum output tokens"
            value={form.maximum_output_tokens}
            onChange={(v) => setForm({ ...form, maximum_output_tokens: v })}
            error={fieldErrors.maximum_output_tokens}
          />

          <Field
            label="Temperature"
            value={form.default_temperature}
            onChange={(v) => setForm({ ...form, default_temperature: v })}
            error={fieldErrors.default_temperature}
          />

          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={form.enabled}
              onChange={(e) => setForm({ ...form, enabled: e.target.checked })}
            />
            <span className="font-medium">Enabled</span>
          </label>

          <div className="sm:col-span-2">
            <button
              type="submit"
              disabled={busy === "create" || busy === "update"}
              className="rounded bg-surface-900 px-3 py-1.5 text-sm text-white disabled:opacity-50"
            >
              {busy === "create" || busy === "update"
                ? "Saving..."
                : editing
                  ? "Save changes"
                  : "Create provider"}
            </button>
            <button
              type="button"
              onClick={() => {
                setShowForm(false);
                setEditing(null);
                setForm((f) => ({ ...f, api_key: "" }));
              }}
              className="ml-2 rounded border border-surface-300 px-3 py-1.5 text-sm hover:bg-surface-100"
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      {/* Administrator Access dialog. */}
      {showAdminDialog && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="admin-dialog-title"
        >
          <div className="w-full max-w-md rounded-lg border border-surface-200 bg-white p-5 shadow-lg">
            <h2 id="admin-dialog-title" className="text-lg font-semibold">
              Administrator Access
            </h2>
            <p className="mt-2 text-sm text-surface-700">
              Enter the administrator token to make changes. It is kept in memory for
              this session only and is never saved to browser storage.
            </p>
            <input
              type="password"
              value={adminInput}
              onChange={(e) => setAdminInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") unlock();
              }}
              autoFocus
              aria-label="Administrator token"
              className="mt-3 w-full rounded border border-surface-300 px-2 py-1 font-mono text-sm"
            />
            {adminError ? (
              <p className="mt-2 text-sm text-red-700">{adminError}</p>
            ) : null}
            <div className="mt-4 flex justify-end gap-2">
              <button
                onClick={() => setShowAdminDialog(false)}
                className="rounded border border-surface-300 px-3 py-1.5 text-sm hover:bg-surface-100"
              >
                Cancel
              </button>
              <button
                onClick={unlock}
                disabled={unlocking}
                className="rounded bg-surface-900 px-3 py-1.5 text-sm text-white hover:bg-surface-800 disabled:opacity-50"
              >
                {unlocking ? "Validating..." : "Unlock"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Confirmation dialogs for privileged/destructive actions. */}
      {confirmAction?.kind === "activate" && (
        <ConfirmDialog
          open
          title="Activate provider?"
          message={`Make "${confirmAction.name}" the active provider for new research runs? Other providers will be deactivated.`}
          confirmLabel="Activate"
          onConfirm={() => doActivate(confirmAction.id)}
          onCancel={() => setConfirmAction(null)}
          busy={busy === confirmAction.id}
        />
      )}
      {confirmAction?.kind === "disable" && (
        <ConfirmDialog
          open
          title="Disable provider?"
          message={`Disable "${confirmAction.name}"? It will no longer be used for new research runs.`}
          confirmLabel="Disable"
          destructive
          onConfirm={() => doDisable(confirmAction.id)}
          onCancel={() => setConfirmAction(null)}
          busy={busy === confirmAction.id}
        />
      )}
      {confirmAction?.kind === "remove" && (
        <ConfirmDialog
          open
          title="Remove API key?"
          message={`Remove the stored API key for "${confirmAction.name}"? You will need to enter a new key before this provider can be used.`}
          confirmLabel="Remove key"
          destructive
          onConfirm={() => doRemove(confirmAction.id)}
          onCancel={() => setConfirmAction(null)}
          busy={busy === confirmAction.id}
        />
      )}
      {confirmAction?.kind === "rotate" && (
        <RotateKeyDialog
          name={confirmAction.name}
          busy={busy === confirmAction.id}
          onCancel={() => setConfirmAction(null)}
          onConfirm={(apiKey) => doRotate(confirmAction.id, apiKey)}
        />
      )}
    </div>
  );
}

function Field({
  label,
  value,
  onChange,
  error,
  placeholder,
  required,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  error?: string;
  placeholder?: string;
  required?: boolean;
}) {
  return (
    <label className="text-sm">
      <span className="mb-1 block font-medium">
        {label}
        {required ? <span aria-hidden="true"> *</span> : null}
      </span>
      <input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        aria-invalid={Boolean(error)}
        className="w-full rounded border border-surface-300 px-2 py-1"
      />
      {error ? <span className="mt-1 block text-xs text-red-700">{error}</span> : null}
    </label>
  );
}

function RotateKeyDialog({
  name,
  busy,
  onCancel,
  onConfirm,
}: {
  name: string;
  busy: boolean;
  onCancel: () => void;
  onConfirm: (apiKey: string) => void;
}) {
  const [apiKey, setApiKey] = useState("");
  const [show, setShow] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function submit() {
    if (!apiKey.trim()) {
      setError("Enter the new API key.");
      return;
    }
    onConfirm(apiKey.trim());
    setApiKey("");
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="rotate-title"
    >
      <div className="w-full max-w-md rounded-lg border border-surface-200 bg-white p-5 shadow-lg">
        <h2 id="rotate-title" className="text-lg font-semibold">
          Replace API key
        </h2>
        <p className="mt-2 text-sm text-surface-700">
          Enter a new API key for &ldquo;{name}&rdquo;. The current key will be replaced
          and stored encrypted.
        </p>
        <span className="relative mt-3 block">
          <input
            type={show ? "text" : "password"}
            value={apiKey}
            onChange={(e) => {
              setApiKey(e.target.value);
              setError(null);
            }}
            autoFocus
            aria-label="New API key"
            className="w-full rounded border border-surface-300 px-2 py-1 pr-16 font-mono text-sm"
          />
          <button
            type="button"
            onClick={() => setShow((v) => !v)}
            className="absolute right-1 top-1 rounded px-1.5 py-0.5 text-xs text-surface-600 hover:bg-surface-100"
          >
            {show ? "Hide" : "Show"}
          </button>
        </span>
        {error ? <p className="mt-2 text-sm text-red-700">{error}</p> : null}
        <div className="mt-4 flex justify-end gap-2">
          <button
            onClick={() => {
              setApiKey("");
              onCancel();
            }}
            disabled={busy}
            className="rounded border border-surface-300 px-3 py-1.5 text-sm hover:bg-surface-100 disabled:opacity-50"
          >
            Cancel
          </button>
          <button
            onClick={submit}
            disabled={busy}
            className="rounded bg-surface-900 px-3 py-1.5 text-sm text-white disabled:opacity-50"
          >
            {busy ? "Replacing..." : "Replace key"}
          </button>
        </div>
      </div>
    </div>
  );
}
