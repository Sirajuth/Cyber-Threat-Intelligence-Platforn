// Typed API client for the CTI backend (Milestone 2: Automated Source Collection).
//
// The browser talks ONLY to this Next.js origin. All backend calls go through the
// same-origin proxy route at /api/backend/*, which the server forwards to the
// FastAPI backend over the internal Docker network (http://backend:8000). The
// backend is never exposed publicly and NEXT_PUBLIC_API_URL is no longer used or
// required. Paths below are relative (same-origin), so no public backend URL or
// credential is embedded in the client bundle.

const API_BASE = "/api/backend";
const V1 = `${API_BASE}/api/v1`;

export interface Paginated<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface Source {
  id: string;
  name: string;
  source_type: string;
  base_url: string | null;
  feed_url: string | null;
  description: string | null;
  status: string;
  reliability_tier: string;
  default_language: string;
  request_timeout_seconds: number;
  max_response_size_bytes: number;
  reliability_score: number;
  collection_interval_minutes: number;
  enabled: boolean;
  last_collected_at: string | null;
  next_collection_time: string | null;
  consecutive_failures: number;
  last_error_code: string | null;
  last_error_time: string | null;
  created_at: string;
  updated_at: string;
}

export interface CollectionRun {
  id: string;
  source_id: string;
  trigger: string;
  status: string;
  scheduled_for: string | null;
  started_at: string | null;
  completed_at: string | null;
  items_discovered: number;
  items_created: number;
  items_updated: number;
  exact_duplicates: number;
  items_failed: number;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface CollectionAttempt {
  id: string;
  attempt_number: number;
  status: string;
  requested_url: string | null;
  final_url: string | null;
  http_status: number | null;
  content_type: string | null;
  response_size_bytes: number | null;
  duration_ms: number | null;
  redirect_count: number;
  error_code: string | null;
  error_message: string | null;
  retryable: boolean;
  started_at: string | null;
  completed_at: string | null;
}

export interface Article {
  id: string;
  title: string;
  url: string | null;
  canonical_url: string | null;
  author: string | null;
  publisher: string | null;
  excerpt: string | null;
  summary: string | null;
  language: string;
  category: string | null;
  status: string;
  word_count: number | null;
  published_at: string | null;
  discovered_at: string;
}

export interface ArticleObservation {
  id: string;
  article_id: string;
  source_id: string | null;
  observed_url: string | null;
  feed_entry_id: string | null;
  first_seen_at: string;
  last_seen_at: string;
  observation_count: number;
}

export interface DuplicateCandidate {
  id: string;
  article_a_id: string;
  article_b_id: string;
  method: string;
  score: number;
  review_state: string;
  created_at: string;
}

export interface FeedCandidate {
  url: string;
  type: string;
  source: string;
}

export interface ResearchTask {
  id: string;
  research_type: string;
  topic: string;
  status: string;
  revision: number;
  language: string;
  created_at: string;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${V1}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText);
    throw new Error(`API ${res.status}: ${text}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  // Sources (Milestone 2 §18)
  listSources: (limit = 20, offset = 0) =>
    request<Paginated<Source>>(`/sources?limit=${limit}&offset=${offset}`),
  createSource: (data: {
    name: string;
    source_type: string;
    feed_url?: string;
    base_url?: string;
    reliability_tier?: string;
    collection_interval_minutes?: number;
    default_language?: string;
  }) => request<Source>("/sources", { method: "POST", body: JSON.stringify(data) }),
  enableSource: (id: string) =>
    request<Source>(`/sources/${id}/enable`, { method: "POST" }),
  pauseSource: (id: string) =>
    request<Source>(`/sources/${id}/pause`, { method: "POST" }),
  collectSource: (id: string) =>
    request<{ run_id: string; status: string; created: boolean }>(
      `/sources/${id}/collect`,
      { method: "POST" },
    ),
  discoverFeed: (url: string) =>
    request<{ url: string; candidates: FeedCandidate[] }>(
      `/sources/discover-feed?url=${encodeURIComponent(url)}`,
      { method: "POST" },
    ),

  // Collection runs (Milestone 2 §18)
  listRuns: (limit = 20, offset = 0) =>
    request<Paginated<CollectionRun>>(
      `/collection-runs?limit=${limit}&offset=${offset}`,
    ),
  getRun: (id: string) => request<CollectionRun>(`/collection-runs/${id}`),
  listRunAttempts: (id: string) =>
    request<Paginated<CollectionAttempt>>(`/collection-runs/${id}/attempts`),
  retryRun: (id: string) =>
    request<{ run_id: string; status: string; created: boolean }>(
      `/collection-runs/${id}/retry`,
      { method: "POST" },
    ),
  cancelRun: (id: string) =>
    request<{ message: string }>(`/collection-runs/${id}/cancel`, { method: "POST" }),

  // Intelligence intake (Milestone 2 §18)
  submitUrl: (url: string) =>
    request<{ run_id: string; status: string; url: string }>(
      "/intelligence/submit-url",
      { method: "POST", body: JSON.stringify({ url }) },
    ),
  manualEntry: (data: {
    title: string;
    url?: string;
    text?: string;
    author?: string;
    publisher?: string;
  }) =>
    request<{ message: string }>("/intelligence/manual-entry", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  // Articles (Milestone 2 §18)
  listArticles: (limit = 20, offset = 0) =>
    request<Paginated<Article>>(`/articles?limit=${limit}&offset=${offset}`),
  listArticlesRaw: (params: URLSearchParams) =>
    request<Paginated<Article>>(`/articles?${params.toString()}`),
  getArticle: (id: string) => request<Article>(`/articles/${id}`),
  listObservations: (id: string) =>
    request<Paginated<ArticleObservation>>(`/articles/${id}/observations`),
  listDuplicateCandidates: (id: string) =>
    request<Paginated<DuplicateCandidate>>(
      `/articles/${id}/duplicate-candidates`,
    ),

  listResearch: (limit = 20, offset = 0) =>
    request<Paginated<ResearchTask>>(`/research?limit=${limit}&offset=${offset}`),
  health: () => fetch(`${API_BASE}/health`).then((r) => r.json()),
};

// ---------------------------------------------------------------------------
// Intelligence Classification & Entity Foundation (Milestone 3)
// ---------------------------------------------------------------------------

export interface Classification {
  id: string;
  article_id: string;
  category: string;
  is_primary: boolean;
  score: number;
  confidence_band: string;
  rule_set_version: number;
  processing_revision: number;
  review_state: string;
  created_at: string;
  evidence?: {
    rule_id: string;
    pattern_id: string | null;
    article_field: string;
    text_span: string;
    weight_contribution: number;
    is_negative: boolean;
  }[];
}

export interface IntelligenceEntity {
  id: string;
  entity_type: string;
  canonical_name: string;
  normalized_name: string;
  description: string | null;
  verification_state: string;
  is_active: boolean;
}

export interface EntityAlias {
  id: string;
  entity_id: string;
  alias_text: string;
  normalized_alias: string;
  alias_type: string;
  verification_state: string;
}

export interface EntityMention {
  id: string;
  article_id: string;
  entity_id: string | null;
  observed_text: string;
  normalized_text: string;
  entity_type: string;
  extraction_method: string;
  occurrence_count: number;
  confidence_band: string;
  review_state: string;
}

export interface Indicator {
  id: string;
  indicator_type: string;
  normalized_value: string;
  review_state: string;
  first_observed_at: string;
  last_observed_at: string;
}

export interface IndicatorObservation {
  id: string;
  indicator_id: string;
  article_id: string;
  observed_value: string;
  appeared_defanged: boolean;
  context: string | null;
  article_field: string;
  occurrence_count: number;
  confidence_band: string;
}

export interface Relationship {
  id: string;
  subject_entity_id: string;
  predicate: string;
  object_entity_id: string | null;
  object_text: string;
  qualifier: string | null;
  source_article_id: string;
  evidence_span: string;
  confidence_band: string;
  review_state: string;
}

export interface ProcessingRun {
  id: string;
  article_id: string;
  processing_identity: string;
  taxonomy_version: number;
  classification_rule_set_version: number;
  extraction_rule_set_version: number;
  pipeline_version: number;
  processing_revision: number;
  state: string;
  started_at: string | null;
  completed_at: string | null;
  result_counts: Record<string, number> | null;
  error_code: string | null;
  error_summary: string | null;
}

export const api3 = {
  // Classification (§22)
  listClassifications: (limit = 20, offset = 0) =>
    request<Paginated<Classification>>(`/classifications?limit=${limit}&offset=${offset}`),
  listArticleClassifications: (articleId: string, includeEvidence = false) =>
    request<Paginated<Classification>>(
      `/articles/${articleId}/classifications?include_evidence=${includeEvidence}`,
    ),
  confirmClassification: (id: string) =>
    request<{ review_state: string }>(`/classifications/${id}/confirm`, { method: "POST" }),
  rejectClassification: (id: string) =>
    request<{ review_state: string }>(`/classifications/${id}/reject`, { method: "POST" }),
  setPrimary: (id: string) =>
    request<{ category: string; is_primary: boolean }>(`/classifications/${id}/set-primary`, {
      method: "POST",
      body: JSON.stringify({}),
    }),

  // Processing (§22)
  listProcessingRuns: (limit = 20, offset = 0) =>
    request<Paginated<ProcessingRun>>(`/processing-runs?limit=${limit}&offset=${offset}`),
  processArticle: (articleId: string) =>
    request<{ run_id: string; state: string; revision: number; reused: boolean }>(
      `/articles/${articleId}/process`,
      { method: "POST" },
    ),
  reprocessArticle: (articleId: string) =>
    request<{ run_id: string; state: string; revision: number; reused: boolean }>(
      `/articles/${articleId}/reprocess`,
      { method: "POST" },
    ),
  retryProcessingRun: (id: string) =>
    request<{ state: string }>(`/processing-runs/${id}/retry`, { method: "POST" }),

  // Entities (§22)
  listEntities: (limit = 20, offset = 0, search?: string, entityType?: string) => {
    const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (search) params.set("search", search);
    if (entityType) params.set("entity_type", entityType);
    return request<Paginated<IntelligenceEntity>>(`/entities?${params.toString()}`);
  },
  createEntity: (data: { entity_type: string; canonical_name: string; description?: string }) =>
    request<IntelligenceEntity>("/entities", { method: "POST", body: JSON.stringify(data) }),
  getEntity: (id: string) => request<IntelligenceEntity>(`/entities/${id}`),
  listAliases: (id: string) => request<Paginated<EntityAlias>>(`/entities/${id}/aliases`),
  addAlias: (id: string, data: { alias_text: string; alias_type: string }) =>
    request<EntityAlias>(`/entities/${id}/aliases`, { method: "POST", body: JSON.stringify(data) }),
  listEntityMentions: (id: string) =>
    request<Paginated<EntityMention>>(`/entities/${id}/mentions`),
  listEntityRelationships: (id: string) =>
    request<Paginated<Relationship>>(`/entities/${id}/relationships`),

  // Mentions (§22)
  listArticleMentions: (articleId: string) =>
    request<Paginated<EntityMention>>(`/articles/${articleId}/entity-mentions`),
  linkMention: (mentionId: string, entityId: string) =>
    request<EntityMention>(`/entity-mentions/${mentionId}/link`, {
      method: "POST",
      body: JSON.stringify({ entity_id: entityId }),
    }),
  rejectMention: (mentionId: string) =>
    request<EntityMention>(`/entity-mentions/${mentionId}/reject`, { method: "POST" }),
  createEntityFromMention: (mentionId: string) =>
    request<EntityMention>(`/entity-mentions/${mentionId}/create-entity`, { method: "POST" }),

  // Indicators (§22)
  listIndicators: (limit = 20, offset = 0, indicatorType?: string) => {
    const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (indicatorType) params.set("indicator_type", indicatorType);
    return request<Paginated<Indicator>>(`/indicators?${params.toString()}`);
  },
  listArticleIndicators: (articleId: string) =>
    request<Paginated<IndicatorObservation>>(`/articles/${articleId}/indicators`),
  confirmIndicator: (id: string) =>
    request<{ review_state: string }>(`/indicators/${id}/confirm`, { method: "POST" }),
  rejectIndicator: (id: string) =>
    request<{ review_state: string }>(`/indicators/${id}/reject`, { method: "POST" }),

  // Relationships (§22)
  listRelationships: (limit = 20, offset = 0) =>
    request<Paginated<Relationship>>(`/relationships?limit=${limit}&offset=${offset}`),
  confirmRelationship: (id: string) =>
    request<{ review_state: string }>(`/relationships/${id}/confirm`, { method: "POST" }),
  rejectRelationship: (id: string) =>
    request<{ review_state: string }>(`/relationships/${id}/reject`, { method: "POST" }),
};

// ---------------------------------------------------------------------------
// Security Advisory & Vulnerability Intelligence (Milestone 4)
// ---------------------------------------------------------------------------

export interface Vulnerability {
  id: string;
  cve_id: string;
  default_cvss_v3_score: number | null;
  default_severity: string | null;
  default_exploitation_state: string | null;
  description: string | null;
  published_at: string | null;
  last_modified_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface CvssRecord {
  id: string;
  cvss_version: string;
  score: number;
  severity: string | null;
  vector_string: string | null;
  source_type: string;
}

export interface AffectedProduct {
  id: string;
  source_type: string;
  vendor: string | null;
  product: string;
  affected_version_expression: string | null;
  fixed_version_expression: string | null;
  cpe_expression: string | null;
}

export interface VulnEvidence {
  id: string;
  source_type: string;
  external_id: string | null;
  severity: string | null;
  exploitation_state: string | null;
  description: string | null;
  observed_at: string | null;
}

export interface KevEntry {
  kev_listed: boolean;
  cve_id?: string;
  vendor_project?: string | null;
  product?: string | null;
  vulnerability_name?: string | null;
  date_added?: string | null;
  due_date?: string | null;
  required_action?: string | null;
  known_ransomware_use?: string | null;
  notes?: string | null;
}

export interface Advisory {
  id: string;
  publisher: string;
  advisory_id: string;
  title: string;
  advisory_type: string | null;
  status: string;
  canonical_vulnerability_id: string | null;
  review_state: string;
  created_at: string;
  updated_at: string;
}

export interface AdvisoryVersion {
  id: string;
  version: number;
  title: string;
  summary: string | null;
  content_hash: string | null;
  published_at: string | null;
  created_at: string;
}

export interface AdvisorySyncRun {
  id: string;
  kind: string;
  scope: string | null;
  status: string;
  attempt: number;
  started_at: string | null;
  completed_at: string | null;
  items_seen: number;
  items_created: number;
  items_updated: number;
  items_failed: number;
  error_code: string | null;
  error_summary: string | null;
}

export const api4 = {
  // Vulnerabilities (§23.1)
  listVulnerabilities: (limit = 20, offset = 0, filters: Record<string, string> = {}) => {
    const params = new URLSearchParams({ limit: String(limit), offset: String(offset), ...filters });
    return request<Paginated<Vulnerability>>(`/vulnerabilities?${params.toString()}`);
  },
  getVulnerabilityByCve: (cve: string) =>
    request<Vulnerability>(`/vulnerabilities/by-cve/${encodeURIComponent(cve)}`),
  getVulnerability: (id: string) => request<Vulnerability>(`/vulnerabilities/${id}`),
  listVulnCvss: (id: string) => request<Paginated<CvssRecord>>(`/vulnerabilities/${id}/cvss`),
  listVulnAffected: (id: string) =>
    request<Paginated<AffectedProduct>>(`/vulnerabilities/${id}/affected-products`),
  listVulnEvidence: (id: string) => request<Paginated<VulnEvidence>>(`/vulnerabilities/${id}/evidence`),
  listVulnConflicts: (id: string) =>
    request<{ vulnerability_id: string; has_conflicts: boolean; conflicts: Record<string, unknown[]> }>(
      `/vulnerabilities/${id}/conflicts`,
    ),
  getVulnKev: (id: string) =>
    request<KevEntry>(`/vulnerabilities/${id}/kev`),
  listVulnAdvisories: (id: string) =>
    request<Paginated<Advisory>>(`/vulnerabilities/${id}/advisories`),

  // Advisories (§23.2)
  listAdvisories: (limit = 20, offset = 0) =>
    request<Paginated<Advisory>>(`/advisories?limit=${limit}&offset=${offset}`),
  manualAdvisoryEntry: (data: {
    publisher: string;
    advisory_id: string;
    title: string;
    summary?: string;
    advisory_type?: string;
    cve_ids?: string[];
    url?: string;
  }) => request<Advisory>("/advisories/manual-entry", { method: "POST", body: JSON.stringify(data) }),
  getAdvisory: (id: string) => request<Advisory>(`/advisories/${id}`),
  listAdvisoryVersions: (id: string) =>
    request<Paginated<AdvisoryVersion>>(`/advisories/${id}/versions`),
  confirmAdvisory: (id: string) =>
    request<{ review_state: string }>(`/advisories/${id}/confirm`, { method: "POST" }),
  rejectAdvisory: (id: string) =>
    request<{ review_state: string }>(`/advisories/${id}/reject`, { method: "POST" }),
  reprocessAdvisory: (id: string) =>
    request<{ review_state: string; reprocess: string }>(`/advisories/${id}/reprocess`, {
      method: "POST",
    }),

  // Sync (§23.3)
  listSyncRuns: (limit = 20, offset = 0) =>
    request<Paginated<AdvisorySyncRun>>(`/advisory-sync/runs?limit=${limit}&offset=${offset}`),
  triggerKevSync: () =>
    request<{ run_id: string; status: string }>("/advisory-sync/cisa-kev", { method: "POST" }),
  triggerNvdSync: (start: string, end: string) =>
    request<{ run_id: string; status: string }>("/advisory-sync/nvd", {
      method: "POST",
      body: JSON.stringify({ start, end }),
    }),
  retrySyncRun: (id: string) =>
    request<{ run_id: string; status: string }>(`/advisory-sync/runs/${id}/retry`, { method: "POST" }),
  cancelSyncRun: (id: string) =>
    request<{ status: string }>(`/advisory-sync/runs/${id}/cancel`, { method: "POST" }),
};

// ---------------------------------------------------------------------------
// Intelligence Research & AI Gateway (Milestone 5)
// ---------------------------------------------------------------------------

export interface ResearchExecution {
  id: string;
  revision: number;
  status: string;
  execution_mode: string;
  language: string;
  provider_profile_id: string | null;
  prompt_template_version: string | null;
  review_state: string;
  started_at: string | null;
  completed_at: string | null;
  error_code: string | null;
  usage: Record<string, unknown> | null;
}

export interface ResearchSynthesis {
  execution_id: string;
  revision: number;
  source: string;
  synthesis: Record<string, unknown>;
  validation_warnings: string[] | null;
}

export interface EvidencePacketItem {
  id: string;
  item_index: number;
  evidence_kind: string;
  publisher: string | null;
  title: string | null;
  excerpt: string | null;
  published_at: string | null;
  citation_key: string;
  rank_score: number;
  source_article_id: string | null;
}

export interface AIProviderProfile {
  id: string;
  display_name: string;
  adapter_type: string;
  base_url: string | null;
  model_identifier: string | null;
  credential_source: "encrypted_database" | "environment_reference";
  // Advanced mode only; null for the default encrypted-database mode.
  credential_reference: string | null;
  secret_configured: boolean;
  // Non-sensitive masked suffix (e.g. "****abcd") for encrypted credentials.
  credential_masked_suffix: string | null;
  credential_rotated_at: string | null;
  enabled: boolean;
  active_for_new_runs: boolean;
  request_timeout_seconds: number;
  maximum_output_tokens: number;
  default_temperature: number;
  data_policy_acknowledged: boolean;
  last_health_status: string | null;
}

export const api5 = {
  // Research execution (§23 research)
  executeResearch: (taskId: string) =>
    request<{ execution_id: string; revision: number; status: string; evidence_count: number; claim_count: number; mode: string }>(
      `/research/${taskId}/execute`,
      { method: "POST" },
    ),
  listExecutions: (taskId: string) =>
    request<Paginated<ResearchExecution>>(`/research/${taskId}/executions`),
  getSynthesis: (taskId: string) =>
    request<ResearchSynthesis>(`/research/${taskId}/synthesis`),
  getEvidence: (taskId: string) =>
    request<Paginated<EvidencePacketItem>>(`/research/${taskId}/evidence`),
  approveResearch: (taskId: string) =>
    request<{ review_state: string }>(`/research/${taskId}/approve`, { method: "POST" }),
  rejectResearch: (taskId: string) =>
    request<{ review_state: string }>(`/research/${taskId}/reject`, { method: "POST" }),

  // AI provider administration (§23, token-protected; token held in memory only)
  listProviders: (adminToken?: string) =>
    request<AIProviderProfile[]>("/ai/providers", {
      headers: adminToken ? { "X-Admin-Token": adminToken } : undefined,
    }),
  createProvider: (data: Record<string, unknown>, adminToken: string) =>
    request<AIProviderProfile>("/ai/providers", {
      method: "POST",
      headers: { "X-Admin-Token": adminToken },
      body: JSON.stringify(data),
    }),
  activateProvider: (id: string, adminToken: string) =>
    request<AIProviderProfile>(`/ai/providers/${id}/activate`, {
      method: "POST",
      headers: { "X-Admin-Token": adminToken },
    }),
  disableProvider: (id: string, adminToken: string) =>
    request<AIProviderProfile>(`/ai/providers/${id}/disable`, {
      method: "POST",
      headers: { "X-Admin-Token": adminToken },
    }),
  testProvider: (id: string, adminToken: string) =>
    request<{
      status: string;
      reason?: string;
      secret_configured: boolean;
      model_identifier: string | null;
    }>(`/ai/providers/${id}/test`, {
      method: "POST",
      headers: { "X-Admin-Token": adminToken },
    }),
  getProvider: (id: string, adminToken?: string) =>
    request<AIProviderProfile>(`/ai/providers/${id}`, {
      headers: adminToken ? { "X-Admin-Token": adminToken } : undefined,
    }),
  updateProvider: (id: string, data: Record<string, unknown>, adminToken: string) =>
    request<AIProviderProfile>(`/ai/providers/${id}`, {
      method: "PATCH",
      headers: { "X-Admin-Token": adminToken },
      body: JSON.stringify(data),
    }),
  // Replace/rotate the provider API key (sent only over the request body / HTTPS).
  rotateApiKey: (id: string, apiKey: string, adminToken: string) =>
    request<AIProviderProfile>(`/ai/providers/${id}/api-key`, {
      method: "PUT",
      headers: { "X-Admin-Token": adminToken },
      body: JSON.stringify({ api_key: apiKey }),
    }),
  // Remove the provider API key.
  removeApiKey: (id: string, adminToken: string) =>
    request<AIProviderProfile>(`/ai/providers/${id}/api-key`, {
      method: "DELETE",
      headers: { "X-Admin-Token": adminToken },
    }),
  // Advanced mode: set/clear an environment credential reference.
  setEnvironmentReference: (
    id: string,
    credentialReference: string | null,
    adminToken: string,
  ) =>
    request<AIProviderProfile>(`/ai/providers/${id}/environment-reference`, {
      method: "PUT",
      headers: { "X-Admin-Token": adminToken },
      body: JSON.stringify({ credential_reference: credentialReference }),
    }),
};

// ---------------------------------------------------------------------------
// Milestone 6 — Report templates and DOCX generation (§23 reports)
// ---------------------------------------------------------------------------

export interface Report {
  id: string;
  research_task_id: string | null;
  template_id: string;
  report_type: string;
  title: string;
  language: string;
  status: string;
  document_revision: number;
  approval_status: string;
  reviewed_by: string | null;
  reviewed_at: string | null;
  review_notes: string | null;
  file_path: string | null;
  publication_date: string | null;
  created_at: string;
  updated_at: string;
  template_version: number;
  template_version_id: string | null;
  generation_identity: string | null;
  human_document_id: string | null;
  classification_marking: string | null;
  handling_instructions: string | null;
  publication_state: string;
  file_size: number | null;
  file_hash: string | null;
}

export interface ReportTemplate {
  id: string;
  name: string;
  report_type: string;
  language: string;
  version: number;
  sections: { type: string; title_key?: string; title?: string }[];
  formatting: Record<string, unknown> | null;
  is_default: boolean;
  is_active: boolean;
  approval_workflow: string;
  description: string | null;
  created_at: string;
  updated_at: string;
  template_state: string;
}

export interface ReportTemplateVersion {
  id: string;
  template_id: string;
  version: number;
  name: string;
  sections: { type: string; title_key?: string; title?: string }[];
  formatting: Record<string, unknown> | null;
  approval_workflow: string;
  description: string | null;
  change_summary: string | null;
  template_state: string;
  created_at: string;
}

export interface ReportDocumentRevision {
  id: string;
  report_id: string;
  revision: number;
  generation_identity: string;
  research_revision_id: string | null;
  template_version: number;
  renderer_version: string;
  document_revision: number;
  input_snapshot_fingerprint: string;
  output_checksum: string | null;
  file_name: string | null;
  mime_type: string | null;
  file_size: number | null;
  page_count_estimate: number | null;
  status: string;
  validation: string;
  provider_metadata: Record<string, unknown> | null;
  generated_at: string | null;
  created_at: string;
}

export interface ReportPreview {
  id: string;
  human_document_id: string | null;
  title: string;
  report_type: string;
  language: string;
  status: string;
  approval_status: string;
  publication_state: string;
  document_revision: number;
  classification_marking: string | null;
  file_name: string | null;
  file_size: number | null;
  page_count_estimate: number | null;
  output_checksum: string | null;
  renderer_version: string | null;
  created_at: string;
}

export const api6 = {
  // Report generation (§10)
  generateReport: (data: {
    template_id: string;
    report_type: string;
    title: string;
    language?: string;
    research_task_id?: string | null;
    refresh?: boolean;
    classification_marking?: string;
    handling_instructions?: string;
  }) => request<Report>("/reports/generate", { method: "POST", body: JSON.stringify(data) }),
  listReports: (limit = 20, offset = 0) =>
    request<Paginated<Report>>(`/reports?limit=${limit}&offset=${offset}`),
  getReport: (id: string) => request<Report>(`/reports/${id}`),
  getReportPreview: (id: string) => request<ReportPreview>(`/reports/${id}/preview`),
  listReportRevisions: (id: string) =>
    request<Paginated<ReportDocumentRevision>>(`/reports/${id}/revisions`),
  retryReport: (id: string) => request<Report>(`/reports/${id}/retry`, { method: "POST" }),
  // Download returns raw bytes; called via an anchor href, not this JSON client.
  downloadUrl: (id: string) => `${V1}/reports/${id}/download`,
  // Template versions (§9)
  listTemplateVersions: (templateId: string) =>
    request<Paginated<ReportTemplateVersion>>(`/report-templates/${templateId}/versions`),
  // Template listing + lifecycle (§11, §37)
  listTemplates: (opts: { report_type?: string; language?: string; limit?: number } = {}) => {
    const params = new URLSearchParams();
    if (opts.report_type) params.set("report_type", opts.report_type);
    if (opts.language) params.set("language", opts.language);
    params.set("limit", String(opts.limit ?? 100));
    return request<Paginated<ReportTemplate>>(`/report-templates?${params.toString()}`);
  },
  validateTemplate: (templateId: string) =>
    request<{ valid: boolean; errors: string[] }>(
      `/report-templates/${templateId}/validate`,
      { method: "POST" },
    ),
  createTemplateVersion: (
    templateId: string,
    data: {
      name: string;
      sections: { type: string; title_key?: string; title?: string }[];
      formatting?: Record<string, unknown> | null;
      change_summary?: string;
      approval_workflow?: string;
    },
  ) =>
    request<ReportTemplate>(`/report-templates/${templateId}/create-version`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
  activateTemplate: (templateId: string) =>
    request<ReportTemplate>(`/report-templates/${templateId}/activate`, { method: "POST" }),
  retireTemplate: (templateId: string) =>
    request<ReportTemplate>(`/report-templates/${templateId}/retire`, { method: "POST" }),
  setDefaultTemplate: (templateId: string) =>
    request<ReportTemplate>(`/report-templates/${templateId}/set-default`, { method: "POST" }),
  exportTemplate: (templateId: string) =>
    request<Record<string, unknown>>(`/report-templates/${templateId}/export`),
};
