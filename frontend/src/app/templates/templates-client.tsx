"use client";

import { useCallback, useEffect, useState } from "react";
import { api6, type ReportTemplate, type ReportTemplateVersion } from "@/lib/api";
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

export function TemplatesClient() {
  const [templates, setTemplates] = useState<ReportTemplate[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [typeFilter, setTypeFilter] = useState("");
  const [langFilter, setLangFilter] = useState("");
  const [selected, setSelected] = useState<ReportTemplate | null>(null);
  const [versions, setVersions] = useState<ReportTemplateVersion[]>([]);
  const [versionsLoading, setVersionsLoading] = useState(false);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    api6
      .listTemplates({ report_type: typeFilter || undefined, language: langFilter || undefined })
      .then((p) => setTemplates(p.items))
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load templates"))
      .finally(() => setLoading(false));
  }, [typeFilter, langFilter]);

  useEffect(() => {
    load();
  }, [load]);

  const loadVersions = useCallback((templateId: string) => {
    setVersionsLoading(true);
    api6
      .listTemplateVersions(templateId)
      .then((p) => setVersions(p.items))
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load versions"))
      .finally(() => setVersionsLoading(false));
  }, []);

  async function act(templateId: string, action: string, fn: () => Promise<unknown>) {
    setBusy(templateId + action);
    setError(null);
    setSuccess(null);
    try {
      await fn();
      setSuccess(`Template ${action} succeeded`);
      load();
      if (selected?.id === templateId) loadVersions(templateId);
    } catch (e) {
      setError(e instanceof Error ? e.message : `${action} failed`);
    } finally {
      setBusy(null);
    }
  }

  async function validate(templateId: string) {
    setBusy(templateId + "validate");
    setError(null);
    setSuccess(null);
    try {
      const res = await api6.validateTemplate(templateId);
      setSuccess(res.valid ? "Template is valid" : `Invalid: ${res.errors.slice(0, 3).join("; ")}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Validation failed");
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold tracking-tight">Report Templates</h1>

      {error && <ErrorState message={error} />}
      {success && (
        <div className="rounded border border-green-200 bg-green-50 p-2 text-sm text-green-800">{success}</div>
      )}

      <div className="flex flex-wrap items-end gap-2 rounded-lg border border-surface-200 bg-white p-3">
        <label className="text-sm">
          <span className="mb-1 block text-xs text-surface-700">Report type</span>
          <select
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value)}
            className="rounded border border-surface-300 p-1"
          >
            <option value="">All</option>
            {REPORT_TYPES.map((t) => (
              <option key={t} value={t}>{t}</option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          <span className="mb-1 block text-xs text-surface-700">Language</span>
          <select
            value={langFilter}
            onChange={(e) => setLangFilter(e.target.value)}
            className="rounded border border-surface-300 p-1"
          >
            <option value="">All</option>
            <option value="en">English</option>
            <option value="id">Indonesian</option>
          </select>
        </label>
        <span className="ml-auto text-xs text-surface-700">{templates.length} template(s)</span>
      </div>

      {loading ? (
        <LoadingView label="Loading templates..." />
      ) : templates.length === 0 ? (
        <EmptyState title="No templates found" hint="Adjust filters or seed default templates." />
      ) : (
        <div className="overflow-x-auto rounded-lg border border-surface-200 bg-white">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-surface-200 bg-surface-50 text-xs uppercase text-surface-700">
              <tr>
                <th className="px-3 py-2">Name</th>
                <th className="px-3 py-2">Type</th>
                <th className="px-3 py-2">Lang</th>
                <th className="px-3 py-2">Version</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2">Default</th>
                <th className="px-3 py-2">Approval</th>
                <th className="px-3 py-2">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-surface-200">
              {templates.map((t) => (
                <tr key={t.id} className="hover:bg-surface-50">
                  <td className="px-3 py-2">
                    <button
                      onClick={() => {
                        setSelected(t);
                        loadVersions(t.id);
                      }}
                      className="text-left font-medium hover:underline"
                    >
                      {t.name}
                    </button>
                  </td>
                  <td className="px-3 py-2 text-xs">{t.report_type}</td>
                  <td className="px-3 py-2 text-xs">{t.language}</td>
                  <td className="px-3 py-2 text-xs">v{t.version}</td>
                  <td className="px-3 py-2">
                    <span className="rounded bg-surface-100 px-1.5 py-0.5 text-xs">{t.template_state}</span>
                  </td>
                  <td className="px-3 py-2 text-xs">{t.is_default ? "★" : ""}</td>
                  <td className="px-3 py-2 text-xs">{t.approval_workflow}</td>
                  <td className="px-3 py-2">
                    <div className="flex flex-wrap gap-1">
                      <button
                        onClick={() => validate(t.id)}
                        disabled={busy === t.id + "validate"}
                        className="rounded border border-surface-300 px-1.5 py-0.5 text-xs hover:bg-surface-100 disabled:opacity-50"
                      >
                        Validate
                      </button>
                      <button
                        onClick={() =>
                          act(t.id, "activated", () => api6.activateTemplate(t.id))
                        }
                        disabled={busy === t.id + "activated"}
                        className="rounded border border-surface-300 px-1.5 py-0.5 text-xs hover:bg-surface-100 disabled:opacity-50"
                      >
                        Activate
                      </button>
                      {!t.is_default && (
                        <button
                          onClick={() =>
                            act(t.id, "set as default", () => api6.setDefaultTemplate(t.id))
                          }
                          disabled={busy === t.id + "set as default"}
                          className="rounded border border-surface-300 px-1.5 py-0.5 text-xs hover:bg-surface-100 disabled:opacity-50"
                        >
                          Set default
                        </button>
                      )}
                      <button
                        onClick={() =>
                          act(t.id, "retired", () => api6.retireTemplate(t.id))
                        }
                        disabled={busy === t.id + "retired"}
                        className="rounded border border-surface-300 px-1.5 py-0.5 text-xs hover:bg-surface-100 disabled:opacity-50"
                      >
                        Retire
                      </button>
                      <button
                        onClick={() =>
                          act(t.id, "exported", async () => {
                            const cfg = await api6.exportTemplate(t.id);
                            const blob = new Blob([JSON.stringify(cfg, null, 2)], {
                              type: "application/json",
                            });
                            const url = URL.createObjectURL(blob);
                            const a = document.createElement("a");
                            a.href = url;
                            a.download = `template-${t.report_type}-${t.language}-v${t.version}.json`;
                            a.click();
                            URL.revokeObjectURL(url);
                          })
                        }
                        className="rounded border border-surface-300 px-1.5 py-0.5 text-xs hover:bg-surface-100"
                      >
                        Export
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {selected && (
        <div className="rounded-lg border border-surface-200 bg-white p-4">
          <h2 className="mb-2 font-semibold">
            Version history — {selected.name} <span className="text-sm text-surface-700">({selected.report_type}, {selected.language})</span>
          </h2>
          {versionsLoading ? (
            <LoadingView label="Loading versions..." />
          ) : versions.length === 0 ? (
            <p className="text-sm text-surface-700">
              No immutable versions snapshotted yet. Versions are created when a report is generated or a new template version is published.
            </p>
          ) : (
            <ul className="divide-y divide-surface-200 text-sm">
              {versions.map((v) => (
                <li key={v.id} className="py-2">
                  <span className="font-medium">v{v.version}</span>{" "}
                  <span className="text-xs text-surface-700">
                    — {v.template_state} · approval: {v.approval_workflow} · {v.change_summary ?? "no summary"}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
