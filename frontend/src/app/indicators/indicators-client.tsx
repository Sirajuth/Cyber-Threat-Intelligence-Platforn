"use client";

import { useCallback, useEffect, useState } from "react";
import { api3, type Indicator } from "@/lib/api";
import { EmptyState, LoadingView } from "@/components/StateViews";

const PAGE_SIZE = 25;

const REVIEW_STYLES: Record<string, string> = {
  pending_review: "bg-yellow-100 text-yellow-800",
  confirmed: "bg-green-100 text-green-800",
  rejected: "bg-red-100 text-red-800",
};

export function IndicatorsClient() {
  const [items, setItems] = useState<Indicator[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [indicatorType, setIndicatorType] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback((currentOffset: number) => {
    setLoading(true);
    setError(null);
    api3
      .listIndicators(PAGE_SIZE, currentOffset, indicatorType || undefined)
      .then((p) => {
        setItems(p.items);
        setTotal(p.total);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"))
      .finally(() => setLoading(false));
  }, [indicatorType]);

  useEffect(() => {
    load(offset);
  }, [load, offset]);

  async function act(id: string, action: () => Promise<unknown>) {
    setBusy(id);
    setError(null);
    try {
      await action();
      load(offset);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Action failed");
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold tracking-tight">Indicator Repository</h1>
      <p className="text-sm text-surface-700">
        Candidates are normalized but not labeled malicious without evidence or review.
      </p>

      {error && (
        <div className="rounded border border-red-200 bg-red-50 p-2 text-sm text-red-700">
          {error}
        </div>
      )}

      <div className="flex gap-2">
        <select
          value={indicatorType}
          onChange={(e) => {
            setIndicatorType(e.target.value);
            setOffset(0);
          }}
          className="rounded border border-surface-300 px-2 py-1 text-sm"
        >
          <option value="">All types</option>
          <option value="ipv4">IPv4</option>
          <option value="domain">Domain</option>
          <option value="url">URL</option>
          <option value="email">Email</option>
          <option value="md5">MD5</option>
          <option value="sha1">SHA-1</option>
          <option value="sha256">SHA-256</option>
        </select>
      </div>

      {loading ? (
        <LoadingView />
      ) : items.length === 0 ? (
        <EmptyState
          title="No indicators yet"
          hint="Process articles to extract conservative indicator candidates."
        />
      ) : (
        <>
          <div className="overflow-x-auto rounded-lg border border-surface-200 bg-white">
            <table className="w-full text-sm">
              <thead className="bg-surface-100 text-left text-surface-700">
                <tr>
                  <th className="px-3 py-2 font-medium">Normalized value</th>
                  <th className="px-3 py-2 font-medium">Type</th>
                  <th className="px-3 py-2 font-medium">First seen</th>
                  <th className="px-3 py-2 font-medium">Last seen</th>
                  <th className="px-3 py-2 font-medium">Review</th>
                  <th className="px-3 py-2 font-medium">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-surface-200">
                {items.map((i) => (
                  <tr key={i.id}>
                    <td className="max-w-[16rem] truncate px-3 py-2 font-mono text-xs">
                      {i.normalized_value}
                    </td>
                    <td className="px-3 py-2">{i.indicator_type}</td>
                    <td className="px-3 py-2 text-xs">
                      {new Date(i.first_observed_at).toLocaleDateString()}
                    </td>
                    <td className="px-3 py-2 text-xs">
                      {new Date(i.last_observed_at).toLocaleDateString()}
                    </td>
                    <td className="px-3 py-2">
                      <span
                        className={`rounded px-1.5 py-0.5 text-xs ${
                          REVIEW_STYLES[i.review_state] ?? "bg-gray-100"
                        }`}
                      >
                        {i.review_state}
                      </span>
                    </td>
                    <td className="px-3 py-2">
                      <div className="flex gap-1">
                        <button
                          disabled={busy === i.id}
                          onClick={() => act(i.id, () => api3.confirmIndicator(i.id))}
                          className="rounded border border-surface-300 px-1.5 py-0.5 text-xs hover:bg-surface-100 disabled:opacity-50"
                        >
                          Confirm
                        </button>
                        <button
                          disabled={busy === i.id}
                          onClick={() => act(i.id, () => api3.rejectIndicator(i.id))}
                          className="rounded border border-surface-300 px-1.5 py-0.5 text-xs hover:bg-surface-100 disabled:opacity-50"
                        >
                          Reject
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex items-center justify-between text-sm">
            <span className="text-surface-700">Total {total}</span>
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
    </div>
  );
}
