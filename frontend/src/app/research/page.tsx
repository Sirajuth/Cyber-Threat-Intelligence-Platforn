"use client";

import { useEffect, useState } from "react";
import { api, type ResearchTask } from "@/lib/api";
import { EmptyState, ErrorState, LoadingView } from "@/components/StateViews";

export default function ResearchPage() {
  const [tasks, setTasks] = useState<ResearchTask[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.listResearch(50, 0)
      .then((p) => setTasks(p.items))
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold tracking-tight">Research Workspace</h1>
      {loading ? <LoadingView /> : error ? <ErrorState message={error} /> :
        tasks.length === 0 ? (
          <EmptyState title="No research tasks" hint="Start a research task to investigate a threat or topic." />
        ) : (
          <div className="divide-y divide-surface-200 rounded-lg border border-surface-200 bg-white">
            {tasks.map((t) => (
              <div key={t.id} className="p-4">
                <p className="font-medium">{t.topic}</p>
                <p className="mt-1 text-sm text-surface-700">
                  {t.research_type} · {t.status} · revision {t.revision}
                </p>
              </div>
            ))}
          </div>
        )}
    </div>
  );
}
