"use client";

import { useCallback, useEffect, useState } from "react";
import { api, type FeedCandidate, type Source } from "@/lib/api";
import { EmptyState, ErrorState, LoadingView } from "@/components/StateViews";

const TYPE_LABELS: Record<string, string> = {
  rss: "RSS",
  atom: "Atom",
  website: "Website",
  api: "API",
  manual: "Manual",
};

const STATUS_STYLES: Record<string, string> = {
  active: "bg-green-100 text-green-800",
  paused: "bg-yellow-100 text-yellow-800",
  degraded: "bg-orange-100 text-orange-800",
  disabled: "bg-gray-200 text-gray-700",
};

function formatDate(value: string | null): string {
  if (!value) return "Never";
  return new Date(value).toLocaleString();
}

export function SourcesClient() {
  const [sources, setSources] = useState<Source[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [discovery, setDiscovery] = useState<FeedCandidate[] | null>(null);

  const [form, setForm] = useState({
    name: "",
    source_type: "rss",
    feed_url: "",
    base_url: "",
    reliability_tier: "unknown",
    collection_interval_minutes: 60,
  });
  const [discoverUrl, setDiscoverUrl] = useState("");

  const load = useCallback(() => {
    setLoading(true);
    setActionError(null);
    api
      .listSources(50, 0)
      .then((p) => setSources(p.items))
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function runAction(id: string, action: () => Promise<unknown>, label: string) {
    setBusy(id);
    setActionError(null);
    setSuccess(null);
    try {
      await action();
      setSuccess(label);
      load();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Action failed");
    } finally {
      setBusy(null);
    }
  }

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setActionError(null);
    setSuccess(null);
    const payload: Record<string, unknown> = {
      name: form.name,
      source_type: form.source_type,
      reliability_tier: form.reliability_tier,
      collection_interval_minutes: form.collection_interval_minutes,
    };
    if (form.source_type === "rss" || form.source_type === "atom") {
      payload.feed_url = form.feed_url;
    } else {
      payload.base_url = form.base_url;
    }
    setBusy("create");
    try {
      await api.createSource(payload as never);
      setSuccess("Source created");
      setShowCreate(false);
      setForm({ ...form, name: "", feed_url: "", base_url: "" });
      load();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Create failed");
    } finally {
      setBusy(null);
    }
  }

  async function handleDiscover(e: React.FormEvent) {
    e.preventDefault();
    setActionError(null);
    setDiscovery(null);
    setBusy("discover");
    try {
      const result = await api.discoverFeed(discoverUrl);
      setDiscovery(result.candidates);
      if (result.candidates.length === 0) setSuccess("No feeds discovered");
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Discovery failed");
    } finally {
      setBusy(null);
    }
  }

  if (loading) return <LoadingView />;
  if (error) return <ErrorState message={error} />;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-semibold tracking-tight">Sources</h1>
        <div className="flex gap-2">
          <button
            onClick={() => setShowCreate((v) => !v)}
            className="rounded bg-surface-900 px-3 py-1.5 text-sm text-white hover:bg-surface-800"
          >
            {showCreate ? "Cancel" : "New source"}
          </button>
        </div>
      </div>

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

      {showCreate && (
        <form
          onSubmit={handleCreate}
          className="grid gap-3 rounded-lg border border-surface-200 bg-white p-4 sm:grid-cols-2"
        >
          <label className="text-sm">
            <span className="mb-1 block font-medium">Name</span>
            <input
              required
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              className="w-full rounded border border-surface-300 px-2 py-1"
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block font-medium">Type</span>
            <select
              value={form.source_type}
              onChange={(e) => setForm({ ...form, source_type: e.target.value })}
              className="w-full rounded border border-surface-300 px-2 py-1"
            >
              <option value="rss">RSS</option>
              <option value="atom">Atom</option>
              <option value="website">Website</option>
            </select>
          </label>
          {(form.source_type === "rss" || form.source_type === "atom") ? (
            <label className="text-sm sm:col-span-2">
              <span className="mb-1 block font-medium">Feed URL</span>
              <input
                required
                type="url"
                value={form.feed_url}
                onChange={(e) => setForm({ ...form, feed_url: e.target.value })}
                className="w-full rounded border border-surface-300 px-2 py-1"
              />
            </label>
          ) : (
            <label className="text-sm sm:col-span-2">
              <span className="mb-1 block font-medium">Base URL</span>
              <input
                required
                type="url"
                value={form.base_url}
                onChange={(e) => setForm({ ...form, base_url: e.target.value })}
                className="w-full rounded border border-surface-300 px-2 py-1"
              />
            </label>
          )}
          <label className="text-sm">
            <span className="mb-1 block font-medium">Reliability tier</span>
            <select
              value={form.reliability_tier}
              onChange={(e) => setForm({ ...form, reliability_tier: e.target.value })}
              className="w-full rounded border border-surface-300 px-2 py-1"
            >
              <option value="authoritative">Authoritative</option>
              <option value="established">Established</option>
              <option value="secondary">Secondary</option>
              <option value="unknown">Unknown</option>
            </select>
          </label>
          <label className="text-sm">
            <span className="mb-1 block font-medium">Interval (minutes)</span>
            <input
              type="number"
              min={1}
              value={form.collection_interval_minutes}
              onChange={(e) =>
                setForm({ ...form, collection_interval_minutes: Number(e.target.value) })
              }
              className="w-full rounded border border-surface-300 px-2 py-1"
            />
          </label>
          <div className="sm:col-span-2">
            <button
              type="submit"
              disabled={busy === "create"}
              className="rounded bg-surface-900 px-3 py-1.5 text-sm text-white hover:bg-surface-800 disabled:opacity-50"
            >
              {busy === "create" ? "Creating..." : "Create source"}
            </button>
          </div>
        </form>
      )}

      <form onSubmit={handleDiscover} className="flex gap-2 rounded-lg border border-surface-200 bg-white p-3">
        <input
          type="url"
          required
          placeholder="https://example.com — discover feeds on this page"
          value={discoverUrl}
          onChange={(e) => setDiscoverUrl(e.target.value)}
          className="flex-1 rounded border border-surface-300 px-2 py-1 text-sm"
        />
        <button
          type="submit"
          disabled={busy === "discover"}
          className="rounded border border-surface-300 px-3 py-1 text-sm hover:bg-surface-100 disabled:opacity-50"
        >
          {busy === "discover" ? "Discovering..." : "Discover feed"}
        </button>
      </form>

      {discovery && (
        <div className="rounded-lg border border-surface-200 bg-white p-3 text-sm">
          <p className="mb-2 font-medium">Discovered feeds</p>
          {discovery.length === 0 ? (
            <p className="text-surface-700">No feeds found.</p>
          ) : (
            <ul className="space-y-1">
              {discovery.map((c) => (
                <li key={c.url} className="flex items-center justify-between gap-2">
                  <span className="truncate">
                    <span className="mr-2 rounded bg-surface-100 px-1.5 py-0.5 text-xs uppercase">
                      {c.type}
                    </span>
                    {c.url}
                  </span>
                  <button
                    onClick={() =>
                      setForm({
                        ...form,
                        name: c.url,
                        source_type: c.type === "atom" ? "atom" : "rss",
                        feed_url: c.url,
                        base_url: "",
                      })
                    }
                    className="whitespace-nowrap rounded border border-surface-300 px-2 py-0.5 text-xs hover:bg-surface-100"
                  >
                    Use
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {sources.length === 0 ? (
        <EmptyState
          title="No sources configured"
          hint="Add RSS, Atom, or website sources to begin collecting intelligence."
        />
      ) : (
        <div className="overflow-x-auto rounded-lg border border-surface-200 bg-white">
          <table className="w-full text-sm">
            <thead className="bg-surface-100 text-left text-surface-700">
              <tr>
                <th className="px-3 py-2 font-medium">Name</th>
                <th className="px-3 py-2 font-medium">Type</th>
                <th className="px-3 py-2 font-medium">Status</th>
                <th className="px-3 py-2 font-medium">Tier</th>
                <th className="px-3 py-2 font-medium">Interval</th>
                <th className="px-3 py-2 font-medium">Last collection</th>
                <th className="px-3 py-2 font-medium">Next</th>
                <th className="px-3 py-2 font-medium">Failures</th>
                <th className="px-3 py-2 font-medium">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-surface-200">
              {sources.map((s) => (
                <tr key={s.id}>
                  <td className="px-3 py-2 font-medium">{s.name}</td>
                  <td className="px-3 py-2">{TYPE_LABELS[s.source_type] ?? s.source_type}</td>
                  <td className="px-3 py-2">
                    <span
                      className={`rounded px-1.5 py-0.5 text-xs ${
                        STATUS_STYLES[s.status] ?? "bg-gray-100"
                      }`}
                    >
                      {s.status}
                    </span>
                  </td>
                  <td className="px-3 py-2">{s.reliability_tier}</td>
                  <td className="px-3 py-2">{s.collection_interval_minutes}m</td>
                  <td className="px-3 py-2">{formatDate(s.last_collected_at)}</td>
                  <td className="px-3 py-2">{formatDate(s.next_collection_time)}</td>
                  <td className="px-3 py-2">{s.consecutive_failures}</td>
                  <td className="px-3 py-2">
                    <div className="flex flex-wrap gap-1">
                      <button
                        disabled={busy === s.id}
                        onClick={() => runAction(s.id, () => api.collectSource(s.id), "Collection triggered")}
                        className="rounded border border-surface-300 px-1.5 py-0.5 text-xs hover:bg-surface-100 disabled:opacity-50"
                      >
                        Collect
                      </button>
                      {s.status === "paused" ? (
                        <button
                          disabled={busy === s.id}
                          onClick={() => runAction(s.id, () => api.enableSource(s.id), "Source enabled")}
                          className="rounded border border-surface-300 px-1.5 py-0.5 text-xs hover:bg-surface-100 disabled:opacity-50"
                        >
                          Enable
                        </button>
                      ) : (
                        <button
                          disabled={busy === s.id}
                          onClick={() => runAction(s.id, () => api.pauseSource(s.id), "Source paused")}
                          className="rounded border border-surface-300 px-1.5 py-0.5 text-xs hover:bg-surface-100 disabled:opacity-50"
                        >
                          Pause
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
