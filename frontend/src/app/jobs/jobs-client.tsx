"use client";

import { useCallback, useEffect, useState } from "react";
import { api, type CollectionAttempt, type CollectionRun } from "@/lib/api";
import { EmptyState, ErrorState, LoadingView } from "@/components/StateViews";

const PAGE_SIZE = 20;

const STATUS_STYLES: Record<string, string> = {
  pending: "bg-gray-100 text-gray-700",
  running: "bg-blue-100 text-blue-800",
  completed: "bg-green-100 text-green-800",
  failed: "bg-red-100 text-red-800",
  cancelled: "bg-yellow-100 text-yellow-800",
};

function formatDate(value: string | null): string {
  if (!value) return "—";
  return new Date(value).toLocaleString();
}

export function JobsClient() {
  const [runs, setRuns] = useState<CollectionRun[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [selected, setSelected] = useState<CollectionRun | null>(null);
  const [attempts, setAttempts] = useState<CollectionAttempt[]>([]);

  const load = useCallback((currentOffset: number) => {
    setLoading(true);
    setError(null);
    api
      .listRuns(PAGE_SIZE, currentOffset)
      .then((p) => {
        setRuns(p.items);
        setTotal(p.total);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load(offset);
  }, [load, offset]);

  async function openRun(run: CollectionRun) {
    setSelected(run);
    setAttempts([]);
    try {
      const res = await api.listRunAttempts(run.id);
      setAttempts(res.items);
    } catch {
      setAttempts([]);
    }
  }

  async function retry(run: CollectionRun) {
    setBusy(run.id);
    setActionError(null);
    setSuccess(null);
    try {
      const res = await api.retryRun(run.id);
      setSuccess(`Retry queued (run ${res.run_id.slice(0, 8)}…)`);
      load(offset);
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Retry failed");
    } finally {
      setBusy(null);
    }
  }

  async function cancel(run: CollectionRun) {
    setBusy(run.id);
    setActionError(null);
    setSuccess(null);
    try {
      await api.cancelRun(run.id);
      setSuccess("Run cancelled");
      load(offset);
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Cancel failed");
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold tracking-tight">Jobs and Activity</h1>

      {success && (
        <div className="rounded border border-green-200 bg-green-50 p-2 text-sm text-green-800">
          {success}
        </div>
      )}
      {actionError && (
        <div className="rounded border border-red-200 bg-red-50 p-2 text-sm text-red-700">
          {actionError}
        </div>
      )}

      {loading ? (
        <LoadingView />
      ) : error ? (
        <ErrorState message={error} />
      ) : runs.length === 0 ? (
        <EmptyState
          title="No collection runs yet"
          hint="Trigger collection from the Sources page or wait for scheduled runs."
        />
      ) : (
        <>
          <div className="overflow-x-auto rounded-lg border border-surface-200 bg-white">
            <table className="w-full text-sm">
              <thead className="bg-surface-100 text-left text-surface-700">
                <tr>
                  <th className="px-3 py-2 font-medium">Trigger</th>
                  <th className="px-3 py-2 font-medium">Status</th>
                  <th className="px-3 py-2 font-medium">Started</th>
                  <th className="px-3 py-2 font-medium">Completed</th>
                  <th className="px-3 py-2 font-medium">New</th>
                  <th className="px-3 py-2 font-medium">Updated</th>
                  <th className="px-3 py-2 font-medium">Dups</th>
                  <th className="px-3 py-2 font-medium">Failed</th>
                  <th className="px-3 py-2 font-medium">Error</th>
                  <th className="px-3 py-2 font-medium">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-surface-200">
                {runs.map((r) => (
                  <tr key={r.id}>
                    <td className="px-3 py-2 capitalize">{r.trigger}</td>
                    <td className="px-3 py-2">
                      <span
                        className={`rounded px-1.5 py-0.5 text-xs ${
                          STATUS_STYLES[r.status] ?? "bg-gray-100"
                        }`}
                      >
                        {r.status}
                      </span>
                    </td>
                    <td className="px-3 py-2">{formatDate(r.started_at)}</td>
                    <td className="px-3 py-2">{formatDate(r.completed_at)}</td>
                    <td className="px-3 py-2">{r.items_created}</td>
                    <td className="px-3 py-2">{r.items_updated}</td>
                    <td className="px-3 py-2">{r.exact_duplicates}</td>
                    <td className="px-3 py-2">{r.items_failed}</td>
                    <td className="max-w-[10rem] truncate px-3 py-2" title={r.error_message ?? ""}>
                      {r.error_code ?? "—"}
                    </td>
                    <td className="px-3 py-2">
                      <div className="flex flex-wrap gap-1">
                        <button
                          onClick={() => openRun(r)}
                          className="rounded border border-surface-300 px-1.5 py-0.5 text-xs hover:bg-surface-100"
                        >
                          Attempts
                        </button>
                        {r.status === "failed" && (
                          <button
                            disabled={busy === r.id}
                            onClick={() => retry(r)}
                            className="rounded border border-surface-300 px-1.5 py-0.5 text-xs hover:bg-surface-100 disabled:opacity-50"
                          >
                            Retry
                          </button>
                        )}
                        {(r.status === "pending" || r.status === "running") && (
                          <button
                            disabled={busy === r.id}
                            onClick={() => cancel(r)}
                            className="rounded border border-surface-300 px-1.5 py-0.5 text-xs hover:bg-surface-100 disabled:opacity-50"
                          >
                            Cancel
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex items-center justify-between text-sm">
            <span className="text-surface-700">
              Showing {offset + 1}–{Math.min(offset + PAGE_SIZE, total)} of {total}
            </span>
            <div className="flex gap-2">
              <button
                disabled={offset === 0}
                onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                className="rounded border border-surface-300 px-2 py-1 disabled:opacity-50"
              >
                Previous
              </button>
              <button
                disabled={offset + PAGE_SIZE >= total}
                onClick={() => setOffset(offset + PAGE_SIZE)}
                className="rounded border border-surface-300 px-2 py-1 disabled:opacity-50"
              >
                Next
              </button>
            </div>
          </div>
        </>
      )}

      {selected && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="max-h-[80vh] w-full max-w-2xl overflow-y-auto rounded-lg bg-white p-6">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-lg font-semibold">Attempt history</h2>
              <button
                onClick={() => setSelected(null)}
                className="rounded border border-surface-300 px-2 py-0.5 text-sm"
              >
                Close
              </button>
            </div>
            {attempts.length === 0 ? (
              <p className="text-sm text-surface-700">No attempts recorded.</p>
            ) : (
              <ul className="space-y-2 text-sm">
                {attempts.map((a) => (
                  <li key={a.id} className="rounded border border-surface-200 p-3">
                    <div className="flex items-center justify-between">
                      <span className="font-medium">Attempt #{a.attempt_number}</span>
                      <span className="rounded bg-surface-100 px-1.5 py-0.5 text-xs">
                        {a.status}
                      </span>
                    </div>
                    <p className="mt-1 text-surface-700">
                      HTTP {a.http_status ?? "—"} · {a.content_type ?? "—"} ·{" "}
                      {a.response_size_bytes ?? 0} B · {a.duration_ms ?? 0} ms ·{" "}
                      {a.redirect_count} redirects
                    </p>
                    {a.error_code && (
                      <p className="mt-1 text-red-700">
                        {a.error_code}: {a.error_message}
                        {a.retryable ? " (retryable)" : ""}
                      </p>
                    )}
                    <p className="mt-1 text-xs text-surface-700">
                      {formatDate(a.started_at)} → {formatDate(a.completed_at)}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
