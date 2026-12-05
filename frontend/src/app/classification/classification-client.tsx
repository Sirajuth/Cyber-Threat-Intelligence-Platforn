"use client";

import { useCallback, useEffect, useState } from "react";
import { api3, type Classification } from "@/lib/api";
import { EmptyState, LoadingView } from "@/components/StateViews";

const PAGE_SIZE = 20;

const BAND_STYLES: Record<string, string> = {
  high: "bg-green-100 text-green-800",
  medium: "bg-yellow-100 text-yellow-800",
  low: "bg-orange-100 text-orange-800",
  insufficient: "bg-gray-100 text-gray-700",
};

const REVIEW_STYLES: Record<string, string> = {
  auto_accepted: "bg-blue-100 text-blue-800",
  pending_review: "bg-yellow-100 text-yellow-800",
  confirmed: "bg-green-100 text-green-800",
  rejected: "bg-red-100 text-red-800",
  superseded: "bg-gray-100 text-gray-700",
};

export function ClassificationClient() {
  const [items, setItems] = useState<Classification[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [evidence, setEvidence] = useState<Record<string, Classification>>({});

  const load = useCallback((currentOffset: number) => {
    setLoading(true);
    setError(null);
    api3
      .listClassifications(PAGE_SIZE, currentOffset)
      .then((p) => {
        setItems(p.items);
        setTotal(p.total);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load(offset);
  }, [load, offset]);

  async function act(id: string, action: () => Promise<unknown>, label: string) {
    setBusy(id);
    setError(null);
    try {
      await action();
      load(offset);
    } catch (e) {
      setError(e instanceof Error ? e.message : `${label} failed`);
    } finally {
      setBusy(null);
    }
  }

  async function toggleEvidence(id: string) {
    if (expanded === id) {
      setExpanded(null);
      return;
    }
    setExpanded(id);
    if (!evidence[id]) {
      try {
        const c = await api3.listArticleClassifications(id, true);
        setEvidence((prev) => ({ ...prev, [id]: c.items[0] }));
      } catch {
        /* evidence is optional */
      }
    }
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold tracking-tight">Classification Review</h1>

      {error && (
        <div className="rounded border border-red-200 bg-red-50 p-2 text-sm text-red-700">
          {error}
        </div>
      )}

      {loading ? (
        <LoadingView />
      ) : items.length === 0 ? (
        <EmptyState
          title="No classifications yet"
          hint="Process articles from the Intelligence Feed to generate deterministic classifications."
        />
      ) : (
        <>
          <div className="divide-y divide-surface-200 rounded-lg border border-surface-200 bg-white">
            {items.map((c) => (
              <div key={c.id} className="p-4">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium">{c.category}</span>
                  {c.is_primary && (
                    <span className="rounded bg-surface-900 px-1.5 py-0.5 text-xs text-white">
                      primary
                    </span>
                  )}
                  <span
                    className={`rounded px-1.5 py-0.5 text-xs ${
                      BAND_STYLES[c.confidence_band] ?? "bg-gray-100"
                    }`}
                  >
                    {c.confidence_band}
                  </span>
                  <span
                    className={`rounded px-1.5 py-0.5 text-xs ${
                      REVIEW_STYLES[c.review_state] ?? "bg-gray-100"
                    }`}
                  >
                    {c.review_state}
                  </span>
                  <span className="text-xs text-surface-700">
                    score {c.score} · ruleset v{c.rule_set_version} · rev {c.processing_revision}
                  </span>
                </div>

                <div className="mt-2 flex flex-wrap gap-1">
                  <button
                    disabled={busy === c.id}
                    onClick={() => act(c.id, () => api3.confirmClassification(c.id), "Confirm")}
                    className="rounded border border-surface-300 px-2 py-0.5 text-xs hover:bg-surface-100 disabled:opacity-50"
                  >
                    Confirm
                  </button>
                  <button
                    disabled={busy === c.id}
                    onClick={() => act(c.id, () => api3.rejectClassification(c.id), "Reject")}
                    className="rounded border border-surface-300 px-2 py-0.5 text-xs hover:bg-surface-100 disabled:opacity-50"
                  >
                    Reject
                  </button>
                  {!c.is_primary && (
                    <button
                      disabled={busy === c.id}
                      onClick={() => act(c.id, () => api3.setPrimary(c.id), "Set primary")}
                      className="rounded border border-surface-300 px-2 py-0.5 text-xs hover:bg-surface-100 disabled:opacity-50"
                    >
                      Set primary
                    </button>
                  )}
                  <button
                    onClick={() => toggleEvidence(c.id)}
                    className="rounded border border-surface-300 px-2 py-0.5 text-xs hover:bg-surface-100"
                  >
                    {expanded === c.id ? "Hide evidence" : "Evidence"}
                  </button>
                </div>

                {expanded === c.id && (
                  <div className="mt-2 rounded bg-surface-50 p-2 text-xs">
                    {(evidence[c.id]?.evidence ?? []).length === 0 ? (
                      <p className="text-surface-700">No evidence recorded.</p>
                    ) : (
                      <ul className="space-y-1">
                        {(evidence[c.id]?.evidence ?? []).map((e, idx) => (
                          <li key={idx}>
                            <span className="font-medium">{e.rule_id}</span> ·{" "}
                            {e.article_field} · w={e.weight_contribution}
                            {e.is_negative ? " · negative" : ""}
                            <span className="block truncate text-surface-700">
                              {e.text_span}
                            </span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}
              </div>
            ))}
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
    </div>
  );
}
