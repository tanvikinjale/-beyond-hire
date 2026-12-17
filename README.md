# Beyond Hire

Internal hiring system for Beyond, used by HR and interviewers.

**Pages**
1. **Openings** (`/`): every role as a card with its status, pipeline bar and candidate counts. Search and filter by status. HR adds roles with **＋ Add opening**, and can import a JD from PDF, DOCX or TXT.
2. **Opening** (`/openings/{id}`): three tabs.
   - **Dashboard**: KPIs, hiring pipeline (New → Shortlisted → Interview → Offer → Hired / Rejected), top candidates, past ranking runs.
   - **Job Description**: the JD and role details, which HR can edit.
   - **Candidates**: the full candidate table. Change stages inline, open a candidate for scores, the resume and interview notes, and export to Excel.
3. **Resume Ranker** (`/openings/{id}/ranker`): a port of [resume-ranker](https://github.com/tanvikinjale/resume-ranker) that is tied to the opening.
   - Upload a Google-Form `.xlsx` or `.csv` sheet, and/or resumes as `.pdf`, `.docx` or `.txt`. Columns are detected fuzzily, and duplicates are removed by email, then phone, then name.
   - Resume files are matched to sheet rows by name or email in the filename. Unmatched files become new candidates.
   - **Stage A** computes semantic similarity, using Gemini `gemini-embedding-001` cosine similarity normalized min-max within the run. The top `shortlist` candidates go on to Stage B.
   - **Stage B** is a Gemini structured review. It gives an overall fit plus skills, projects and education scores, matched and missing skills, strengths and concerns. It uses the same bias and prompt-injection guard as resume-ranker. If a model's quota runs out, it falls back to the next model.
   - **Final score** = 0.60 × AI review + 0.25 × semantic + 0.15 × academics (CGPA × 10 or BE %, 50 if missing). The weights can be changed in the UI.
   - Results show as ranked cards with score rings and an Excel download. Candidates are saved to the opening. Top-K picks scoring 50 or more are auto-moved to **Shortlisted**.
   - **Without `GEMINI_API_KEY`**, a local engine runs instead (TF-IDF similarity plus JD skill matching), so the app works offline.

**Accounts & roles**: everyone signs in with email and password. HR admins manage people on **Team & access** (`/team`).
- **HR** can create and edit openings, run the ranker, generate JDs and manage the team.
- **Interviewers** can view openings and candidates, move candidates between stages, and comment.
- Roles are enforced on the server. Comments and stage changes are signed with the real account name.
- New people get a temporary password and must choose their own when they first sign in.
- Sessions last 14 days. Repeated failed sign-ins lock that account out for 15 minutes.

## Run locally

Needs [Docker Desktop](https://www.docker.com/products/docker-desktop/), open and showing **Engine running**.

```powershell
docker compose up -d db              # Postgres + pgvector on port 5433
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
copy .env.example .env               # add GEMINI_API_KEY for AI scoring
.\.venv\Scripts\python -m alembic upgrade head   # create/update the tables
.\.venv\Scripts\python -m app.create_user   # create your first HR account
.\run.ps1                            # http://localhost:8000
```

**New React frontend (in progress):** needs [Node.js](https://nodejs.org). Keep the backend running, then in a second terminal:

```powershell
cd frontend
npm install                          # first time only
npm run dev                          # http://localhost:5173
```

Pages that haven't moved yet link to the current version on port 8000.

Data is stored in Postgres, in a Docker volume. Uploaded resumes go to `data/resumes/`.

**Moving from the old SQLite version?** After `alembic upgrade head`, and before creating any users, run `.\.venv\Scripts\python -m scripts.sqlite_to_postgres` once. It copies `data/beyond_hire.db` into Postgres and leaves the old file unchanged.

## Deploy to Render

> **Not updated for Postgres yet** (Phase 0f in `CLAUDE.md`). Don't deploy this version until `render.yaml` sets a `DATABASE_URL` and runs the migrations.

`render.yaml` sets up a web service with a **1 GB persistent disk** at `/var/data`, which holds the database and resumes. The Starter plan costs about $7/month plus about $0.25/month for the disk. The free plan can't be used because it has no disk, so all data would be lost on every restart.

1. **Install Git:** https://git-scm.com/download/win
2. **Create a private GitHub repository** (e.g. `beyond-hire`). Keep it **private**.
3. **Push this folder** (`.gitignore` already leaves out `.env`, `data/` and `.venv/`, so no keys or candidate data are uploaded):
   ```powershell
   git init
   git add .
   git commit -m "Beyond Hire"
   git branch -M main
   git remote add origin https://github.com/<you>/beyond-hire.git
   git push -u origin main
   ```
4. **Create the service:** in Render, go to **New → Blueprint**, connect GitHub and pick the repo. Render reads `render.yaml` and asks for:
   - `GEMINI_API_KEY`: your Gemini key
   - `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `ADMIN_NAME`: the first HR admin, created automatically on first start
5. **Sign in:** once it's live, open `https://beyond-hire-xxxx.onrender.com`, sign in as the admin, and add your team under **Team & access**.

**Later updates:** every `git push` to `main` redeploys automatically. Data on the disk is kept between deploys.
**Backups:** in Render, go to the service, then **Disks**, then **Snapshots**. Render takes daily snapshots of paid disks.
**Custom domain** (e.g. `hire.beyond-alliance.com`): in Render, go to the service, then **Settings**, then **Custom Domains**, and add a CNAME record in your DNS.

## Notes
- Resume links in a sheet must be Google Drive files shared as *Anyone with the link*. Drive OAuth from the original project is not included.
- The look is controlled by the CSS variables at the top of `static/css/beyond.css`.
