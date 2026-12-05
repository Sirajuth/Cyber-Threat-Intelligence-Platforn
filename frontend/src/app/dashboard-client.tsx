"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { ErrorState, LoadingView } from "@/components/StateViews";

interface Stats {
  articles: number;
  sources: number;
  research: number;
  backendOnline: boolean;
}

export function DashboardClient() {
  const [stats, setStats] = useState<Stats | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function load() {
      try {
        const [articles, sources, research] = await Promise.all([
          api.listArticles(1, 0),
          api.listSources(1, 0),
          api.listResearch(1, 0),
        ]);
        setStats({
          articles: articles.total,
          sources: sources.total,
          research: research.total,
          backendOnline: true,
        });
      } catch (e) {
        setError(e instanceof Error ? e.message : "Failed to load dashboard");
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  if (loading) return <LoadingView label="Loading dashboard..." />;
  if (error) return <ErrorState message={error} />;

  const cards = [
    { label: "Intelligence Articles", value: stats?.articles ?? 0 },
    { label: "Configured Sources", value: stats?.sources ?? 0 },
    { label: "Research Tasks", value: stats?.research ?? 0 },
    { label: "Backend", value: stats?.backendOnline ? "Online" : "Offline" },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Dashboard</h1>
        <p className="mt-1 text-sm text-surface-700">
          Overview of your cyber threat intelligence platform.
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {cards.map((card) => (
          <div key={card.label} className="rounded-lg border border-surface-200 bg-white p-5">
            <p className="text-sm text-surface-700">{card.label}</p>
            <p className="mt-2 text-2xl font-semibold tracking-tight">{card.value}</p>
          </div>
        ))}
      </div>

      <div className="rounded-lg border border-surface-200 bg-white p-5">
        <h2 className="font-medium">Foundation Status</h2>
        <p className="mt-1 text-sm text-surface-700">
          This is the Foundation milestone. Automated collection, AI-driven research,
          and DOCX report generation are deferred milestones and will be enabled in
          subsequent development cycles.
        </p>
      </div>
    </div>
  );
}
