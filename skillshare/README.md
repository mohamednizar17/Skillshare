 # SkillShare: Local Skill Exchange Platform
Django REST Framework, MySQL, React and Bootstrap.

Implemented capabilities, API routes, rollout rules, and known production gaps: [docs/MASTER_PROMPT.md](docs/MASTER_PROMPT.md).

## Setup (Python 3.10+, Node 18+, MySQL 8)
1. In MySQL: `CREATE DATABASE skillshare CHARACTER SET utf8mb4;`
2. Set variables (Windows: `set`, Linux/macOS: `export`): `DB_NAME=skillshare`, `DB_USER=root`, `DB_PASSWORD=yourpassword`. Without `DB_NAME`, SQLite is used.
3. Backend:

       python -m venv venv
       venv\Scripts\activate        (Linux/macOS: source venv/bin/activate)
       pip install -r requirements.txt
       cd backend
       python manage.py migrate
       python manage.py createsuperuser
       python manage.py runserver

4. Frontend (second terminal): `cd frontend`, `npm install`, `npm run dev`, open http://localhost:5173

Tests (from `backend/`): `python manage.py test core`

Optional local sample content: from `backend/`, run `python manage.py seed_demo`. This creates or refreshes sample profiles, skill listings, an accepted exchange with messages, circle membership, and event registration. Sign in as `maya.chen` with password `SkillShare!2026`; the other generated sample accounts use the same password. These shared credentials are for local showcasing only—do not seed this content on a public deployment.

The current MVP runs with SQLite when `DB_NAME` is unset. MySQL 8 can be selected with the environment variables above. Run migrations after pulling changes: `python manage.py migrate`.

## API

Core endpoints: `/api/register/`, `/api/login/`, `/api/me/`, `/api/skills/?q=&level=&category=&mode=&delivery=`, `/api/requests/`, `/api/messages/`, `/api/reviews/`, `/api/reports/`, `/api/disputes/`, `/api/circles/`, `/api/events/`, `/api/stats/` (staff).

Additional endpoints: `/api/users/<id>/public/`, `/api/users/<id>/trust/`, `/api/v2/credits/`, `/api/v2/credits/settle/`, `/api/v2/credits/adjust/` (staff), `/api/v2/ai/draft-skill/`, and `/api/v2/ai/risk-check/`.

## Demonstration
1. Register Asha, set a location, add a skill, edit it.
2. In a private window register Ravi, search the skill, send a request.
3. As Asha, accept it and send a message. As Ravi, reply.
4. Log in as the superuser and show the Admin tab and Django admin.

Database design: [docs/database.md](docs/database.md)
