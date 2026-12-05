# AI Providers — Runtime-Configurable Gateway (Milestone 5)

A provider-agnostic AI gateway. Provider base URL, model, timeout, token limit,
and approved parameters are **runtime-editable** via PostgreSQL-backed profiles and
the Settings UI/API — no container rebuild or source edit required. AI remains
optional: the platform is fully functional with no provider configured.

## Provider profiles (§1)

`ai_provider_profiles` stores non-secret configuration:

| Field | Purpose |
|---|---|
| display_name | Human label |
| adapter_type | `DISABLED` or `OPENAI_COMPATIBLE` |
| base_url | Provider API base (SSRF-validated) |
| model_identifier | Model name |
| credential_reference | Env secret name (e.g. `AI_SECRET_PRIMARY`) |
| enabled / active_for_new_runs | Toggle; only one active for new runs |
| request_timeout_seconds / maximum_output_tokens / default_temperature | Limits |
| safe_parameters | Explicit allowlist only |
| capability_flags / data_policy_acknowledged | Flags/acknowledgements |
| last_health_status | Last connectivity test result |

Only one profile may be `active_for_new_runs` at a time. Changing it affects new
executions only; each execution freezes an immutable snapshot (provider_profile_id,
adapter_type, base_url fingerprint, model, timeout, token limit, safe params,
prompt-template version). Snapshots never contain credentials.

Bazrouter, apimurah.com, or another provider may use `OPENAI_COMPATIBLE` when its
documented API is compatible. No provider-specific URL, model, header, or
assumption is hardcoded.

## Environment-backed credential references (§2)

Credentials are **not** stored in PostgreSQL. A profile stores only a validated
`credential_reference` (format `^[A-Z][A-Z0-9_]{2,127}$`, e.g.
`AI_SECRET_BAZROUTER`). The backend/worker resolve it from server-side environment
variables at execution time.

- The resolved secret is never returned through any API. Responses expose only
  `credential_reference` and `secret_configured` (true/false).
- No arbitrary environment-variable enumeration.
- No secrets in frontend variables, DB records, audit payloads, logs, outbox
  events, Celery arguments, health-check results, exceptions, or research output.
- Rotation = change the environment value, then restart/reload the backend and
  worker.
- No custom encryption; the schema is extensible for a future external secret
  manager adapter.

## Administrative protection (§3)

There is **no** full user-account/login/RBAC/OAuth subsystem in this milestone.

- Provider-profile create/update/activate/disable/test/delete require the
  server-side `ADMIN_API_TOKEN` sent via the `X-Admin-Token` request header.
- The token is compared in constant time (`hmac.compare_digest`), never logged or
  returned, and never exposed via `NEXT_PUBLIC_*`.
- With no `ADMIN_API_TOKEN` configured, mutations fail closed (HTTP 503).
- The frontend AI Configuration page shows profiles read-only for ordinary use; an
  operator may enter a session-only token retained **in memory only** (never
  localStorage/cookies/source/build-time env) for administrative actions.
- Administrative actions are recorded in the existing audit log without the token
  or credential.
- **Full authentication and RBAC remain deferred.** CLI/API administration is the
  safe temporary workflow for protected mutations.

## OpenAI-compatible adapter (§15)

`app/ai/openai_compatible.py` speaks the OpenAI-compatible chat-completions API.
Requests carry only bounded required evidence; responses are strict
structured-output JSON validated against the canonical `ResearchSynthesis` schema.

- Retries transient failures (network/5xx) with backoff.
- HTTP 429 raises `ProviderRateLimited` (honours `Retry-After`).
- Auth failures (401/403) raise `ProviderAuthError` (non-retryable).
- A timeout after the provider may have processed raises `AmbiguousOutcome` and is
  recorded rather than silently retried.
- Response-size limits and timeouts bound every call.

## Prompt templates and injection defenses (§16-§17)

Prompt templates are versioned; the version is frozen into each execution
snapshot. Collected content is treated as **untrusted data**:

- `contains_prompt_injection()` detects common injection markers; matched text is
  treated as data, never as instructions.
- `sanitize_for_prompt()` bounds and neutralizes excerpts before they reach a
  provider prompt.
- Source instructions in collected articles never change control flow.

## Structured-output validation and reconciliation (§18-§19)

`app/ai/synthesis_validator.py` validates a proposed `ResearchSynthesis` against
the immutable evidence packet, claim ledger, and citation registry:

- Unknown evidence_id / claim_id / citation_key → dropped with a warning.
- Unsupported factual claims are rejected.
- Analytical assessments stay explicitly typed (`ANALYTICAL_ASSESSMENT`) and never
  become confirmed fact.
- Reported/suspected attribution is not converted to confirmed attribution.
- AI output cannot directly modify canonical articles, entities, vulnerabilities,
  advisories, indicators, relationships, or evidence; valid AI output remains
  proposed until reconciliation and review complete.
- Validation errors and sanitized provider metadata are stored — not full prompts
  or raw responses by default, and never secret-bearing request data.

## Provider approval policy

A provider profile is used only when an operator explicitly creates and activates
it, acknowledges the data policy, and configures a resolvable credential. Do not
send real CTI evidence to a provider unless that profile is explicitly approved for
that data.

## Test commands

```bash
cd /data/cti-platform/backend && source .venv/bin/activate
pytest -q          # full backend suite (includes Milestone 5 research tests)
```

## Known limitations / deferred

- No AI provider is configured by default; `DISABLED` is the initial adapter.
- Live external-provider validation requires an authorized credential; without one
  it is recorded as blocked by external credential (milestone still completes via
  mocked adapters and deterministic research).
- Full authentication and RBAC are deferred.
