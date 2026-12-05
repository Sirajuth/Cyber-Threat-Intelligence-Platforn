"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { api, api6, type Report, type ReportTemplate } from "@/lib/api";
import { EmptyState, ErrorState, LoadingView } from "@/components/StateViews";

const REPORT_TYPES = [
  "daily_cti_brief",
  "internal_research_note",
  "weekly_cti_report",
  "master_cti_report",
  "malware_analysis",
  "apt_intelligence",
  "threat_actor_profile",
  "cyber_campaign_analysis",
  "cybersecurity_incident_report",
  "security_advisory_report",
  "vulnerability_intelligence_report",
  "ai_driven_threat_research",
];

type SortKey = "created_at" | "title" | "report_type" | "status";

export function ReportsClient() {
  const [reports, setReports] = useState<Report[]>([]);
  const [templates, setTemplates] = useState<ReportTemplate[]>([]);
  const [tasks, setTasks] = useState<{ id: string; topic: string; status: string; language: string }[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  // Search / filter / sort / pagination (§39).
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [approvalFilter, setApprovalFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [sortKey, setSortKey] = useState<SortKey>("created_at");
  const [sortAsc, setSortAsc] = useState(false);
  const [page, setPage] = useState(0);
  const pageSize = 10;

  // Generate form (§39 Create Report).
  const [showGenerate, setShowGenerate] = useState(false);
  const [gTemplate, setGTemplate] = useState("");
  const [gType, setGType] = useState("daily_cti_brief");
  const [gLang, setGLang] = useState("en");
  const [gTask, setGTask] = useState("");
  const [gTitle, setGTitle] = useState("");
  const [gMarking, setGMarking] = useState("");

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    Promise.all([
      api6.listReports(100, 0),
      api6.listTemplates({ limit: 200 }).catch(() => null),
      api.listResearch(50, 0).catch(() => null),
    ])
      .then(([rep, tpl, tsk]) => {
        setReports(rep.items);
        if (tpl) setTemplates(tpl.items);
        if (tsk) {
          setTasks(
            tsk.items.map((t) => ({
              id: t.id,
              topic: t.topic,
              status: t.status,
              language: t.language,
            })),
          );
        }
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load reports"))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const filtered = useMemo(() => {
    let rows = [...reports];
    if (search.trim()) {
      const q = search.toLowerCase();
      rows = rows.filter(
        (r) =>
          r.title.toLowerCase().includes(q) ||
          (r.human_document_id ?? "").toLowerCase().includes(q) ||
          r.report_type.toLowerCase().includes(q),
      );
    }
    if (statusFilter) rows = rows.filter((r) => r.status === statusFilter);
    if (approvalFilter) rows = rows.filter((r) => r.approval_status === approvalFilter);
    if (typeFilter) rows = rows.filter((r) => r.report_type === typeFilter);
    rows.sort((a, b) => {
      const av = String(a[sortKey] ?? "");
      const bv = String(b[sortKey] ?? "");
      const cmp = sortKey === "created_at" ? av.localeCompare(bv) : av.localeCompare(bv);
      return sortAsc ? cmp : -cmp;
    });
    return rows;
  }, [reports, search, statusFilter, approvalFilter, typeFilter, sortKey, sortAsc]);

  const paged = filtered.slice(page * pageSize, page * pageSize + pageSize);
  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));

  async function generate() {
    setBusy("generate");
    setError(null);
    setSuccess(null);
    try {
      const res = await api6.generateReport({
        template_id: gTemplate,
        report_type: gType,
        title: gTitle.trim() || `${gType} report`,
        language: gLang,
        research_task_id: gTask || null,
        classification_marking: gMarking || undefined,
      });
      setSuccess(`Report queued (${res.human_document_id ?? res.id}) — status ${res.status}`);
      setShowGenerate(false);
      setGTitle("");
      setGMarking("");
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Generation failed");
    } finally {
      setBusy(null);
    }
  }

  async function retry(id: string) {
    setBusy(id);
    setError(null);
    try {
      await api6.retryReport(id);
      setSuccess("Retry queued");
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Retry failed");
    } finally {
      setBusy(null);
    }
  }

  const eligibleTasks = tasks.filter((t) => t.status === "awaiting_review" || t.status === "completed");

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-semibold tracking-tight">Reports</h1>
        <button
          onClick={() => setShowGenerate((v) => !v)}
          className="rounded bg-surface-900 px-3 py-1 text-sm text-white"
        >
          {showGenerate ? "Cancel" : "Generate Report"}
        </button>
      </div>

      {error && <ErrorState message={error} />}
      {success && (
        <div className="rounded border border-green-200 bg-green-50 p-2 text-sm text-green-800">{success}</div>
      )}

      {showGenerate && (
        <div className="grid gap-3 rounded-lg border border-surface-200 bg-white p-4 md:grid-cols-2">
          <label className="text-sm">
            <span className="mb-1 block font-medium">Report type</span>
            <select
              value={gType}
              onChange={(e) => setGType(e.target.value)}
              className="w-full rounded border border-surface-300 p-1"
            >
              {REPORT_TYPES.map((t) => (
                <option key={t} value={t}>{t}</option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            <span className="mb-1 block font-medium">Language</span>
            <select
              value={gLang}
              onChange={(e) => setGLang(e.target.value)}
              className="w-full rounded border border-surface-300 p-1"
            >
              <option value="en">English (en)</option>
              <option value="id">Indonesian (id)</option>
            </select>
          </label>
          <label className="text-sm">
            <span className="mb-1 block font-medium">Template</span>
            <select
              value={gTemplate}
              onChange={(e) => setGTemplate(e.target.value)}
              className="w-full rounded border border-surface-300 p-1"
            >
              <option value="">— select template —</option>
              {templates
                .filter((t) => t.report_type === gType && t.language === gLang)
                .map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name} (v{t.version}){t.is_default ? " ★default" : ""}
                  </option>
                ))}
            </select>
          </label>
          <label className="text-sm">
            <span className="mb-1 block font-medium">
              Eligible research revision
            </span>
            <select
              value={gTask}
              onChange={(e) => setGTask(e.target.value)}
              className="w-full rounded border border-surface-300 p-1"
            >
              <option value="">— none (template-only) —</option>
              {eligibleTasks.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.topic} ({t.status})
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            <span className="mb-1 block font-medium">Title (optional)</span>
            <input
              value={gTitle}
              onChange={(e) => setGTitle(e.target.value)}
              className="w-full rounded border border-surface-300 p-1"
              placeholder="Defaults to template name"
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block font-medium">Classification marking (optional)</span>
            <input
              value={gMarking}
              onChange={(e) => setGMarking(e.target.value)}
              className="w-full rounded border border-surface-300 p-1"
              placeholder="e.g. INTERNAL USE ONLY"
            />
          </label>
          <div className="md:col-span-2">
            <button
              onClick={generate}
              disabled={busy === "generate" || !gTemplate}
              className="rounded bg-surface-900 px-3 py-1 text-sm text-white disabled:opacity-50"
            >
              {busy === "generate" ? "Queuing..." : "Queue Generation"}
            </button>
            <p className="mt-1 text-xs text-surface-700">
              Generation is asynchronous via the transactional outbox and Celery worker.
            </p>
          </div>
        </div>
      )}

      {/* Search / filter / sort (§39). */}
      <div className="flex flex-wrap items-end gap-2 rounded-lg border border-surface-200 bg-white p-3">
        <label className="text-sm">
          <span className="mb-1 block text-xs text-surface-700">Search</span>
          <input
            value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(0); }}
            className="rounded border border-surface-300 p-1"
            placeholder="Title, doc ID, type"
          />
        </label>
        <label className="text-sm">
          <span className="mb-1 block text-xs text-surface-700">Status</span>
          <select
            value={statusFilter}
            onChange={(e) => { setStatusFilter(e.target.value); setPage(0); }}
            className="rounded border border-surface-300 p-1"
          >
            <option value="">All</option>
            <option value="pending">Pending</option>
            <option value="processing">Processing</option>
            <option value="completed">Completed</option>
            <option value="failed">Failed</option>
            <option value="cancelled">Cancelled</option>
          </select>
        </label>
        <label className="text-sm">
          <span className="mb-1 block text-xs text-surface-700">Type</span>
          <select
            value={typeFilter}
            onChange={(e) => { setTypeFilter(e.target.value); setPage(0); }}
            className="rounded border border-surface-300 p-1"
          >
            <option value="">All</option>
            {REPORT_TYPES.map((t) => (
              <option key={t} value={t}>{t}</option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          <span className="mb-1 block text-xs text-surface-700">Approval</span>
          <select
            value={approvalFilter}
            onChange={(e) => { setApprovalFilter(e.target.value); setPage(0); }}
            className="rounded border border-surface-300 p-1"
          >
            <option value="">All</option>
            <option value="not_required">Not required</option>
            <option value="pending_review">Pending review</option>
            <option value="approved">Approved</option>
            <option value="rejected">Rejected</option>
          </select>
        </label>
        <label className="text-sm">
          <span className="mb-1 block text-xs text-surface-700">Sort by</span>
          <select
            value={sortKey}
            onChange={(e) => setSortKey(e.target.value as SortKey)}
            className="rounded border border-surface-300 p-1"
          >
            <option value="created_at">Created</option>
            <option value="title">Title</option>
            <option value="report_type">Report type</option>
            <option value="status">Status</option>
          </select>
        </label>
        <button
          onClick={() => setSortAsc((v) => !v)}
          className="rounded border border-surface-300 px-2 py-1 text-sm"
        >
          {sortAsc ? "↑ Asc" : "↓ Desc"}
        </button>
        <span className="ml-auto text-xs text-surface-700">{filtered.length} report(s)</span>
      </div>

      {loading ? (
        <LoadingView label="Loading reports..." />
      ) : paged.length === 0 ? (
        <EmptyState
          title="No reports match"
          hint="Generate a report from an eligible research revision to get started."
        />
      ) : (
        <div className="overflow-x-auto rounded-lg border border-surface-200 bg-white">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-surface-200 bg-surface-50 text-xs uppercase text-surface-700">
              <tr>
                <th className="px-3 py-2">Doc ID</th>
                <th className="px-3 py-2">Title</th>
                <th className="px-3 py-2">Type</th>
                <th className="px-3 py-2">Lang</th>
                <th className="px-3 py-2">Rev</th>
                <th className="px-3 py-2">State</th>
                <th className="px-3 py-2">Approval</th>
                <th className="px-3 py-2">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-surface-200">
              {paged.map((r) => (
                <tr key={r.id} className="hover:bg-surface-50">
                  <td className="px-3 py-2 font-mono text-xs">{r.human_document_id ?? "—"}</td>
                  <td className="max-w-[220px] truncate px-3 py-2">{r.title}</td>
                  <td className="px-3 py-2 text-xs">{r.report_type}</td>
                  <td className="px-3 py-2 text-xs">{r.language}</td>
                  <td className="px-3 py-2 text-xs">v{r.document_revision}</td>
                  <td className="px-3 py-2">
                    <span
                      className={`rounded px-1.5 py-0.5 text-xs ${
                        r.status === "completed"
                          ? "bg-green-100 text-green-800"
                          : r.status === "failed"
                            ? "bg-red-100 text-red-800"
                            : "bg-surface-100 text-surface-700"
                      }`}
                    >
                      {r.status}
                    </span>
                  </td>
                  <td className="px-3 py-2 text-xs">{r.approval_status}</td>
                  <td className="px-3 py-2">
                    <div className="flex gap-1">
                      {r.status === "completed" && (
                        <a
                          href={api6.downloadUrl(r.id)}
                          className="rounded border border-surface-300 px-2 py-0.5 text-xs hover:bg-surface-100"
                        >
                          Download
                        </a>
                      )}
                      {r.status === "failed" && (
                        <button
                          onClick={() => retry(r.id)}
                          disabled={busy === r.id}
                          className="rounded border border-surface-300 px-2 py-0.5 text-xs hover:bg-surface-100 disabled:opacity-50"
                        >
                          Retry
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {totalPages > 1 && (
            <div className="flex items-center justify-between border-t border-surface-200 px-3 py-2 text-sm">
              <button
                onClick={() => setPage((p) => Math.max(0, p - 1))}
                disabled={page === 0}
                className="rounded border border-surface-300 px-2 py-1 disabled:opacity-50"
              >
                Prev
              </button>
              <span className="text-xs text-surface-700">
                Page {page + 1} of {totalPages}
              </span>
              <button
                onClick={() => setPage((p) => Math.min(totalPages - 1, p + 1))}
                disabled={page >= totalPages - 1}
                className="rounded border border-surface-300 px-2 py-1 disabled:opacity-50"
              >
                Next
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
