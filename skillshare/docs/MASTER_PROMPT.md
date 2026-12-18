# SkillShare Master Specification — Implementation Status

This document maps the supplied SkillShare specification to the current Django REST Framework + React/Bootstrap application. Existing API paths remain available, SQLite remains the default when `DB_NAME` is unset, and MySQL is selected through the existing database environment variables.

## Engineering invariants in the implementation

- API serializers/services enforce authentication, ownership, participant access, request transitions, validation, throttling, and staff-only actions.
- Public skill cards and public profiles expose only visibility-controlled city/area and coarse geohash/radius data; the legacy profile location remains owner-only.
- Request transitions, signup grants, credit settlement, event/circle capacity changes, and audit writes use database transactions where supported.
- Time-credit records are append-only by application design, ledger settlement and staff adjustment keys are idempotent, and staff decisions are not automated by the risk score.
- The original Asha/Ravi workflow and existing `/api/` paths are retained.

## Implemented capabilities

### Identity, location, and trust

- Registration, token login, profile editing, configurable location visibility, coarse geohash validation, and verification badge (staff managed through Django Admin).
- `GET /api/users/<id>/public/` returns a masked public profile and active skills; `GET /api/users/<id>/trust/` returns verification, review, and completion counts.
- New accounts receive a two-credit starter grant. A data migration grants existing accounts and only links old messages to a request when the matching accepted exchange is unambiguous.

### Skill catalog and discovery

- Create, read, update, and soft archive. Listings support title/description/tag/city/area search, level, category, exchange-mode, and delivery-mode filters.
- Skills expose version and update timestamps; title and description are validated. Private listings are hidden from other users.
- Legacy endpoint: `GET/POST /api/skills/` and `GET/PATCH/PUT/DELETE /api/skills/<id>/`.

### Exchange, communication, and credits

- Request states include pending, accepted, rejected, declined, cancelled, scheduled, and completed. Owner acceptance/decline, participant cancellation, provider scheduling, and both-party completion confirmation are enforced by the API.
- Messages are scoped to participants with an accepted/scheduled/completed exchange; reads can be filtered by peer/request, unread counts are exposed, and opening Messages marks received messages read.
- Credit exchanges settle into balanced debit/credit ledger entries only after both parties confirm completion. Settlement and staff adjustments are atomic and idempotent.
- Legacy endpoints remain: `/api/requests/` and `/api/messages/`. Lifecycle actions are available as request detail actions. Credits are exposed at `/api/v2/credits/`, `/settle/`, and `/adjust/`.

### Reviews, safety, moderation, and community

- One review per participant per completed exchange, 1–5 rating, and optional reliability tag.
- Users may submit safety reports and eligible participants may open disputes; only staff may resolve them. Staff metrics include activity, skill levels, request states, messages, open reports, and recent flagged messages.
- Staff can suspend/reactivate accounts through an audited moderation endpoint; the shared active-account permission blocks suspended non-staff users from authenticated APIs.
- Audit events cover key account, skill, request, message, ledger, review, report, dispute, and community actions. Audit rows are read-only in Django Admin.
- Skill circles and local events support capacity limits, waitlists, and promotion when confirmed participants leave.

### Deterministic AI fallback

- `POST /api/v2/ai/draft-skill/` returns a deterministic suggested draft and never saves it. The user must review and explicitly publish the skill.
- `POST /api/v2/ai/risk-check/` returns a heuristic score/reasons and queues high-risk text for human review; message submission also applies the same basic risk scoring.
- No external LLM, embedding, Redis, or worker dependency is required to run locally.

## API endpoint inventory

- Identity: `/api/register/`, `/api/login/`, `/api/me/`, `/api/users/<id>/public/`, `/api/users/<id>/trust/`, `/api/users/<id>/moderation/` (staff).
- Core: `/api/skills/`, `/api/requests/`, `/api/messages/`, `/api/reviews/`, `/api/disputes/`, `/api/reports/`, `/api/circles/`, `/api/events/`, `/api/stats/`.
- V2 helpers: `/api/v2/credits/`, `/api/v2/credits/settle/`, `/api/v2/credits/adjust/`, `/api/v2/ai/draft-skill/`, `/api/v2/ai/risk-check/`.

## Migrations, local run, and checks

Use `python manage.py migrate` after updating code. Run backend tests with `python manage.py test core`, and check the frontend with `npm run build` in `frontend/`. The schema is designed with Django ORM migrations for SQLite/MySQL; row-level `select_for_update()` provides stronger capacity/ledger serialization on databases that support row locks.

## Remaining production or full-spec gaps

- Deterministic keyword search is used; there is no MySQL FULLTEXT index, geospatial ranking, semantic search, or pagination.
- Location precision depends on user-provided area/geohash; no geocoder or raw GPS capture exists by design.
- Risk scoring is a small deterministic heuristic, not a trained classifier. There is no external AI provider, asynchronous queue, automatic reminder/expiry job, or LLM prompt sanitizer because no external model is called.
- No Redis-backed shared rate limiter, notification delivery, or real-time chat transport is configured. DRF throttles are process/cache dependent.
- Dispute resolution is staff-managed, but no dedicated credit reversal workflow, account suspension workflow, or complete moderation case-management UI exists.
- Circle/event concurrency and MySQL behavior should be exercised against a MySQL 8 instance before production. SQLite does not provide equivalent row-level locking guarantees.
- Production deployment still requires a secret key, `DEBUG=0`, explicit `ALLOWED_HOSTS`, HTTPS termination, database backups, monitoring, and security review. A non-development secret is enforced when `DEBUG=0`.
