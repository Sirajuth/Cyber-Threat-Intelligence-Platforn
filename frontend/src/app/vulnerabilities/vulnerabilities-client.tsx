"use client";

import { useCallback, useEffect, useState } from "react";
import {
  api4,
  type AffectedProduct,
  type CvssRecord,
  type KevEntry,
  type VulnEvidence,
  type Vulnerability,
} from "@/lib/api";
import { EmptyState, LoadingView } from "@/components/StateViews";

const PAGE_SIZE = 20;

const SEVERITY_STYLES: Record<string, string> = {
  critical: "bg-red-100 text-red-800",
  high: "bg-orange-100 text-orange-800",
  medium: "bg-yellow-100 text-yellow-800",
  low: "bg-green-100 text-green-800",
};

const KEV_STYLES: Record<string, string> = {
  active_exploitation: "bg-red-100 text-red-800",
  reported_exploitation: "bg-orange-100 text-orange-800",
  poc_available: "bg-yellow-100 text-yellow-800",
  unknown: "bg-gray-100 text-gray-700",
  none_reported: "bg-gray-100 text-gray-700",
};

function formatDate(value: string | null): string {
  if (!value) return "—";
  return new Date(value).toLocaleDateString();
}

export function VulnerabilitiesClient() {
  const [items, setItems] = useState<Vulnerability[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [cve, setCve] = useState("");
  const [severity, setSeverity] = useState("");
  const [sort, setSort] = useState("published_at");
  const [order, setOrder] = useState<"asc" | "desc">("desc");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<Vulnerability | null>(null);
  const [cvss, setCvss] = useState<CvssRecord[]>([]);
  const [affected, setAffected] = useState<AffectedProduct[]>([]);
  const [evidence, setEvidence] = useState<VulnEvidence[]>([]);
  const [kev, setKev] = useState<KevEntry | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const load = useCallback((currentOffset: number) => {
    setLoading(true);
    setError(null);
    const filters: Record<string, string> = {};
    if (cve.trim()) filters.cve = cve.trim().toUpperCase();
    if (severity) filters.severity = severity;
    filters.sort = sort;
    filters.order = order;
    api4
      .listVulnerabilities(PAGE_SIZE, currentOffset, filters)
      .then((p) => {
        setItems(p.items);
        setTotal(p.total);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"))
      .finally(() => setLoading(false));
  }, [cve, severity, sort, order]);

  useEffect(() => {
    load(offset);
  }, [load, offset]);

  async function openDetail(v: Vulnerability) {
    setSelected(v);
    setDetailLoading(true);
    setCvss([]);
    setAffected([]);
    setEvidence([]);
    setKev(null);
    try {
      const [c, a, e, k] = await Promise.all([
        api4.listVulnCvss(v.id),
        api4.listVulnAffected(v.id),
        api4.listVulnEvidence(v.id),
        api4.getVulnKev(v.id),
      ]);
      setCvss(c.items);
      setAffected(a.items);
      setEvidence(e.items);
      setKev(k);
    } catch {
      /* detail sections best-effort */
    } finally {
      setDetailLoading(false);
    }
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold tracking-tight">Vulnerability Intelligence</h1>

      {error && (
        <div className="rounded border border-red-200 bg-red-50 p-2 text-sm text-red-700">
          {error}
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        <input
          placeholder="Search CVE (e.g. CVE-2024-1234)"
          value={cve}
          onChange={(e) => {
            setCve(e.target.value);
            setOffset(0);
          }}
          className="flex-1 rounded border border-surface-300 px-2 py-1 text-sm"
        />
        <select
          value={severity}
          onChange={(e) => {
            setSeverity(e.target.value);
            setOffset(0);
          }}
          className="rounded border border-surface-300 px-2 py-1 text-sm"
        >
          <option value="">All severities</option>
          <option value="critical">Critical</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </select>
        <select
          value={`${sort}:${order}`}
          onChange={(e) => {
            const [s, o] = e.target.value.split(":");
            setSort(s);
            setOrder(o as "asc" | "desc");
            setOffset(0);
          }}
          className="rounded border border-surface-300 px-2 py-1 text-sm"
        >
          <option value="published_at:desc">Newest published</option>
          <option value="published_at:asc">Oldest published</option>
          <option value="default_cvss_v3_score:desc">Highest CVSS</option>
          <option value="cve_id:asc">CVE (A-Z)</option>
        </select>
      </div>

      {loading ? (
        <LoadingView />
      ) : items.length === 0 ? (
        <EmptyState
          title="No vulnerabilities yet"
          hint="Run the CISA KEV or NVD synchronization to populate this list."
        />
      ) : (
        <>
          <div className="overflow-x-auto rounded-lg border border-surface-200 bg-white">
            <table className="w-full text-sm">
              <thead className="bg-surface-100 text-left text-surface-700">
                <tr>
                  <th className="px-3 py-2 font-medium">CVE</th>
                  <th className="px-3 py-2 font-medium">Severity</th>
                  <th className="px-3 py-2 font-medium">CVSS</th>
                  <th className="px-3 py-2 font-medium">Exploitation</th>
                  <th className="px-3 py-2 font-medium">Published</th>
                  <th className="px-3 py-2 font-medium">Modified</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-surface-200">
                {items.map((v) => (
                  <tr
                    key={v.id}
                    onClick={() => openDetail(v)}
                    className="cursor-pointer hover:bg-surface-50"
                  >
                    <td className="px-3 py-2 font-mono text-xs font-medium">{v.cve_id}</td>
                    <td className="px-3 py-2">
                      <span
                        className={`rounded px-1.5 py-0.5 text-xs ${
                          SEVERITY_STYLES[v.default_severity ?? ""] ?? "bg-gray-100 text-gray-700"
                        }`}
                      >
                        {v.default_severity ?? "unknown"}
                      </span>
                    </td>
                    <td className="px-3 py-2">{v.default_cvss_v3_score ?? "—"}</td>
                    <td className="px-3 py-2">
                      <span
                        className={`rounded px-1.5 py-0.5 text-xs ${
                          KEV_STYLES[v.default_exploitation_state ?? "unknown"] ?? "bg-gray-100"
                        }`}
                      >
                        {v.default_exploitation_state ?? "unknown"}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-xs">{formatDate(v.published_at)}</td>
                    <td className="px-3 py-2 text-xs">{formatDate(v.last_modified_at)}</td>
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
          <div className="max-h-[85vh] w-full max-w-3xl overflow-y-auto rounded-lg bg-white p-6">
            <div className="mb-3 flex items-start justify-between gap-3">
              <div>
                <h2 className="font-mono text-lg font-semibold">{selected.cve_id}</h2>
                <p className="text-sm text-surface-700">
                  Severity: {selected.default_severity ?? "unknown"} · CVSS{" "}
                  {selected.default_cvss_v3_score ?? "—"}
                </p>
              </div>
              <button
                onClick={() => setSelected(null)}
                className="rounded border border-surface-300 px-2 py-0.5 text-sm"
              >
                Close
              </button>
            </div>

            {detailLoading ? (
              <LoadingView label="Loading detail..." />
            ) : (
              <div className="space-y-4 text-sm">
                {selected.description && (
                  <p className="rounded bg-surface-50 p-3">{selected.description}</p>
                )}

                {kev?.kev_listed && (
                  <div className="rounded border border-red-200 bg-red-50 p-3">
                    <p className="font-semibold text-red-800">CISA KEV listed</p>
                    {kev.required_action && (
                      <p className="mt-1 text-red-700">Required action: {kev.required_action}</p>
                    )}
                    {kev.due_date && (
                      <p className="text-xs text-red-700">Due: {kev.due_date}</p>
                    )}
                    {kev.known_ransomware_use && (
                      <p className="text-xs text-red-700">
                        Ransomware use: {kev.known_ransomware_use}
                      </p>
                    )}
                  </div>
                )}

                <div>
                  <p className="font-medium">CVSS records (all sources/versions)</p>
                  {cvss.length === 0 ? (
                    <p className="text-surface-700">None recorded.</p>
                  ) : (
                    <ul className="mt-1 space-y-1">
                      {cvss.map((c) => (
                        <li key={c.id} className="rounded border border-surface-200 p-2">
                          v{c.cvss_version} · score {c.score} · {c.severity ?? "—"} ·{" "}
                          <span className="text-surface-700">{c.source_type}</span>
                          {c.vector_string && (
                            <span className="block truncate font-mono text-xs text-surface-700">
                              {c.vector_string}
                            </span>
                          )}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div>
                  <p className="font-medium">Affected products</p>
                  {affected.length === 0 ? (
                    <p className="text-surface-700">None recorded.</p>
                  ) : (
                    <ul className="mt-1 space-y-1">
                      {affected.map((a) => (
                        <li key={a.id} className="rounded border border-surface-200 p-2">
                          <span className="font-medium">{a.product}</span>
                          {a.vendor && <span className="text-surface-700"> ({a.vendor})</span>}
                          {a.affected_version_expression && (
                            <span className="block truncate text-xs text-surface-700">
                              affected: {a.affected_version_expression}
                            </span>
                          )}
                          {a.fixed_version_expression && (
                            <span className="block truncate text-xs text-surface-700">
                              fixed: {a.fixed_version_expression}
                            </span>
                          )}
                          {a.cpe_expression && (
                            <span className="block truncate font-mono text-xs text-surface-700">
                              {a.cpe_expression}
                            </span>
                          )}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div>
                  <p className="font-medium">Source evidence</p>
                  {evidence.length === 0 ? (
                    <p className="text-surface-700">None.</p>
                  ) : (
                    <ul className="mt-1 space-y-1">
                      {evidence.map((e) => (
                        <li key={e.id} className="rounded border border-surface-200 p-2">
                          <span className="font-medium">{e.source_type}</span> ·{" "}
                          {e.exploitation_state ?? "—"} · {e.severity ?? "—"}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
