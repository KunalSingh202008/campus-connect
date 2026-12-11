# CampusConnect

CampusConnect is a local ABES Engineering College clubs and events platform. It currently loads 18 club profiles transcribed from the public ABES club pages. Names, staff, leaders, photos, published recruitment details, and dates can change; check each linked official page. Empty team lists are intentional until real accounts and roles are added. No alumni identities or current recruitment dates are invented.

## Start it on Windows

Open the project folder in VS Code and use **two terminals**.

### Terminal 1 — backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\alembic upgrade head
.\.venv\Scripts\python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Leave this terminal running. The API should answer at http://127.0.0.1:8000/api/health and its interactive docs are at http://127.0.0.1:8000/docs.

### Terminal 2 — website

```powershell
cd frontend
npm install
npm run dev -- --host 127.0.0.1
```

Open the Vite URL printed in this terminal, usually http://127.0.0.1:5173. Keep both terminals open while using the app. If sign-in says the API cannot be reached, first check Terminal 1 and the health URL.

## How to use CampusConnect

1. Open **Discover** to search the 18 club profiles. Select **Explore club** to see its overview, skills, benefits, listed events, recruitment notes, image links, and official profile/contact links.
2. Select **Create a student account** for a first-time student signup. The current format check expects an address like `kunal.25b01011100@abes.ac.in` and a password of at least 10 characters. Then sign in using that same email and password. Signing in alone does not create an account.
3. The **Demo account** button fills `admin@campusconnect.demo` / `CampusDemo2026!`. Use it to explore admin analytics, event approvals, club recruitment controls, and membership-role setup. It is a local demo account, not an official ABES administrator.
4. As a college admin, open any club → **Recruitment** → **Open applications**. Students who have accounts can submit an interest area, skills, and motivation. The same tab shows applications and offers review, interview, accept, or reject actions. Accepting adds the student as an active member.
5. For a club team, a college admin opens the club → **People & messages** and assigns membership status and roles. Club heads, sub-heads, and core team members can then review recruitment for that club. Club messages are available to active members and admins.
6. **Events** shows published events. Students sign in to register; admins review proposals in **Approvals**. The seeded CampusConnect Demo Meetup is labeled demo content.

## Account and deployment notes

- Registration checks the ABES-style email format, but this local build does **not** send a verification email or prove mailbox ownership. Do not treat it as production identity verification.
- The local database is SQLite at `backend/campusconnect.db`. For a hosted deployment, configure PostgreSQL, a private `JWT_SECRET`, HTTPS, and an institution-approved email verification flow; replace or disable the demo admin account.
- Official images are hotlinked from ABES pages. Videos are linked to the official club page where a verified video embed URL was not available. Add genuine video URLs only after confirming them.
- The floating Campus AI widget is enabled for signed-in student accounts. Without a provider key it searches the official club knowledge stored locally; for generative answers via a connected provider, configure `CAMPUS_CHAT_API_KEY`, and optionally `CAMPUS_CHAT_API_URL` and `CAMPUS_CHAT_MODEL`.
- Budgets and sponsor tracking are future work. Named alumni and alumni benefits remain empty until ABES supplies verified alumni records.

## Checks

```powershell
cd frontend
npm run build
cd ..\backend
.\.venv\Scripts\python -m unittest discover -s tests -v
```
