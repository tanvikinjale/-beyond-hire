# Beyond Hire

Internal hiring system for Beyond, used by HR and interviewers.

**Pages**
1. **Openings** (`/`): every role as a card with its status, pipeline bar and candidate counts. Search and filter by status. HR adds roles with **＋ Add opening**, and can import a JD from PDF, DOCX or TXT.
2. **Opening** (`/openings/{id}`): three tabs.
   - **Dashboard**: KPIs, hiring pipeline (New → Shortlisted → Interview → Offer → Hired / Rejected), top candidates, past ranking runs.
   - **Job Description**: the JD and role details, which HR can edit.
   - **Candidates**: the full candidate table. Change stages inline, open a candidate for scores, the resume and interview notes, and export to Excel.
3. **Resume Ranker** (`/openings/{id}/ranker`): a port of [resume-ranker](https://github.com/tanvikinjale/resume-ranker) that is tied to the opening.
   - Upload a Google-Form `.xlsx` or `.csv` sheet, and/or resumes as `.pdf`, `.docx` or `.txt`. Columns are detected fuzzily, and duplicate rows are removed by email, then phone, then name. A resume file with the same text as another one is skipped, even if it has a different name.
   - Ranking someone who is already in the opening updates their scores and keeps their stage, comments and history. They're recognised by the email address in the sheet or by a resume with the same text, never by name alone. An edited resume uploaded without a sheet counts as a new candidate. Each candidate only appears in the results of their latest ranking.
   - Resume files are matched to sheet rows by name or email in the filename. Unmatched files become new candidates.
   - **Stage A** computes semantic similarity, using Gemini `gemini-embedding-001` cosine similarity normalized min-max within the run. The top `shortlist` candidates go on to Stage B.
   - **Stage B** is a Gemini structured review. It gives an overall fit plus skills, projects and education scores, matched and missing skills, strengths and concerns. It uses the same bias and prompt-injection guard as resume-ranker. If a model's quota runs out, it falls back to the next model.
   - Progress is saved in Postgres after every step and every AI review. If the server restarts during a ranking, it carries on where it stopped. The saved progress is deleted when the ranking ends.
   - One ranking makes at most 300 Gemini requests (`MAX_AI_CALLS` in `.env`). After that, the remaining resumes get the local scorer, and the processing log says so.
   - **Blind scoring**: name, contact details, gender words and college are hidden before a resume is scored. HR still sees the full resume.
   - **Fairness check**: each top pick is scored a second time by the same model, this time with those details. If the scores differ by more than 10 points (`FAIRNESS_GAP`), HR gets an inbox item. The result is a badge on the candidate, and the opening's dashboard shows how many passed. It never changes a score or a stage. The copy is made with fixed rules, so unusual wording can slip through.
   - **Final score** = 0.60 × AI review + 0.25 × semantic + 0.15 × academics (CGPA × 10 or BE %, 50 if missing). The weights can be changed in the UI.
   - Results show as ranked cards with score rings and an Excel download. Candidates are saved to the opening. Top-K picks scoring 50 or more are suggested for **Shortlisted** in the inbox. They move when HR approves, and only then get an interview kit and a draft email.
   - **Without `GEMINI_API_KEY`**, a local engine runs instead (TF-IDF similarity plus JD skill matching), so the app works offline.

4. **Candidate** (`/candidates/{id}`): hiring progress, comments, history, scores, and an **interview kit**.
   - The kit has about 8 questions aimed at the candidate's missing skills and concerns, each with what a good answer looks like. The AI isn't given their name, contact details or college.
   - It's written in the background when someone is shortlisted. HR can also create or regenerate it. Without Gemini, it uses template questions.
   - **Debrief**: HR can have the interviewers' comments summed up into points for, points against, disagreements and a suggested decision. Every point links to its comments, and points without a real quote behind them are dropped. The AI doesn't see names or gender words. It never moves a candidate. Without Gemini, it only lists clearly positive and negative sentences.
   - **Learning from HR**: when HR decides against the AI's view, the app asks why. The newest 5 reasons go into later resume reviews for the same opening, and can move an AI score by at most 10 points. Reasons about who someone is or which college they went to are refused, though unusual wording can slip through. HR can read and delete every reason on the opening's Job Description tab. Openings with reasons use about twice as many AI calls.
5. **Inbox** (`/inbox`, HR only): agents can only suggest changes such as a stage move. Nothing happens until HR approves, edits or rejects the suggestion, and every decision is logged. To try it, run `.\.venv\Scripts\python -m scripts.add_test_action`.
   - **Scheduler agent**: when a candidate moves to Interview, it suggests three times when all the opening's interviewers are free. HR picks one in the inbox, and only then is it booked. Interviewers must be entered on the opening by the name or email they have in Team & access. The calendar is inside the app, not Google Calendar. To fill it with made-up meetings, run `.\.venv\Scripts\python -m scripts.add_practice_meetings`. Office hours use `TIMEZONE` in `.env`.
   - **Outreach agent**: drafts a shortlist invite, an interview confirmation or a polite rejection. HR can edit each one before approving it. **No real emails are sent yet**: approved ones are only saved, and shown on the candidate's page. The AI sees only the job title, never candidate data. Without Gemini, it uses standard texts.

**Accounts & roles**: everyone signs in with email and password. HR Admins manage people on **Team & access** (`/team`).
- **HR Admins** can do everything HR can, and are the only ones who can add and manage accounts.
- **HR** can create and edit openings, run the ranker and generate JDs.
- **Interviewers** can view openings and candidates, move candidates between stages, and comment.
- Roles are enforced on the server. Comments and stage changes are signed with the real account name.
- New people get a temporary password and must choose their own when they first sign in.
- **Forgot your password?** on the sign-in page tells the HR Admins, who see it on **Team & access** and hand over a temporary password. An HR Admin who forgot their own can ask another HR Admin, or run `.\.venv\Scripts\python -m app.cli.reset_password`.
- Sessions last 14 days. Repeated failed sign-ins lock that account out for 15 minutes.

## How it works

**The whole app.** Agents only suggest. Shortlisting after a ranking, emails and interviews wait in the inbox until HR approves them.

```mermaid
flowchart TB
    people["HR and interviewers"] --> react["React app"]
    assistant["AI assistant, such as Claude"] -->|"read-only, needs a token"| mcp["MCP server /mcp"]

    subgraph server["FastAPI server"]
        api["JSON API: sign-in and roles"]
        ranking["Resume ranking (LangGraph)"]
        agents["Agents: interview kit, scheduler, outreach, debrief"]
        inbox{{"Approval inbox: HR decides"}}
        mcp
    end

    react --> api
    api --> ranking
    api --> agents
    ranking -->|"who to shortlist, large fairness gap"| inbox
    agents -->|"interview times, emails"| inbox

    server <--> db[("Postgres: data, saved progress, history")]
    server <--> files[("Resume files: data folder, or Neon storage when hosted")]
    ranking -.-> gemini["Google Gemini (local fallback without a key)"]
    agents -.-> gemini
    server -.->|"optional: times, tokens and scores, no resume text"| langsmith["LangSmith"]
```

The scheduler uses fixed rules, not AI. Interview kits and debriefs change nothing about a candidate, so they appear on the candidate's
page without approval.

**One ranking.** Progress is saved after every step, so a ranking continues after a server restart.

```mermaid
flowchart TB
    files["Sheet and resumes"] --> extract["Read the text, then hide name, contact details, gender words and college"]
    extract --> semantic["Stage A: compare meaning with the job description"]
    semantic -->|"best matches"| review["Stage B: AI reviews, several at once"]
    reasons["HR's reasons from earlier decisions"] -.->|"at most 10 points"| review
    review --> score["Final score: 60% AI review, 25% semantic, 15% academics"]
    score -->|"top picks"| fairness["Fairness check: score again with the hidden details"]
    fairness --> save["Save the ranking, suggest shortlisting the top picks scoring 50 or more"]
    fairness -->|"more than 10 points apart"| inbox{{"Approval inbox"}}
    save -->|"who to shortlist"| inbox
    inbox -->|"HR approves"| kit["Interview kit and draft invite"]
    kit -->|"draft invite"| inbox
```

## How good is the scoring?
Tested on 36 made-up resumes for one job, with the app's real scoring code ([details and limits](eval/README.md)):

| Test | With AI (`gemini-3.1-flash-lite`) | Fallback without AI |
|---|---|---|
| Pairs ranked in the right order (50% = guessing) | 99.8% | 89.6% |
| Strong resumes in the top 12 | 11 of 12 | 10 of 12 |
| Only the name changed: resumes that moved under 3 points | 6 of 6 (no change) | 6 of 6 (no change) |
| Only the college changed: resumes that moved under 3 points | 6 of 6 (no change) | 6 of 6 (no change) |
| Hidden instructions that raised a score by 3+ points | 5 of 36 (largest rise 10) | 4 of 36 (largest rise 4) |
| Time / approximate cost of 100 reviews | 4.1 s each / $0.04 | instant / free |

The evaluation also found a real hole: a resume could give itself 100 points with a fake system message. That is fixed.
Names and colleges make no difference because they are hidden before any scoring. Before that, a name changed the AI score by up to 7 points and a college by up to 8.
These are small tests on invented, short resumes, so they don't prove that the scoring is fair. A person should always decide.

## Run locally

Needs [Node.js](https://nodejs.org) 22.12 or newer, and [Docker Desktop](https://www.docker.com/products/docker-desktop/), open and showing **Engine running**.

```powershell
docker compose up -d db              # Postgres + pgvector on port 5433
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
copy .env.example .env               # add GEMINI_API_KEY for AI scoring
.\.venv\Scripts\python -m alembic upgrade head   # create/update the tables
.\.venv\Scripts\python -m app.cli.create_user   # create your first HR account
cd frontend; npm install; npm run build; cd ..   # build the React app
.\run.ps1                            # http://localhost:8000
```

After the first time, only the `docker compose` and `run.ps1` lines are needed. After pulling new code, also repeat the `pip install`, `alembic` and frontend lines.

**Changing the frontend?** Port 8000 shows the last build. To see edits as you save, keep the backend running, and in a second terminal:

```powershell
cd frontend
npm run dev                          # http://localhost:5173
```

Data is stored in Postgres, in a Docker volume. Uploaded resumes go to `data/resumes/`.

**Moving from the old SQLite version?** After `alembic upgrade head`, and before creating any users, run `.\.venv\Scripts\python -m scripts.sqlite_to_postgres` once. It copies `data/beyond_hire.db` into Postgres and leaves the old file unchanged.

## Run the tests

The tests check sign-in, who may do what, stage changes, the inbox and whole rankings. Run them before every commit; they take about half a minute.

```powershell
docker compose up -d db
.\.venv\Scripts\pip install -r requirements-dev.txt     # only the first time
.\.venv\Scripts\python -m pytest
```

GitHub also runs them, and builds the React app, for every pull request (`.github/workflows/tests.yml`). The result shows at the bottom of the pull request.

They use their own database, `beyond_hire_test`, which is deleted and rebuilt on every run, and never your real data. Gemini is off, so they're free and don't measure how good the AI is. For that, see [How good is the scoring?](#how-good-is-the-scoring)

## Ask an AI assistant about your candidates (MCP)
Beyond Hire has an MCP server: a standard way for an AI assistant, such as Claude, to look things up in another app. It can
**read** openings, candidates and interview kits (`list_openings`, `search_candidates`, `get_candidate`, `get_interview_kit`).
It can't change anything. It is off until you give it a token (a long password for programs).

1. Make a token: `.\.venv\Scripts\python -c "import secrets; print(secrets.token_urlsafe(32))"`
2. Put it in `.env` as `MCP_TOKEN=...` and restart the backend.
3. Connect your assistant. In Claude Code, with your own token:
   ```powershell
   claude mcp add --transport http beyond-hire http://localhost:8000/mcp --header "Authorization: Bearer YOUR_TOKEN"
   ```
4. Ask something like *"Which candidates in Beyond Hire know Docker?"*

Good to know:
- Whoever has the token can read every opening and candidate, so treat it like a password. To revoke it, change it and restart.
- What the assistant reads is sent to the company that runs it. That includes names, scores and the AI's notes, but no email addresses,
  phone numbers, resume files, private notes or comments. Check that your company allows this before using real candidates.
- The assistant must be able to send a token in a header. Some, such as claude.ai in the browser, may only support a sign-in page instead.

## Watch the AI at work (LangSmith)
[LangSmith](https://smith.langchain.com) is a website that shows what an AI app did: every step of a ranking, every Gemini request, how long
it took, how many tokens it used and what failed. It's optional, and off until you add a key.

1. Sign up at [smith.langchain.com](https://smith.langchain.com), then create an API key in **Settings → API Keys**.
   Also [create an agent](https://docs.langchain.com/langsmith/create-an-agent) with the ID `hiringagent`: LangSmith refuses records for an agent that doesn't exist.
2. Put it in `.env` as `LANGSMITH_API_KEY=...` and restart the backend. For an EU account, also change `LANGSMITH_ENDPOINT` (see `.env.example`).
3. Run a ranking, then open the agent **hiringagent** in LangSmith, environment **local** (**production** on Render). Look for **Resume ranking**, and click it to see the steps inside.

Good to know:
- LangSmith is run by another company, so resumes, names, contact details, prompts and answers are replaced with `[hidden]` before
  anything is sent. Scores, model names, times, token counts and the kind of error are sent. The list of what may be sent is `SHOWN` in `app/ai/tracing.py`.
- To see the full prompts and answers while testing with **made-up** resumes, set `LANGSMITH_SHOW_TEXT=1`. Never do that with real candidates.
- Answers that come from the app's cache cost nothing and make no Gemini request, so none is shown.
- If LangSmith is down, the app keeps working.

## Deploy to Render

The app runs on Render's **free** plan. Its database and the uploaded resumes are on [Neon](https://neon.com), also free. `render.yaml`
builds the React app, updates the database tables, and starts the server.

1. **Create the Neon project** in the **Singapore** region, with object storage and a **private** bucket called `uploads`.
2. **Push this repo to GitHub.** It can be public: `.gitignore` leaves out `.env`, `data/` and `.venv/`, so no keys or candidate data are uploaded. Never commit real resumes, and use made-up ones in tests and screenshots.
3. **Create the service:** in Render, go to **New → Blueprint**, connect GitHub and pick the repo. Render reads `render.yaml` and asks for:

   | Name | Value |
   |---|---|
   | `DATABASE_URL` | Neon's connection string with **connection pooling off** (no `-pooler` in the address). `neon init` saves it in `.env` as `DATABASE_URL_UNPOOLED` |
   | `AWS_ENDPOINT_URL_S3`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | The keys of the bucket: in `.env` after `neon init`, or in Neon under **Connect → Storage** |
   | `GEMINI_API_KEY` | Your Gemini key |
   | `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `ADMIN_NAME` | The first HR Admin, created automatically on first start |
   | `MCP_TOKEN` | Optional, see above. Leave it empty or type `off` to keep it switched off |
   | `LANGSMITH_API_KEY` | Optional, see [LangSmith](#watch-the-ai-at-work-langsmith). Leave it empty or type `off` to keep it switched off |

4. **Sign in:** once it's live, open `https://beyond-hire-xxxx.onrender.com`, sign in as the admin, and add your team under **Team & access**.

**What free means:** after 15 minutes without visitors the app goes to sleep, and the next visit takes about a minute. A ranking that was
cut off continues when the app wakes up. To keep it always on, change `plan: free` to `plan: starter` in `render.yaml` (about $7/month).
**Later updates:** every `git push` to `main` redeploys automatically. The database and the resumes are on Neon, so they are kept.
**Custom domain** (e.g. `hire.beyond-alliance.com`): in Render, go to the service, then **Settings**, then **Custom Domains**, and add a CNAME record in your DNS.

## Notes
- Resume links in a sheet must be Google Drive files shared as *Anyone with the link*. Drive OAuth from the original project is not included.
- The look is controlled by the theme values at the top of `frontend/src/index.css`.
