# Milestone 5 — Intelligence Research, Evidence Synthesis, Runtime-Configurable AI Gateway
(Captured from chat. TRUNCATED at §4 synthesis contract; append remainder.)

## Authoritative decisions (resolve the 4 blockers)

### 1. PROVIDER PROFILE STORAGE
Store non-secret, runtime-editable provider configuration in PostgreSQL.
Provider profile fields: display_name, adapter_type, base_url, model_identifier,
credential_reference, enabled, active_for_new_runs, request_timeout_seconds,
maximum_output_tokens, default_temperature, safe optional params (explicit allowlist),
capability flags, data-policy acknowledgements, last health-check status, created_at,
updated_at. Editable at runtime via backend APIs + Settings UI; no rebuild/redeploy.
Only ONE profile active_for_new_runs at a time. Changing active profile/model affects
new executions only. Every research execution stores an IMMUTABLE snapshot:
provider_profile_id, adapter_type, adapter_version, base_url fingerprint,
model_identifier, timeout, output-token limit, safe generation params, prompt-template
version. NO credentials/plaintext keys/auth headers in snapshots.
Initial adapter types: DISABLED, OPENAI_COMPATIBLE. No hardcoded provider URLs/models/headers.

### 2. CREDENTIAL STORAGE
Environment-backed secret references. NO plaintext/encrypted creds in PostgreSQL.
Profile stores only validated credential_reference, e.g. AI_SECRET_BAZROUTER.
Backend+worker resolve from server-side env at execution time.
- credential_reference strict format ^[A-Z][A-Z0-9_]{2,127}$
- no arbitrary env enumeration
- never return resolved secret via API
- no secrets in frontend vars, DB, audit, logs, outbox, Celery args, health, exceptions, output
- API exposes only credential_reference + secret_configured true/false
- rotation = change env value + restart/reload
- no custom encryption; schema extensible for future external secret manager

### 3. AUTHORIZED OPERATOR ACCESS
NO full user-account/login/RBAC/OAuth/identity subsystem in M5.
Add env-backed ADMIN_API_TOKEN; backend-only admin request header; constant-time
compare; never via NEXT_PUBLIC; never logged/returned. Require for create/update/
activate/disable/test/delete provider profiles and admin AI config actions. Ordinary
research retrieval must NOT require token unless existing policy. Frontend admin
actions may use session-only operator token (in-memory only, not localStorage/DB/
cookies/source/build-time public env). If no secure frontend flow, implement+test
protected backend APIs, show AI Settings read-only for ordinary use, document CLI/API
as safe temporary workflow. Record admin actions in audit log without token/cred.
Full auth+RBAC deferred.

### 4. CONCRETE SYNTHESIS OUTPUT CONTRACT
One canonical ResearchSynthesis schema shared by deterministic and AI-assisted
synthesis. schema_version "1.0", research_revision_id UUID, language en|id, title,
executive_overview{text,citation_keys}, key_findings[{finding_id FND-001,title,text,
claim_ids,evidence_ids,citation_keys,confidence HIGH|MEDIUM|LOW|INSUFFICIENT}],
timeline[{occurred_at,date_precision EXACT|DAY|MONTH|YEAR|UNKNOWN,description,
claim_ids,evidence_ids,citation_keys}], entities[{entity_id,observed_name,
entity_type,role,claim_ids,evidence_ids}], vulnerabilities[{vulnerability_id,
canonical_identifier,claim_ids,evidence_ids,citation_keys}],
contradictions[{contradiction_id,description,claim_ids,evidence_ids,
resolution_state OPEN|RESOLVED|UNRESOLVED}], information_gaps[{gap_id,gap_type,
description,importance HIGH|MEDIUM|LOW,status OPEN|CLOSED}],
analytical_assessments[{assessment_id ASM-001,text,claim_ids,evidence_ids,
citation_keys,confidence ... [TRUNCATED]
