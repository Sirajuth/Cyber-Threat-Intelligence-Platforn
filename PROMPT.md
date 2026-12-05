# MASTER IMPLEMENTATION PROMPT
## Automated Cyber Threat Intelligence Research & Reporting Platform

**Target Coding Agent:** OpenCode  
**Cloud Environment:** InstaBox Free  
**Machine Template:** agent-browser  
**Host OS:** Windows 10  
**Local Access Environment:** WSL2  
**Cloud Runtime:** Linux + Docker Engine + Docker Compose

---

# 1. YOUR ROLE AND MISSION

You are acting as a Senior Software Architect, Senior Full-Stack Developer, Backend Engineer, DevOps Engineer, and Application Security Engineer.

Your responsibility is to autonomously design, implement, test, and document an Automated Cyber Threat Intelligence (CTI) Research & Reporting Platform.

You must work directly inside the existing project workspace and implement actual application files, infrastructure, database schemas, APIs, and frontend components.

Do not merely provide tutorials, architectural suggestions, pseudocode, or isolated code snippets.

Perform the implementation.

Before modifying anything:
- Inspect the existing workspace.
- Identify existing source code, configuration, dependencies, and documentation.
- Preserve existing working functionality.
- Avoid overwriting or deleting existing files without inspection.
- Determine the actual project root.
- Inspect available machine resources before making infrastructure decisions.

Work autonomously wherever possible. Ask questions only when a decision genuinely requires user input.

# 2. PROJECT OVERVIEW

Build an automated Cyber Threat Intelligence platform capable of collecting cybersecurity information, identifying relevant threats, conducting structured intelligence research, and generating professional reports.

The platform must be capable of monitoring and researching:

- Malware and ransomware.
- Cyber threats and attack techniques.
- Advanced Persistent Threats (APT).
- Threat actor groups.
- Cyberattack campaigns.
- Cybersecurity incidents and data breaches.
- AI-driven cyber threats and AI-assisted attack frameworks.
- Vulnerabilities and exploits.
- Security advisories.
- Emerging cybersecurity trends.

The platform must transform fragmented information from news websites, official advisories, cybersecurity vendors, threat intelligence publications, and other trusted sources into structured, traceable, human-readable intelligence.

The primary objective is to produce reports that are:
- Evidence-based.
- Analytically meaningful.
- Accurate and traceable to sources.
- Written in natural, professional language.
- Easy to understand for technical and non-technical readers.
- Professionally formatted and ready for distribution.

The system must not simply summarize articles. It must synthesize information from multiple sources, identify relationships, distinguish confirmed facts from assessments, and produce meaningful intelligence.

# 3. CORE PRODUCT REQUIREMENTS

## 3.1 Automated Intelligence Collection

Support multiple collection methods:

- RSS feeds.
- Official APIs.
- Website-based collection.
- Manually submitted URLs.
- Manual data entry.

Collection must support:
- Scheduled automatic collection.
- Manual collection triggers.
- Source management.
- Collection history.
- Collection status monitoring.
- Error handling and retries.
- Source reliability tracking.
- Article publication and discovery timestamps.

The architecture must allow additional sources to be integrated without redesigning the entire system.

## 3.2 Intelligence Classification

Classify collected information into relevant intelligence categories.

Examples:
- Malware.
- Ransomware.
- APT.
- Threat Actor.
- Cyber Campaign.
- Security Incident.
- Vulnerability.
- Security Advisory.
- AI-Driven Threat.
- General Cybersecurity News.

Classification metadata should include:
- Threat name.
- Threat category.
- Affected organization.
- Affected country or region.
- Industry sector.
- Associated malware.
- Threat actor.
- Attack techniques.
- MITRE ATT&CK references.
- CVE identifiers.
- Publication date.
- Discovery date.
- Source references.

Do not invent information when a source does not provide it. Unknown fields must remain explicitly unknown or unconfirmed.

## 3.3 Intelligence Research

Users must be able to initiate research based on a topic, threat, incident, malware, APT group, campaign, vulnerability, or advisory.

Research parameters:
- Research topic.
- Research category.
- Geographic scope.
- Date range.
- Language.
- Research depth.
- Selected source scope.

Research should combine relevant information from the platform's intelligence database and, when configured, additional trusted external sources.

The research process must:
1. Identify relevant information.
2. Retrieve supporting sources.
3. Extract important facts.
4. Identify relationships between entities.
5. Correlate findings across independent sources.
6. Identify contradictions and information gaps.
7. Distinguish confirmed facts, reported claims, and analytical assessments.
8. Produce structured research results.
9. Preserve source references and evidence.

Research must not fabricate incidents, statistics, attribution, attack techniques, or threat relationships.

## 3.4 Security Advisory Management

Support security advisory research and management.

Relevant information:
- Advisory title.
- Vendor.
- Product.
- Affected versions.
- CVE identifiers.
- CVSS score and severity.
- Vulnerability description.
- Exploitation status.
- Known exploited vulnerability status.
- Patch availability.
- Workaround.
- Mitigation.
- References.

Prioritize authoritative sources such as vendor advisories, CISA, NIST NVD, CERT organizations, and other recognized security authorities.

Distinguish officially confirmed vulnerabilities from information reported by secondary sources.

## 3.5 Automated Report Generation

Generate professional DOCX reports using predefined templates.

Supported report types must be extensible and include:

- Daily Cyber Threat Intelligence Brief.
- Weekly Cyber Threat Intelligence Report.
- Master Cyber Threat Intelligence Report.
- Malware Analysis Report.
- APT Intelligence Report.
- Threat Actor Profile.
- Cyber Campaign Analysis.
- Cybersecurity Incident Report.
- Security Advisory Report.
- Vulnerability Intelligence Report.
- AI-Driven Cyber Threat Research.

Reports must support:
- Indonesian language.
- English language.
- Configurable report templates.
- Configurable document sections.
- Automatically generated tables.
- Statistics and visualizations.
- Source references.
- Publication and reporting dates.
- Document versioning.

Use a predefined default template for each report type.

Users must be able to manage templates and establish default templates before generating documents.

Generated documents must use professional typography, consistent spacing, clear headings, properly formatted tables, page numbering, headers, footers, and references.

Use python-docx for DOCX generation.

Do not create generic documents that merely contain blocks of AI-generated text. The output must resemble a professionally prepared intelligence report.

# 4. HUMAN-CENTERED WRITING REQUIREMENTS

One of the most important requirements is the quality of generated writing.

The system must produce natural, professional, human-readable intelligence reports.

Avoid:
- Repetitive AI-style introductions.
- Excessive generic explanations.
- Unnecessary transitional phrases.
- Repetitive conclusions.
- Unnatural sentence structures.
- Unsupported claims.
- Overly complicated language.
- Excessive bullet points when narrative explanations are more appropriate.

Writing should be:
- Clear.
- Analytical.
- Concise but sufficiently detailed.
- Contextual.
- Natural.
- Consistent in terminology.
- Appropriate for the intended audience.

Technical terms must be explained when necessary.

The system should explain the significance of an incident, why it matters, who may be affected, what the attack means, and what actions should be considered.

The objective is professional writing quality, not deceptive authorship.

# 5. REPORT APPROVAL WORKFLOW

Implement configurable report approval.

Not every report needs manual approval.

Provide configuration determining whether a report type:
- Can be generated and published automatically.
- Requires manual review.
- Requires explicit approval before publication.

Default configuration:

| Report type | Default workflow |
|---|---|
| Daily Brief | Automatic |
| Internal Research Note | Automatic |
| Weekly CTI Report | Review required |
| Master CTI Report | Review required |
| Malware Analysis | Review required |
| APT Intelligence | Review required |
| Campaign Analysis | Review required |
| Incident Report | Review required |
| Security Advisory | Review required |

These are defaults, not hardcoded restrictions.

Maintain separate execution and approval states.

Execution states:
- PENDING
- PROCESSING
- COMPLETED
- FAILED
- CANCELLED

Approval states:
- NOT_REQUIRED
- PENDING_REVIEW
- APPROVED
- REJECTED

# 6. DUPLICATE PREVENTION AND DATA INTEGRITY

Duplicate prevention is a critical system requirement.

Prevent duplicate records and unnecessary repeated processing across articles, entities, research tasks, reports, and advisories.

Do not rely exclusively on Python-level existence checks.

Use database-level unique constraints, indexes, transactions, and idempotency mechanisms.

## 6.1 Article Deduplication

Implement:
- Normalized URL fingerprinting.
- SHA-256 content fingerprinting.
- Similarity-based duplicate candidate detection.

The same article collected from multiple sources should not unnecessarily create duplicate article records.

Different publishers reporting the same incident must remain separate evidence records. Do not discard independent reporting sources.

## 6.2 Entity Deduplication

Use canonical entity identities and aliases.

Examples:
- Malware aliases.
- Threat actor aliases.
- Campaign names.
- Organization names.
- Vulnerability identifiers.

Preserve separate observations and source references.

Do not automatically merge two incidents merely because they share a victim, malware family, or threat actor.

## 6.3 Research Task Deduplication

Create a canonical research fingerprint using:
- Research type.
- Normalized topic.
- Geographic scope.
- Date range.
- Language.
- Research scope.
- Research depth.

Expected behavior:
- Existing pending task: return the existing task.
- Existing processing task: return the existing task.
- Existing completed task: return the existing result unless explicit refresh is requested.
- Failed task: allow retry using the same logical identity.
- Explicit refresh: create a new research revision.

## 6.4 Report Generation Deduplication

Create a unique generation identity based on:
- Research task and revision.
- Report type.
- Language.
- Template ID.
- Template version.
- Document revision.

If the same report generation is requested again, return the existing generation instead of generating another document.

Explicit regeneration must create a new document revision.

## 6.5 Advisory Deduplication

Use canonical advisory identities based on:
- CVE identifier.
- Vendor.
- Product and affected version scope.
- Advisory type.
- Language.

Different sources discussing the same advisory should enrich the same canonical advisory record while preserving individual source references.

For advisories without a CVE, use the vendor bulletin identifier and product scope.

Material changes in patch availability, affected versions, or advisory status must create a new advisory version.

## 6.6 Safe Processing and Retry

Use a transactional outbox pattern to persist generation requests and associated events atomically before background processing.

Workers must:
- Check existing generation state.
- Avoid processing completed generations again.
- Handle repeated task delivery safely.
- Use consistent generation identities.
- Record processing attempts.
- Handle failures without corrupting existing documents.

Celery provides at-least-once task delivery. Do not claim exactly-once execution.

For DOCX generation:
1. Generate to a temporary file.
2. Validate the output.
3. Atomically move it to the final destination.
4. Update database state.

External AI API requests may time out after the provider has already processed a request. Use provider-supported idempotency keys where available and reconcile ambiguous outcomes before blindly retrying.

Do not promise universal exactly-once API execution.

# 7. TECHNICAL ARCHITECTURE

Use a Modular Monolith architecture.

Do not introduce microservices unless there is a demonstrated technical requirement.

## 7.1 Backend

- Python.
- FastAPI.
- SQLAlchemy 2.x.
- Alembic.
- Pydantic.
- Celery.

## 7.2 Frontend

- Next.js.
- TypeScript.
- Tailwind CSS.

## 7.3 Database

- PostgreSQL.
- UUID primary keys.
- UTC timestamps.
- JSONB only for genuinely flexible metadata.
- Appropriate foreign keys, unique constraints, and indexes.

## 7.4 Background Processing

- Celery workers.
- Redis broker.
- Celery Beat scheduler.

Use background tasks for:
- Scheduled collection.
- Article processing.
- Classification.
- Research execution.
- Report generation.
- Advisory synchronization.

Long-running processes must not block normal API requests.

## 7.5 Document Generation

- python-docx.
- Reusable document components.
- Versioned report templates.
- Configurable sections.
- Tables and charts.
- References and citations.

## 7.6 Search

Initially use PostgreSQL full-text search.

Do not introduce a vector database in the initial implementation.

Keep the architecture extensible if semantic search becomes necessary in a later phase.

# 8. AI INTEGRATION ARCHITECTURE

The AI provider for the CTI application has not yet been selected.

Do not arbitrarily select a provider or integrate an API key for a provider without explicit authorization.

Implement a provider-independent AI service interface.

The architecture should support a single selected provider and model for:
- Classification.
- Entity extraction.
- Intelligence analysis.
- Research synthesis.
- Report writing.
- Content validation.

Important restrictions:
- One provider and one model at a time once configured.
- No parallel multi-model execution.
- No multi-agent architecture.
- No LangGraph.
- No AI orchestration framework.
- No unnecessary local LLM infrastructure.

Implement sequential application-level workflows using ordinary Python services.

For the current Foundation milestone, implement only the interface and configuration structure. Do not integrate an actual CTI AI provider until one has been selected.

IMPORTANT DISTINCTION:

OpenCode is the coding agent used to develop this application. Its model/provider configuration is independent of the future AI provider configuration inside the CTI application.

Do not reuse OpenCode credentials as CTI application credentials.

Do not expose coding agent credentials to application containers or the frontend.

# 9. DATABASE FOUNDATION

Create a maintainable relational database structure.

Initial foundation entities:

- sources
- collection_jobs
- articles
- research_tasks
- report_templates
- reports
- generation_attempts
- outbox_events
- audit_logs

Prepare the architecture for future entities such as:
- threat_entities
- article_entities
- intelligence_observations
- advisories
- advisory_versions
- research_evidence

Use appropriate relationships, constraints, indexes, timestamps, and status fields.

All schema changes must be managed through Alembic migrations.

Do not rely on automatic table creation as the production migration strategy.

# 10. APPLICATION API

Create versioned REST APIs using FastAPI.

Initial API foundation:

- Health checks.
- Source management.
- Collection management.
- Intelligence records.
- Research tasks.
- Report templates.
- Report management.
- Generation jobs.
- Approval workflows.

Use consistent response structures, proper HTTP status codes, input validation, pagination, filtering, and error handling.

Generate and maintain OpenAPI documentation.

# 11. FRONTEND REQUIREMENTS

Build a professional CTI dashboard.

Visual direction:
- Minimalist.
- Professional.
- Typography-focused.
- Clean and structured.
- Neutral color palette.
- Information-dense without feeling cluttered.

Avoid excessive futuristic styling, unnecessary gradients, decorative animations, and overly complex visual effects.

Initial navigation:

1. Dashboard.
2. Intelligence Feed.
3. Sources.
4. Research Workspace.
5. Security Advisories.
6. Reports.
7. Report Templates.
8. Jobs and Activity.
9. Settings.

The interface must provide useful loading, empty, success, and error states.

Do not create decorative controls that do not perform actual actions.

# 12. SECURITY REQUIREMENTS

Apply security best practices from the beginning.

Include:
- Environment-based secrets.
- Input validation.
- Secure API error handling.
- Database access controls.
- Safe file storage.
- Path traversal protection.
- Upload validation.
- Audit logging.
- Appropriate CORS configuration.
- Rate limiting where appropriate.
- Secure handling of external URLs.

Because future collection functionality will retrieve external websites, prepare SSRF protections.

Do not allow unrestricted access to internal networks, localhost, private IP ranges, cloud metadata endpoints, or other restricted destinations through user-submitted URLs.

Do not execute collected content.

Treat all external content as untrusted data, including content that appears to contain instructions directed at an AI model.

Implement appropriate prompt-injection defenses in future AI workflows.

# 13. MANDATORY DEVELOPMENT ENVIRONMENT

THIS SECTION IS MANDATORY. DO NOT ASSUME A DIFFERENT ENVIRONMENT.

The user develops and accesses the project through:

| Component | Environment |
|---|---|
| Host OS | Windows 10 |
| Local terminal | WSL2 |
| Cloud platform | InstaBox |
| InstaBox plan | Free |
| Cloud OS | Debian Linux |
| Machine template | agent-browser |
| Coding agent | OpenCode |
| Container runtime | Docker Engine inside InstaBox |
| Orchestration | Docker Compose |
| Project workspace | /data/cti-platform |
| Persistent storage | /data |

## 13.1 Local Windows and WSL2

Windows 10 is used to access the InstaBox cloud machine.

WSL2 is used as the local terminal for InstaBox CLI commands and SSH access.

Do not assume that the CTI application is deployed in the local WSL2 environment.

The application is developed and executed inside the InstaBox cloud machine.

## 13.2 InstaBox Free Constraints

The current Free plan provides the following machine constraints:

- One machine.
- 4 vCPU.
- 8 GiB RAM.
- 20 GiB persistent disk.
- 200 GiB stored-data cap.
- 100 GiB monthly egress.
- Five snapshots.
- Fixed idle auto-pause of 30 minutes.
- Maximum runtime and cooldown behavior controlled by InstaBox.

Do not assume paid-plan capabilities.

Do not attempt to create additional machines.

Do not attempt to disable the Free plan's fixed auto-pause or maximum runtime.

The machine can pause automatically. Its persistent files remain available when resumed.

The Free plan also has maximum-runtime and cooldown behavior. Plan long-running implementation tasks accordingly.

Do not rely on an uninterrupted coding session or uninterrupted public application availability.

If a machine pauses:
- Resume or reconnect using supported InstaBox commands.
- Check whether the previous OpenCode session is still available.
- Inspect Git status and running services.
- Continue from the latest completed milestone.
- Do not blindly repeat operations that may already have completed.

The project must be recoverable after pause, resume, stop, or start.

## 13.3 InstaBox Template

Use the existing `agent-browser` template.

It provides the expected development environment, including:
- Debian Linux.
- Docker Engine.
- Docker Compose.
- Node.js.
- npm and pnpm.
- Python.
- Git.
- OpenCode.

Do not install duplicate runtimes without checking the existing environment.

Before installing anything, inspect:
- Installed versions.
- PATH.
- Existing binaries.
- Available disk.
- Available memory.

## 13.4 OpenCode Requirements

OpenCode is the only coding agent selected for this project.

Do not assume Claude Code or Codex is the active agent.

Check the installed OpenCode version:

`opencode --version`

Use OpenCode from the project directory.

The user is responsible for selecting and authenticating an available OpenCode model/provider.

Do not assume InstaBox Free provides unlimited AI model usage.

Do not hardcode API keys.

Do not place credentials in source files, Docker images, Git repositories, or frontend environment variables.

## 13.5 Project and Persistent Storage

The project root must be:

`/data/cti-platform`

Use `/data` for:
- Project source files.
- Local application storage.
- Uploaded files.
- Generated reports.
- Persistent application data.
- Relevant backups and snapshots where appropriate.

The machine has a limited root disk and persistent disk.

Inspect Docker's actual storage configuration before making changes.

Avoid filling the root filesystem with unnecessary build artifacts, dependency caches, Docker images, or temporary files.

Do not blindly relocate Docker's data root. Inspect the existing Docker daemon configuration and validate any storage change before applying it.

Do not store important application data exclusively in:
- `/tmp`.
- Ephemeral process memory.
- Container writable layers.
- Temporary build directories.

Use named Docker volumes or carefully configured persistent mounts, and validate that critical data survives machine lifecycle operations.

## 13.6 Resource-Aware Docker Configuration

The machine has only 4 vCPU and 8 GiB RAM.

Design Docker Compose for resource efficiency.

Initial service architecture:
- PostgreSQL.
- Redis.
- FastAPI backend.
- Celery worker.
- Celery Beat.
- Next.js frontend.

Important:
- Do not allocate the entire machine memory to containers.
- Reserve sufficient memory for Debian, OpenCode, Docker, and system processes.
- Start with conservative container resource limits.
- Use a single Celery worker process initially.
- Use low task concurrency.
- Avoid multiple simultaneous frontend builds.
- Avoid unnecessary background services.
- Avoid local LLM containers.
- Avoid vector database infrastructure.
- Avoid excessive Docker image layers and unused dependencies.

Use health checks and service dependencies.

Make resource limits configurable and validate Compose compatibility with the installed Docker Compose version.

The application should remain functional within the available resource budget.

## 13.7 Network and Public Access

The application must be accessible from the user's Windows browser through InstaBox's supported public-port functionality.

Initial expected ports:
- Frontend: 3000.
- Backend: 8000.

PostgreSQL and Redis must remain internal to the Docker network.

Do not publish database or Redis ports publicly.

Configure the application to bind to `0.0.0.0` inside its container where necessary.

Use the supported InstaBox public-port feature to expose the frontend and, if needed, the API.

Do not assume a permanent public URL or 24/7 availability.

## 13.8 Development and Deployment Documentation

All setup instructions must be specific to:

Windows 10 + WSL2 + InstaBox Free + OpenCode + Docker Engine inside InstaBox.

Document:
- How to access the machine.
- How to enter the project directory.
- How to launch OpenCode.
- How to start and stop Docker Compose.
- How to inspect containers.
- How to execute migrations.
- How to inspect logs.
- How to resume development after an automatic pause.
- How to access the application from Windows.
- How to preserve and recover application data.

Do not provide deployment instructions that assume Docker Desktop or a local Windows Docker daemon.

# 14. IMPLEMENTATION SCOPE AND MILESTONES

Do not attempt to implement every feature in one uncontrolled development cycle.

Implement the project incrementally.

## CURRENT MILESTONE: FOUNDATION IMPLEMENTATION

The immediate objective is to deliver a functional application foundation.

### Backend
- FastAPI project structure.
- Configuration management.
- Database connection.
- SQLAlchemy models.
- Alembic migrations.
- Initial database entities.
- API routers.
- Health checks.
- Error handling.
- Logging.

### Infrastructure
- Docker Compose.
- PostgreSQL.
- Redis.
- Celery worker.
- Celery Beat.
- Persistent storage.
- Environment configuration.
- Resource-aware container configuration.

### Processing Foundation
- Outbox event structure.
- Idempotency foundation.
- Background task registration.
- Generation state management.
- Safe local file storage.

### Frontend
- Next.js project structure.
- Application layout.
- Navigation.
- Dashboard foundation.
- API integration.
- Loading and error states.
- Responsive design.

### Documentation
- README.md.
- ARCHITECTURE.md.
- DATABASE.md.
- API.md.
- DEVELOPMENT.md.

## DEFERRED MILESTONES

Do not prematurely implement these features in the current milestone:

1. Full automated source collection.
2. Advanced article extraction.
3. Threat entity correlation.
4. AI provider integration.
5. AI-driven intelligence research.
6. Automated DOCX report generation.
7. Advanced security advisory synchronization.
8. Advanced analytics and visualization.
9. Notifications and distribution integrations.

The foundation must be designed so these modules can be added without major architectural restructuring.

# 15. TESTING REQUIREMENTS

Create automated tests for the implemented foundation.

At minimum, test:

- Application startup.
- Health endpoints.
- Database connectivity.
- Database migrations.
- CRUD operations for initial entities.
- API validation.
- Unique constraints.
- Idempotent request handling.
- Outbox event persistence.
- Background task registration.
- File storage safety.
- Frontend build.
- Docker Compose configuration.

Do not claim a test passed unless it was actually executed and its result was verified.

Clearly report tests that could not be executed and explain why.

# 16. ENGINEERING QUALITY

Follow these principles:
- Clean and maintainable code.
- Modular application structure.
- Separation of concerns.
- Type hints.
- Consistent naming.
- Reusable services.
- Explicit configuration.
- Structured logging.
- Meaningful error handling.
- Database transaction integrity.
- Secure defaults.
- Avoid unnecessary dependencies.

Do not:
- Build a monolithic file containing the entire application.
- Hardcode credentials.
- Hardcode machine-specific paths.
- Add unnecessary frameworks.
- Introduce microservices without justification.
- Add unused abstractions.
- Create mock functionality and present it as complete functionality.
- Leave critical implementation details as TODO comments.

# 17. EXECUTION WORKFLOW

Follow this implementation sequence.

## PHASE 1 — WORKSPACE INSPECTION

- Inspect the existing InstaBox workspace.
- Verify the actual project root.
- Inspect existing files and dependencies.
- Verify the Debian environment.
- Verify OpenCode.
- Verify Docker Engine and Docker Compose.
- Inspect CPU, memory, root disk, and persistent disk.
- Inspect existing Docker storage configuration.
- Identify potential conflicts before modifying anything.

Do not create a second project in an unrelated directory.

## PHASE 2 — BACKEND FOUNDATION

- Create or update the FastAPI application.
- Establish configuration management.
- Implement database connectivity.
- Create SQLAlchemy models.
- Configure Alembic.
- Implement initial API routers.
- Add logging and error handling.

## PHASE 3 — INFRASTRUCTURE

- Configure Docker Compose.
- Configure PostgreSQL and Redis.
- Configure Celery workers and scheduler.
- Configure persistent storage.
- Configure internal service networking.
- Apply resource-aware service limits.
- Validate service networking and health checks.

## PHASE 4 — INTEGRITY AND PROCESSING

- Implement outbox infrastructure.
- Implement idempotency mechanisms.
- Implement generation state management.
- Implement safe local file storage.
- Add appropriate tests.

## PHASE 5 — FRONTEND FOUNDATION

- Implement Next.js application structure.
- Build navigation and dashboard.
- Integrate initial backend APIs.
- Implement application states and responsive layouts.
- Validate the production frontend build.

## PHASE 6 — FINAL VALIDATION AND DOCUMENTATION

- Execute backend tests.
- Execute frontend tests and build.
- Validate migrations.
- Validate Docker Compose.
- Verify container health.
- Verify Windows host access through InstaBox public ports.
- Verify persistent data behavior.
- Write and update documentation.
- Report actual resource consumption and known limitations.

Do not skip validation merely to finish faster.

## Phase Execution Rules

The six phases must be executed sequentially.

At the end of every phase:
1. Summarize the actual implementation.
2. Run relevant validation.
3. Record completed work.
4. Update project documentation where necessary.
5. Preserve a recoverable project state.
6. Identify any blockers.
7. Continue to the next phase when validation permits.

If InstaBox pauses or interrupts a session, resume from the latest verified phase and inspect the actual workspace before continuing.

Do not restart completed work unnecessarily.

Do not claim a phase is complete when its validation has failed.

# 18. FINAL DELIVERY REQUIREMENTS

At the end of implementation, provide a concise but complete engineering report containing:

1. Project structure created or modified.
2. Architecture implemented.
3. Database entities and migrations.
4. API endpoints implemented.
5. Frontend pages and components implemented.
6. Docker services configured.
7. Actual commands used for deployment.
8. Test results.
9. Resource usage and storage observations.
10. Known limitations.
11. Features not yet implemented.
12. Any blocking issues requiring user intervention.
13. Instructions for starting, stopping, and restarting the application.
14. Instructions for recovering work after an InstaBox pause or interruption.

Clearly distinguish between:
- Implemented and tested.
- Implemented but not fully tested.
- Not implemented.
- Blocked by external requirements.

Never claim that an unimplemented feature is functional.

---

# FINAL INSTRUCTION

Your immediate task is to implement the Foundation Milestone of this Automated Cyber Threat Intelligence Research & Reporting Platform.

Work directly in:

`/data/cti-platform`

The selected coding agent is OpenCode.

The selected development environment is InstaBox Free using the agent-browser template.

The local access environment is Windows 10 + WSL2.

The cloud runtime is Debian Linux with Docker Engine and Docker Compose.

Respect all Free plan resource and lifecycle limitations.

Do not assume Docker Desktop, do not assume a local Windows Docker daemon, and do not assume paid InstaBox capabilities.

Do not ask the user to manually create application files when you can perform the implementation yourself.

Make reasonable engineering decisions within the constraints defined above.

Keep the architecture extensible, the implementation secure, the resource consumption controlled, and the code maintainable.

The expected result is a working, tested, documented application foundation that can be extended in subsequent milestones into a complete automated Cyber Threat Intelligence research and reporting platform.