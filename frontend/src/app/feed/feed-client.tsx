"use client";

import { useCallback, useEffect, useState } from "react";
import {
  api,
  api3,
  type Article,
  type ArticleObservation,
  type Classification,
  type EntityMention,
  type IndicatorObservation,
} from "@/lib/api";
import { EmptyState, ErrorState, LoadingView } from "@/components/StateViews";

const PAGE_SIZE = 25;

function formatDate(value: string | null): string {
  if (!value) return "Unknown";
  return new Date(value).toLocaleString();
}

export function FeedClient() {
  const [articles, setArticles] = useState<Article[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [search, setSearch] = useState("");
  const [language, setLanguage] = useState("");
  const [selected, setSelected] = useState<Article | null>(null);
  const [observations, setObservations] = useState<ArticleObservation[]>([]);
  const [classifications, setClassifications] = useState<Classification[]>([]);
  const [mentions, setMentions] = useState<EntityMention[]>([]);
  const [indicators, setIndicators] = useState<IndicatorObservation[]>([]);
  const [intelLoading, setIntelLoading] = useState(false);

  const [showSubmit, setShowSubmit] = useState(false);
  const [showManual, setShowManual] = useState(false);
  const [submitUrl, setSubmitUrl] = useState("");
  const [manualForm, setManualForm] = useState({
    title: "",
    url: "",
    text: "",
    author: "",
    publisher: "",
  });

  const load = useCallback(
    (currentOffset: number) => {
      setLoading(true);
      setError(null);
      const params = new URLSearchParams({
        limit: String(PAGE_SIZE),
        offset: String(currentOffset),
      });
      if (search.trim()) params.set("q", search.trim());
      if (language) params.set("language", language);
      api
        .listArticlesRaw(params)
        .then((p) => {
          setArticles(p.items);
          setTotal(p.total);
        })
        .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"))
        .finally(() => setLoading(false));
    },
    [search, language],
  );

  useEffect(() => {
    load(offset);
  }, [load, offset]);

  async function openArticle(article: Article) {
    setSelected(article);
    setObservations([]);
    setClassifications([]);
    setMentions([]);
    setIndicators([]);
    setIntelLoading(true);
    try {
      const obs = await api.listObservations(article.id);
      setObservations(obs.items);
    } catch {
      setObservations([]);
    }
    try {
      const [cls, men, ind] = await Promise.all([
        api3.listArticleClassifications(article.id),
        api3.listArticleMentions(article.id),
        api3.listArticleIndicators(article.id),
      ]);
      setClassifications(cls.items);
      setMentions(men.items);
      setIndicators(ind.items);
    } catch {
      /* intelligence sections best-effort */
    } finally {
      setIntelLoading(false);
    }
  }

  async function handleProcess(articleId: string) {
    setBusy(true);
    setError(null);
    try {
      await api3.reprocessArticle(articleId);
      const [cls, men, ind] = await Promise.all([
        api3.listArticleClassifications(articleId),
        api3.listArticleMentions(articleId),
        api3.listArticleIndicators(articleId),
      ]);
      setClassifications(cls.items);
      setMentions(men.items);
      setIndicators(ind.items);
      setSuccess("Article reprocessed");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Process failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setActionError(null);
    setSuccess(null);
    setBusy(true);
    try {
      const res = await api.submitUrl(submitUrl);
      setSuccess(`URL submitted for collection (run ${res.run_id.slice(0, 8)}…)`);
      setSubmitUrl("");
      setShowSubmit(false);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Submission failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleManual(e: React.FormEvent) {
    e.preventDefault();
    setActionError(null);
    setSuccess(null);
    setBusy(true);
    try {
      const res = await api.manualEntry({
        title: manualForm.title,
        url: manualForm.url || undefined,
        text: manualForm.text || undefined,
        author: manualForm.author || undefined,
        publisher: manualForm.publisher || undefined,
      });
      setSuccess(res.message);
      setManualForm({ title: "", url: "", text: "", author: "", publisher: "" });
      setShowManual(false);
      load(0);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Manual entry failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-semibold tracking-tight">Intelligence Feed</h1>
        <div className="flex gap-2">
          <button
            onClick={() => {
              setShowSubmit((v) => !v);
              setShowManual(false);
            }}
            className="rounded bg-surface-900 px-3 py-1.5 text-sm text-white hover:bg-surface-800"
          >
            Submit URL
          </button>
          <button
            onClick={() => {
              setShowManual((v) => !v);
              setShowSubmit(false);
            }}
            className="rounded border border-surface-300 px-3 py-1.5 text-sm hover:bg-surface-100"
          >
            Manual entry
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

      {showSubmit && (
        <form onSubmit={handleSubmit} className="flex gap-2 rounded-lg border border-surface-200 bg-white p-3">
          <input
            type="url"
            required
            placeholder="https://example.com/article — submitted for async collection"
            value={submitUrl}
            onChange={(e) => setSubmitUrl(e.target.value)}
            className="flex-1 rounded border border-surface-300 px-2 py-1 text-sm"
          />
          <button
            type="submit"
            disabled={busy}
            className="rounded bg-surface-900 px-3 py-1 text-sm text-white disabled:opacity-50"
          >
            {busy ? "Submitting..." : "Submit"}
          </button>
        </form>
      )}

      {showManual && (
        <form
          onSubmit={handleManual}
          className="grid gap-3 rounded-lg border border-surface-200 bg-white p-4 sm:grid-cols-2"
        >
          <label className="text-sm sm:col-span-2">
            <span className="mb-1 block font-medium">Title</span>
            <input
              required
              value={manualForm.title}
              onChange={(e) => setManualForm({ ...manualForm, title: e.target.value })}
              className="w-full rounded border border-surface-300 px-2 py-1"
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block font-medium">URL (optional)</span>
            <input
              type="url"
              value={manualForm.url}
              onChange={(e) => setManualForm({ ...manualForm, url: e.target.value })}
              className="w-full rounded border border-surface-300 px-2 py-1"
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block font-medium">Author</span>
            <input
              value={manualForm.author}
              onChange={(e) => setManualForm({ ...manualForm, author: e.target.value })}
              className="w-full rounded border border-surface-300 px-2 py-1"
            />
          </label>
          <label className="text-sm sm:col-span-2">
            <span className="mb-1 block font-medium">Text</span>
            <textarea
              rows={4}
              value={manualForm.text}
              onChange={(e) => setManualForm({ ...manualForm, text: e.target.value })}
              className="w-full rounded border border-surface-300 px-2 py-1"
            />
          </label>
          <div className="sm:col-span-2">
            <button
              type="submit"
              disabled={busy}
              className="rounded bg-surface-900 px-3 py-1.5 text-sm text-white disabled:opacity-50"
            >
              {busy ? "Saving..." : "Save article"}
            </button>
          </div>
        </form>
      )}

      <div className="flex flex-wrap gap-2">
        <input
          placeholder="Search (full-text)…"
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setOffset(0);
          }}
          className="flex-1 rounded border border-surface-300 px-2 py-1 text-sm"
        />
        <select
          value={language}
          onChange={(e) => {
            setLanguage(e.target.value);
            setOffset(0);
          }}
          className="rounded border border-surface-300 px-2 py-1 text-sm"
        >
          <option value="">All languages</option>
          <option value="en">English</option>
          <option value="id">Indonesian</option>
        </select>
      </div>

      {loading ? (
        <LoadingView />
      ) : error ? (
        <ErrorState message={error} />
      ) : articles.length === 0 ? (
        <EmptyState
          title="No intelligence articles yet"
          hint="Configure sources and run collection, or submit a URL to populate the feed."
        />
      ) : (
        <>
          <div className="divide-y divide-surface-200 rounded-lg border border-surface-200 bg-white">
            {articles.map((a) => (
              <button
                key={a.id}
                onClick={() => openArticle(a)}
                className="block w-full p-4 text-left hover:bg-surface-50"
              >
                <p className="font-medium">{a.title}</p>
                <p className="mt-1 text-sm text-surface-700">
                  {a.publisher || "Unknown publisher"} · {a.language} ·{" "}
                  {formatDate(a.published_at)}
                </p>
                <p className="mt-1 text-xs text-surface-700">
                  Discovered {formatDate(a.discovered_at)}
                  {a.canonical_url ? " · canonical known" : ""}
                </p>
              </button>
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

      {selected && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="max-h-[80vh] w-full max-w-2xl overflow-y-auto rounded-lg bg-white p-6">
            <div className="mb-3 flex items-start justify-between gap-3">
              <h2 className="text-lg font-semibold">{selected.title}</h2>
              <button
                onClick={() => setSelected(null)}
                className="rounded border border-surface-300 px-2 py-0.5 text-sm"
              >
                Close
              </button>
            </div>
            <dl className="mb-4 grid grid-cols-2 gap-2 text-sm">
              <div>
                <dt className="text-surface-700">Publisher</dt>
                <dd>{selected.publisher || "Unknown"}</dd>
              </div>
              <div>
                <dt className="text-surface-700">Author</dt>
                <dd>{selected.author || "Unknown"}</dd>
              </div>
              <div>
                <dt className="text-surface-700">Published</dt>
                <dd>{formatDate(selected.published_at)}</dd>
              </div>
              <div>
                <dt className="text-surface-700">Discovered</dt>
                <dd>{formatDate(selected.discovered_at)}</dd>
              </div>
            </dl>
            {selected.excerpt && (
              <p className="mb-4 rounded bg-surface-50 p-3 text-sm">{selected.excerpt}</p>
            )}
            <h3 className="mb-2 font-medium">Observation history</h3>
            {observations.length === 0 ? (
              <p className="text-sm text-surface-700">No observations recorded.</p>
            ) : (
              <ul className="space-y-1 text-sm">
                {observations.map((o) => (
                  <li key={o.id} className="rounded border border-surface-200 p-2">
                    Seen {o.observation_count}× · first {formatDate(o.first_seen_at)} · last{" "}
                    {formatDate(o.last_seen_at)}
                    {o.observed_url && (
                      <span className="block truncate text-surface-700">{o.observed_url}</span>
                    )}
                  </li>
                ))}
              </ul>
            )}

            <div className="mt-4 border-t border-surface-200 pt-3">
              <h3 className="mb-2 font-medium">Intelligence</h3>
              {intelLoading ? (
                <p className="text-sm text-surface-700">Loading…</p>
              ) : (
                <div className="space-y-3 text-sm">
                  <div>
                    <p className="font-medium">Classifications</p>
                    {classifications.length === 0 ? (
                      <p className="text-surface-700">Not classified.</p>
                    ) : (
                      <ul className="mt-1 space-y-1">
                        {classifications.map((c) => (
                          <li key={c.id}>
                            {c.is_primary && <span className="font-semibold">★ </span>}
                            {c.category} · {c.confidence_band} · score {c.score} ·{" "}
                            {c.review_state}
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                  <div>
                    <p className="font-medium">Entity mentions</p>
                    {mentions.length === 0 ? (
                      <p className="text-surface-700">None.</p>
                    ) : (
                      <ul className="mt-1 space-y-1">
                        {mentions.map((m) => (
                          <li key={m.id}>
                            {m.observed_text} ({m.entity_type}) · {m.review_state}
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                  <div>
                    <p className="font-medium">Indicators</p>
                    {indicators.length === 0 ? (
                      <p className="text-surface-700">None extracted.</p>
                    ) : (
                      <ul className="mt-1 space-y-1 font-mono text-xs">
                        {indicators.map((o) => (
                          <li key={o.id}>
                            {o.observed_value}
                            {o.appeared_defanged && " (defanged)"}
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                  <button
                    onClick={() => selected && handleProcess(selected.id)}
                    disabled={busy}
                    className="rounded border border-surface-300 px-2 py-1 text-xs hover:bg-surface-100 disabled:opacity-50"
                  >
                    {busy ? "Processing…" : "Process / Reprocess"}
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
