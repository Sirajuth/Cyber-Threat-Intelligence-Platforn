# Milestone 3 — Intelligence Classification and Entity Foundation
(captured partially from chat; TRUNCATED at §2. Append remainder.)

Target: OpenCode. Root: /data/cti-platform. Runtime: InstaBox Free.
Architecture: Existing Modular Monolith. Prior: Foundation + Automated Source Collection implemented and tested.

## 1. Continue from Existing Project
Continue from persistent repo state. Do not repeat prior milestones. Do not create a
second project, re-scaffold, reset migrations, delete volumes, or replace working modules.
Baseline includes (verify against repo): FastAPI/SQLAlchemy 2.x/Alembic/PostgreSQL;
Next.js/TypeScript/Tailwind; Redis/Celery worker/Beat; transactional outbox + idempotent
background processing; safe local file storage; source management; RSS/Atom collection;
safe HTML article collection; manual URL submission; manual article entry; scheduled
collection; article provenance/observations; exact duplicate prevention; similarity
duplicate candidates; SSRF protection; collection run/attempt monitoring; Sources/
Intelligence Feed/Jobs frontend pages; automated backend+frontend validation; Docker
Compose; updated docs. Preserve all working behavior.

## 2. Locked Architecture (do not alter)
Modular Monolith; one repository; one FastAPI backend; one Next.js frontend;
PostgreSQL system of record; Redis+Celery async; Celery Beat scheduled; SQLAlchemy 2.x
+ Alembic; UUID PKs; UTC timestamps; PostgreSQL full-text search initially; local
persistent storage; transactional outbox; DB-backed idempotency; Celery at-least-once;
PostgreSQL+Redis private to Docker network; low resource use (4 vCPU/8 GiB); no vector
database; no microservices; no m... [TRUNCATED]
