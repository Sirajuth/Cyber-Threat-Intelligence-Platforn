"use client";

import { useCallback, useEffect, useState } from "react";
import {
  api4,
  type Advisory,
  type AdvisorySyncRun,
} from "@/lib/api";
import { EmptyState, LoadingView } from "@/components/StateViews";

const PAGE_SIZE = 20;

const REVIEW_STYLES: Record<string, string> = {
  pending_review: "bg-yellow-100 text-yellow-800",
  auto_accepted: "bg-blue-100 text-blue-800",
  confirmed: "bg-green-100 text-green-800",
  rejected: "bg-red-100 text-red-800",
  superseded: "bg-gray-100 text-gray-700",
};

const SYNC_STATUS_STYLES: Record<string, string> = {
  pending: "bg-yellow-100 text-yellow-800",
  running: "bg-blue-100 text-blue-800",
  completed: "bg-green-100 text-green-800",
  failed: "bg-red-100 text-red-800",
  cancelled: "bg-gray-100 text-gray-700",
};

export function AdvisoriesClient() {
  const [items, setItems] = useState<Advisory[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const [showEntry, setShowEntry] = useState(false);
  const [form, setForm] = useState({
    publisher: "",
    advisory_id: "",
    title: "",
    summary: "",
    cve_ids: "",
  });

  const [syncRuns, setSyncRuns] = useState<AdvisorySyncRun[]>([]);
  const [nvdStart, setNvdStart] = useState("");
  const [nvdEnd, setNvdEnd] = useState("");

  const load = useCallback((currentOffset: number) => {
    setLoading(true);
    setError(null);
    Promise.all([
      api4.listAdvisories(PAGE_SIZE, currentOffset),
      api4.listSyncRuns(10, 0),
    ])
      .then(([p, runs]) => {
        setItems(p.items);
        setTotal(p.total);
        setSyncRuns(runs.items);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load(offset);
  }, [load, offset]);

  async function handleEntry(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    setBusy("entry");
    try {
      const cves = form.cve_ids
        .split(/[,\s]+/)
        .map((c) => c.trim().toUpperCase())
        .filter((c) => c.startsWith("CVE-"));
      const res = await api4.manualAdvisoryEntry({
        publisher: form.publisher,
        advisory_id: form.advisory_id,
        title: form.title,
        summary: form.summary || undefined,
        cve_ids: cves,
      });
      setSuccess(`Advisory created: ${res.advisory_id}`);
      setForm({ publisher: "", advisory_id: "", title: "", summary: "", cve_ids: "" });
      setShowEntry(false);
      load(0);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Entry failed");
    } finally {
      setBusy(null);
    }
  }

  async function triggerKev() {
    setError(null);
    setSuccess(null);
    setBusy("kev");
    try {
      const res = await api4.triggerKevSync();
      setSuccess(`KEV sync queued (${res.run_id.slice(0, 8)}…)`);
      setTimeout(() => load(0), 1500);
    } catch (err) {
      setError(err instanceof Error ? err.message : "KEV trigger failed");
    } finally {
      setBusy(null);
    }
  }

  async function triggerNvd() {
    setError(null);
    setSuccess(null);
    if (!nvdStart || !nvdEnd) {
      setError("Select both NVD window dates");
      return;
    }
    setBusy("nvd");
    try {
      const res = await api4.triggerNvdSync(
        new Date(nvdStart).toISOString(),
        new Date(nvdEnd).toISOString(),
      );
      setSuccess(`NVD sync queued (${res.run_id.slice(0, 8)}…)`);
      setTimeout(() => load(0), 1500);
    } catch (err) {
      setError(err instanceof Error ? err.message : "NVD trigger failed");
    } finally {
      setBusy(null);
    }
  }

  async function confirm(id: string) {
    setBusy(id);
    try {
      await api4.confirmAdvisory(id);
      load(offset);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Confirm failed");
    } finally {
      setBusy(null);
    }
  }

  async function reject(id: string) {
    setBusy(id);
    try {
      await api4.rejectAdvisory(id);
      load(offset);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reject failed");
    } finally {
      setBusy(null);
    }
  }

  async function retryRun(id: string) {
    setBusy(id);
    try {
      await api4.retrySyncRun(id);
      load(offset);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Retry failed");
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-semibold tracking-tight">Security Advisories</h1>
        <button
          onClick={() => setShowEntry((v) => !v)}
          className="rounded bg-surface-900 px-3 py-1.5 text-sm text-white hover:bg-surface-800"
        >
          {showEntry ? "Cancel" : "Manual entry"}
        </button>
      </div>

      {error && (
        <div className="rounded border border-red-200 bg-red-50 p-2 text-sm text-red-700">
          {error}
        </div>
      )}
      {success && (
        <div className="rounded border border-green-200 bg-green-50 p-2 text-sm text-green-800">
          {success}
        </div>
      )}

      {showEntry && (
        <form
          onSubmit={handleEntry}
          className="grid gap-3 rounded-lg border border-surface-200 bg-white p-4 sm:grid-cols-2"
        >
          <label className="text-sm">
            <span className="mb-1 block font-medium">Publisher</span>
            <input required value={form.publisher} onChange={(e) => setForm({ ...form, publisher: e.target.value })} className="w-full rounded border border-surface-300 px-2 py-1" />
          </label>
          <label className="text-sm">
            <span className="mb-1 block font-medium">Advisory ID</span>
            <input required value={form.advisory_id} onChange={(e) => setForm({ ...form, advisory_id: e.target.value })} className="w-full rounded border border-surface-300 px-2 py-1" />
          </label>
          <label className="text-sm sm:col-span-2">
            <span className="mb-1 block font-medium">Title</span>
            <input required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} className="w-full rounded border border-surface-300 px-2 py-1" />
          </label>
          <label className="text-sm sm:col-span-2">
            <span className="mb-1 block font-medium">Summary</span>
            <textarea rows={3} value={form.summary} onChange={(e) => setForm({ ...form, summary: e.target.value })} className="w-full rounded border border-surface-300 px-2 py-1" />
          </label>
          <label className="text-sm sm:col-span-2">
            <span className="mb-1 block font-medium">CVE IDs (comma/space separated)</span>
            <input value={form.cve_ids} onChange={(e) => setForm({ ...form, cve_ids: e.target.value })} className="w-full rounded border border-surface-300 px-2 py-1 font-mono text-sm" />
          </label>
          <div className="sm:col-span-2">
            <button type="submit" disabled={busy === "entry"} className="rounded bg-surface-900 px-3 py-1.5 text-sm text-white disabled:opacity-50">
              {busy === "entry" ? "Saving..." : "Create advisory"}
            </button>
          </div>
        </form>
      )}

      {/* Synchronization activity */}
      <div className="rounded-lg border border-surface-200 bg-white p-4">
        <h2 className="font-medium">Synchronization</h2>
        <div className="mt-3 flex flex-wrap items-end gap-2">
          <button
            onClick={triggerKev}
            disabled={busy === "kev"}
            className="rounded bg-surface-900 px-3 py-1.5 text-sm text-white disabled:opacity-50"
          >
            {busy === "kev" ? "Triggering..." : "Sync CISA KEV"}
          </button>
          <div className="flex items-end gap-2">
            <label className="text-xs">
              <span className="mb-0.5 block text-surface-700">NVD start</span>
              <input type="date" value={nvdStart} onChange={(e) => setNvdStart(e.target.value)} className="rounded border border-surface-300 px-2 py-1 text-sm" />
            </label>
            <label className="text-xs">
              <span className="mb-0.5 block text-surface-700">NVD end</span>
              <input type="date" value={nvdEnd} onChange={(e) => setNvdEnd(e.target.value)} className="rounded border border-surface-300 px-2 py-1 text-sm" />
            </label>
            <button onClick={triggerNvd} disabled={busy === "nvd"} className="rounded border border-surface-300 px-3 py-1 text-sm hover:bg-surface-100 disabled:opacity-50">
              {busy === "nvd" ? "Triggering..." : "Sync NVD window"}
            </button>
          </div>
        </div>

        {syncRuns.length > 0 && (
          <table className="mt-3 w-full text-sm">
            <thead className="bg-surface-100 text-left text-surface-700">
              <tr>
                <th className="px-2 py-1 font-medium">Connector</th>
                <th className="px-2 py-1 font-medium">State</th>
                <th className="px-2 py-1 font-medium">Seen</th>
                <th className="px-2 py-1 font-medium">New</th>
                <th className="px-2 py-1 font-medium">Failed</th>
                <th className="px-2 py-1 font-medium">Error</th>
                <th className="px-2 py-1 font-medium">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-surface-200">
              {syncRuns.map((r) => (
                <tr key={r.id}>
                  <td className="px-2 py-1">{r.kind}</td>
                  <td className="px-2 py-1">
                    <span className={`rounded px-1.5 py-0.5 text-xs ${SYNC_STATUS_STYLES[r.status] ?? "bg-gray-100"}`}>
                      {r.status}
                    </span>
                  </td>
                  <td className="px-2 py-1">{r.items_seen}</td>
                  <td className="px-2 py-1">{r.items_created}</td>
                  <td className="px-2 py-1">{r.items_failed}</td>
                  <td className="max-w-[10rem] truncate px-2 py-1" title={r.error_summary ?? ""}>
                    {r.error_code ?? "—"}
                  </td>
                  <td className="px-2 py-1">
                    {r.status === "failed" && (
                      <button onClick={() => retryRun(r.id)} disabled={busy === r.id} className="rounded border border-surface-300 px-1.5 py-0.5 text-xs hover:bg-surface-100 disabled:opacity-50">
                        Retry
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {loading ? (
        <LoadingView />
      ) : items.length === 0 ? (
        <EmptyState
          title="No advisories yet"
          hint="Trigger a CISA KEV or NVD sync, submit a URL, or use manual entry."
        />
      ) : (
        <>
          <div className="overflow-x-auto rounded-lg border border-surface-200 bg-white">
            <table className="w-full text-sm">
              <thead className="bg-surface-100 text-left text-surface-700">
                <tr>
                  <th className="px-3 py-2 font-medium">Publisher</th>
                  <th className="px-3 py-2 font-medium">Advisory ID</th>
                  <th className="px-3 py-2 font-medium">Title</th>
                  <th className="px-3 py-2 font-medium">Status</th>
                  <th className="px-3 py-2 font-medium">Review</th>
                  <th className="px-3 py-2 font-medium">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-surface-200">
                {items.map((a) => (
                  <tr key={a.id}>
                    <td className="px-3 py-2">{a.publisher}</td>
                    <td className="px-3 py-2 font-mono text-xs">{a.advisory_id}</td>
                    <td className="max-w-[16rem] truncate px-3 py-2">{a.title}</td>
                    <td className="px-3 py-2">{a.status}</td>
                    <td className="px-3 py-2">
                      <span className={`rounded px-1.5 py-0.5 text-xs ${REVIEW_STYLES[a.review_state] ?? "bg-gray-100"}`}>
                        {a.review_state}
                      </span>
                    </td>
                    <td className="px-3 py-2">
                      <div className="flex gap-1">
                        {a.review_state !== "confirmed" && (
                          <button onClick={() => confirm(a.id)} disabled={busy === a.id} className="rounded border border-surface-300 px-1.5 py-0.5 text-xs hover:bg-surface-100 disabled:opacity-50">
                            Confirm
                          </button>
                        )}
                        {a.review_state !== "rejected" && (
                          <button onClick={() => reject(a.id)} disabled={busy === a.id} className="rounded border border-surface-300 px-1.5 py-0.5 text-xs hover:bg-surface-100 disabled:opacity-50">
                            Reject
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
              <button disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))} className="rounded border border-surface-300 px-2 py-1 disabled:opacity-50">
                Previous
              </button>
              <button disabled={offset + PAGE_SIZE >= total} onClick={() => setOffset(offset + PAGE_SIZE)} className="rounded border border-surface-300 px-2 py-1 disabled:opacity-50">
                Next
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
