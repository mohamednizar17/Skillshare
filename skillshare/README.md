 # SkillShare: Local Skill Exchange Platform
Django REST Framework, MySQL, React and Bootstrap. Code Piolet individual project.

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

Tests: `python manage.py test core`

## API
`/api/register/`, `/api/login/`, `/api/me/`, `/api/skills/?q=&level=`, `/api/requests/`, `/api/messages/`, `/api/stats/` (staff)

## Demonstration
1. Register Asha, set a location, add a skill, edit it.
2. In a private window register Ravi, search the skill, send a request.
3. As Asha, accept it and send a message. As Ravi, reply.
4. Log in as the superuser and show the Admin tab and Django admin.

Database design: [docs/database.md](docs/database.md)
