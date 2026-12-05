"use client";

import { useCallback, useEffect, useState } from "react";
import {
  api,
  api5,
  type ResearchExecution,
  type ResearchSynthesis,
} from "@/lib/api";
import { EmptyState, LoadingView } from "@/components/StateViews";

interface ResearchTask {
  id: string;
  topic: string;
  status: string;
}


export function ResearchReviewClient() {
  const [tasks, setTasks] = useState<ResearchTask[]>([]);
  const [selected, setSelected] = useState<ResearchTask | null>(null);
  const [executions, setExecutions] = useState<ResearchExecution[]>([]);
  const [synthesis, setSynthesis] = useState<ResearchSynthesis | null>(null);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [showSynthesis, setShowSynthesis] = useState(false);

  const loadTasks = useCallback(() => {
    setLoading(true);
    setError(null);
    api
      .listResearch(50, 0)
      .then((p) => {
        setTasks(p.items as ResearchTask[]);
        if (p.items.length > 0 && !selected) setSelected(p.items[0] as ResearchTask);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"))
      .finally(() => setLoading(false));
  }, [selected]);

  useEffect(() => {
    loadTasks();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const loadDetail = useCallback(async (task: ResearchTask) => {
    setSelected(task);
    setDetailLoading(true);
    setSynthesis(null);
    try {
      const [ex, syn] = await Promise.all([
        api5.listExecutions(task.id),
        api5.getSynthesis(task.id).catch(() => null),
      ]);
      setExecutions(ex.items);
      setSynthesis(syn);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load detail");
    } finally {
      setDetailLoading(false);
    }
  }, []);

  async function execute(task: ResearchTask) {
    setBusy(task.id);
    setError(null);
    setSuccess(null);
    try {
      const res = await api5.executeResearch(task.id);
      setSuccess(`Research executed (rev ${res.revision}, ${res.evidence_count} evidence, ${res.claim_count} claims)`);
      await loadDetail(task);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Execution failed");
    } finally {
      setBusy(null);
    }
  }

  async function review(task: ResearchTask, action: "approve" | "reject") {
    setBusy(task.id);
    setError(null);
    try {
      const res =
        action === "approve"
          ? await api5.approveResearch(task.id)
          : await api5.rejectResearch(task.id);
      setSuccess(`Research ${res.review_state}`);
      loadTasks();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Review failed");
    } finally {
      setBusy(null);
    }
  }

  const synth = synthesis?.synthesis as Record<string, unknown> | undefined;

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold tracking-tight">Research Review</h1>

      {error && (
        <div className="rounded border border-red-200 bg-red-50 p-2 text-sm text-red-700">{error}</div>
      )}
      {success && (
        <div className="rounded border border-green-200 bg-green-50 p-2 text-sm text-green-800">{success}</div>
      )}

      <div className="grid gap-4 lg:grid-cols-3">
        {/* Task list */}
        <div className="rounded-lg border border-surface-200 bg-white">
          <div className="border-b border-surface-200 px-3 py-2 text-sm font-medium">
            Research tasks
          </div>
          {loading ? (
            <LoadingView />
          ) : tasks.length === 0 ? (
            <EmptyState title="No research tasks" hint="Create a research task to begin." />
          ) : (
            <ul className="divide-y divide-surface-200">
              {tasks.map((t) => (
                <li key={t.id}>
                  <button
                    onClick={() => loadDetail(t)}
                    className={`w-full px-3 py-2 text-left text-sm hover:bg-surface-50 ${
                      selected?.id === t.id ? "bg-surface-100" : ""
                    }`}
                  >
                    <span className="block truncate font-medium">{t.topic}</span>
                    <span className="text-xs text-surface-700">{t.status}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* Detail */}
        <div className="lg:col-span-2 rounded-lg border border-surface-200 bg-white p-4">
          {!selected ? (
            <p className="text-sm text-surface-700">Select a research task to view results.</p>
          ) : detailLoading ? (
            <LoadingView label="Loading research..." />
          ) : (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-lg font-semibold">{selected.topic}</h2>
                <div className="flex gap-2">
                  <button
                    onClick={() => execute(selected)}
                    disabled={busy === selected.id}
                    className="rounded bg-surface-900 px-3 py-1 text-sm text-white disabled:opacity-50"
                  >
                    {busy === selected.id ? "Executing..." : "Execute"}
                  </button>
                  <button
                    onClick={() => review(selected, "approve")}
                    disabled={busy === selected.id}
                    className="rounded border border-surface-300 px-3 py-1 text-sm hover:bg-surface-100 disabled:opacity-50"
                  >
                    Approve
                  </button>
                  <button
                    onClick={() => review(selected, "reject")}
                    disabled={busy === selected.id}
                    className="rounded border border-surface-300 px-3 py-1 text-sm hover:bg-surface-100 disabled:opacity-50"
                  >
                    Reject
                  </button>
                </div>
              </div>

              <div>
                <h3 className="mb-1 font-medium">Execution revisions</h3>
                {executions.length === 0 ? (
                  <p className="text-sm text-surface-700">No executions yet.</p>
                ) : (
                  <ul className="space-y-1 text-sm">
                    {executions.map((e) => (
                      <li key={e.id} className="rounded border border-surface-200 p-2">
                        rev {e.revision} · {e.status} · {e.execution_mode} · review {e.review_state}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              {synth && (
                <div className="rounded border border-surface-200 bg-surface-50 p-3">
                  <button
                    onClick={() => setShowSynthesis((v) => !v)}
                    className="font-medium text-sm"
                  >
                    {showSynthesis ? "Hide" : "Show"} synthesized report (
                    {String(synth.source)})
                  </button>
                  {showSynthesis && synth && (
                    <div className="mt-2 space-y-2 text-sm">
                      <p>{String((synth["executive_overview"] as { text?: string } | undefined)?.text ?? "")}</p>
                      <pre className="max-h-64 overflow-auto rounded bg-white p-2 text-xs">
                        {JSON.stringify(synth["key_findings"], null, 2)}
                      </pre>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
