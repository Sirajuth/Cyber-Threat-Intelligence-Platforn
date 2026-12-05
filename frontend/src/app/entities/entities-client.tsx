"use client";

import { useCallback, useEffect, useState } from "react";
import {
  api3,
  type EntityAlias,
  type EntityMention,
  type IntelligenceEntity,
  type Relationship,
} from "@/lib/api";
import { EmptyState, LoadingView } from "@/components/StateViews";

const PAGE_SIZE = 20;

const VERIFY_STYLES: Record<string, string> = {
  candidate: "bg-yellow-100 text-yellow-800",
  confirmed: "bg-green-100 text-green-800",
  rejected: "bg-red-100 text-red-800",
};

export function EntitiesClient() {
  const [items, setItems] = useState<IntelligenceEntity[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [search, setSearch] = useState("");
  const [entityType, setEntityType] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [selected, setSelected] = useState<IntelligenceEntity | null>(null);
  const [aliases, setAliases] = useState<EntityAlias[]>([]);
  const [mentions, setMentions] = useState<EntityMention[]>([]);
  const [relationships, setRelationships] = useState<Relationship[]>([]);
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({ entity_type: "tool", canonical_name: "" });
  const [aliasForm, setAliasForm] = useState({ alias_text: "", alias_type: "common_alias" });

  const load = useCallback((currentOffset: number) => {
    setLoading(true);
    setError(null);
    api3
      .listEntities(PAGE_SIZE, currentOffset, search || undefined, entityType || undefined)
      .then((p) => {
        setItems(p.items);
        setTotal(p.total);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"))
      .finally(() => setLoading(false));
  }, [search, entityType]);

  useEffect(() => {
    load(offset);
  }, [load, offset]);

  async function openEntity(entity: IntelligenceEntity) {
    setSelected(entity);
    setAliases([]);
    setMentions([]);
    setRelationships([]);
    try {
      const [a, m, r] = await Promise.all([
        api3.listAliases(entity.id),
        api3.listEntityMentions(entity.id),
        api3.listEntityRelationships(entity.id),
      ]);
      setAliases(a.items);
      setMentions(m.items);
      setRelationships(r.items);
    } catch {
      /* detail sections are best-effort */
    }
  }

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy("create");
    try {
      await api3.createEntity(form);
      setForm({ entity_type: "tool", canonical_name: "" });
      setShowCreate(false);
      load(0);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Create failed");
    } finally {
      setBusy(null);
    }
  }

  async function handleAddAlias(e: React.FormEvent) {
    e.preventDefault();
    if (!selected) return;
    setError(null);
    setBusy("alias");
    try {
      await api3.addAlias(selected.id, aliasForm);
      setAliasForm({ alias_text: "", alias_type: "common_alias" });
      const a = await api3.listAliases(selected.id);
      setAliases(a.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Add alias failed");
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-semibold tracking-tight">Entity Explorer</h1>
        <button
          onClick={() => setShowCreate((v) => !v)}
          className="rounded bg-surface-900 px-3 py-1.5 text-sm text-white hover:bg-surface-800"
        >
          {showCreate ? "Cancel" : "New entity"}
        </button>
      </div>

      {error && (
        <div className="rounded border border-red-200 bg-red-50 p-2 text-sm text-red-700">
          {error}
        </div>
      )}

      {showCreate && (
        <form
          onSubmit={handleCreate}
          className="grid gap-3 rounded-lg border border-surface-200 bg-white p-4 sm:grid-cols-2"
        >
          <label className="text-sm">
            <span className="mb-1 block font-medium">Type</span>
            <select
              value={form.entity_type}
              onChange={(e) => setForm({ ...form, entity_type: e.target.value })}
              className="w-full rounded border border-surface-300 px-2 py-1"
            >
              <option value="tool">Tool</option>
              <option value="malware">Malware</option>
              <option value="ransomware">Ransomware</option>
              <option value="threat_actor">Threat actor</option>
              <option value="apt_group">APT group</option>
              <option value="organization">Organization</option>
              <option value="product">Product</option>
              <option value="vulnerability">Vulnerability</option>
            </select>
          </label>
          <label className="text-sm">
            <span className="mb-1 block font-medium">Canonical name</span>
            <input
              required
              value={form.canonical_name}
              onChange={(e) => setForm({ ...form, canonical_name: e.target.value })}
              className="w-full rounded border border-surface-300 px-2 py-1"
            />
          </label>
          <div className="sm:col-span-2">
            <button
              type="submit"
              disabled={busy === "create"}
              className="rounded bg-surface-900 px-3 py-1.5 text-sm text-white disabled:opacity-50"
            >
              {busy === "create" ? "Creating..." : "Create"}
            </button>
          </div>
        </form>
      )}

      <div className="flex flex-wrap gap-2">
        <input
          placeholder="Search entities…"
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setOffset(0);
          }}
          className="flex-1 rounded border border-surface-300 px-2 py-1 text-sm"
        />
        <select
          value={entityType}
          onChange={(e) => {
            setEntityType(e.target.value);
            setOffset(0);
          }}
          className="rounded border border-surface-300 px-2 py-1 text-sm"
        >
          <option value="">All types</option>
          <option value="tool">Tool</option>
          <option value="malware">Malware</option>
          <option value="ransomware">Ransomware</option>
          <option value="threat_actor">Threat actor</option>
          <option value="apt_group">APT group</option>
          <option value="organization">Organization</option>
          <option value="product">Product</option>
          <option value="vulnerability">Vulnerability</option>
        </select>
      </div>

      {loading ? (
        <LoadingView />
      ) : items.length === 0 ? (
        <EmptyState
          title="No entities yet"
          hint="Entities are created from reviewed mentions or manually."
        />
      ) : (
        <>
          <div className="overflow-x-auto rounded-lg border border-surface-200 bg-white">
            <table className="w-full text-sm">
              <thead className="bg-surface-100 text-left text-surface-700">
                <tr>
                  <th className="px-3 py-2 font-medium">Name</th>
                  <th className="px-3 py-2 font-medium">Type</th>
                  <th className="px-3 py-2 font-medium">Verification</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-surface-200">
                {items.map((e) => (
                  <tr
                    key={e.id}
                    onClick={() => openEntity(e)}
                    className="cursor-pointer hover:bg-surface-50"
                  >
                    <td className="px-3 py-2 font-medium">{e.canonical_name}</td>
                    <td className="px-3 py-2">{e.entity_type}</td>
                    <td className="px-3 py-2">
                      <span
                        className={`rounded px-1.5 py-0.5 text-xs ${
                          VERIFY_STYLES[e.verification_state] ?? "bg-gray-100"
                        }`}
                      >
                        {e.verification_state}
                      </span>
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

      {selected && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="max-h-[85vh] w-full max-w-2xl overflow-y-auto rounded-lg bg-white p-6">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-lg font-semibold">{selected.canonical_name}</h2>
              <button
                onClick={() => setSelected(null)}
                className="rounded border border-surface-300 px-2 py-0.5 text-sm"
              >
                Close
              </button>
            </div>

            <p className="mb-4 text-sm text-surface-700">
              {selected.entity_type} · {selected.verification_state}
            </p>

            <h3 className="mb-1 font-medium">Aliases</h3>
            <form onSubmit={handleAddAlias} className="mb-2 flex gap-2">
              <input
                required
                placeholder="Alias text"
                value={aliasForm.alias_text}
                onChange={(e) => setAliasForm({ ...aliasForm, alias_text: e.target.value })}
                className="flex-1 rounded border border-surface-300 px-2 py-1 text-sm"
              />
              <select
                value={aliasForm.alias_type}
                onChange={(e) => setAliasForm({ ...aliasForm, alias_type: e.target.value })}
                className="rounded border border-surface-300 px-2 py-1 text-sm"
              >
                <option value="common_alias">Common</option>
                <option value="acronym">Acronym</option>
                <option value="official_name">Official</option>
                <option value="former_name">Former</option>
              </select>
              <button
                type="submit"
                disabled={busy === "alias"}
                className="rounded bg-surface-900 px-2 py-1 text-sm text-white disabled:opacity-50"
              >
                Add
              </button>
            </form>
            <ul className="mb-4 space-y-1 text-sm">
              {aliases.map((a) => (
                <li key={a.id} className="rounded border border-surface-200 p-2">
                  {a.alias_text} <span className="text-xs text-surface-700">({a.alias_type})</span>
                </li>
              ))}
              {aliases.length === 0 && (
                <li className="text-surface-700">No aliases.</li>
              )}
            </ul>

            <h3 className="mb-1 font-medium">Mentions ({mentions.length})</h3>
            <ul className="mb-4 space-y-1 text-sm">
              {mentions.slice(0, 5).map((m) => (
                <li key={m.id} className="rounded border border-surface-200 p-2">
                  {m.observed_text} <span className="text-xs text-surface-700">×{m.occurrence_count}</span>
                </li>
              ))}
              {mentions.length === 0 && (
                <li className="text-surface-700">No mentions.</li>
              )}
            </ul>

            <h3 className="mb-1 font-medium">Relationships ({relationships.length})</h3>
            <ul className="space-y-1 text-sm">
              {relationships.slice(0, 5).map((r) => (
                <li key={r.id} className="rounded border border-surface-200 p-2">
                  {r.predicate} → {r.object_text}
                  {r.qualifier && (
                    <span className="text-xs text-surface-700"> ({r.qualifier})</span>
                  )}
                </li>
              ))}
              {relationships.length === 0 && (
                <li className="text-surface-700">No relationships.</li>
              )}
            </ul>
          </div>
        </div>
      )}
    </div>
  );
}
