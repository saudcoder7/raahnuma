# Raahnuma (راہنما)

An AI-agent exam preparation workspace for Pakistani university students—grounded strictly in their own course PDFs with verified page citations, practice quizzes, chapter summaries, assignment guidance, and final-exam study plans.

---

## The Problem & Who It Is For

University students across Pakistan (preparing for quizzes, assignments, midterms, and finals) juggle hundreds of pages of lecture slides, handouts, and textbooks—often mixing English technical terms with Urdu queries. Generic chatbots hallucinate textbook facts, fabricate page references, or write full assignment solutions instead of helping students learn.

Raahnuma solves this by turning a student's own course PDF into a grounded, multi-agent study partner that cites exact page numbers and refuses to guess when a topic is missing from their files.

## The Solution & Why Agents Are Needed

Unlike a plain "chat with PDF" wrapper that runs a single similarity lookup and hopes the LLM stays honest, Raahnuma uses a **two-stage agent architecture**:

1. **Orchestrator Agent (`backend/app/agents/orchestrator.py`)**: Runs a bounded Gemini function-calling loop (up to 8 rounds) across typed tools (`get_course_overview`, `search_notes`, `get_chapter_text`, `generate_quiz`, `grade_answer`, `get_weak_spots`, `save_study_plan`). Depending on the selected mode (`chat`, `summarise_chapter`, `quiz`, `assignment_guide`, `final_prep`), it decides which tools to combine—for example, checking quiz weak spots before building a final study plan.
2. **Citation Checker Agent (`backend/app/agents/checker.py`)**: Independently audits every draft answer before the student sees it—both deterministically (verifying that every cited `chunk_id` and page number exists in the retrieved excerpts) and via a separate structured Gemini verification call. If unsupported or uncited claims appear, it triggers at most one repair pass, strips remaining unsupported claims, and marks the response `unverified` if substantial content was removed.

## Architecture

```mermaid
flowchart LR
    Student["Student Browser (Next.js App Router)"] -->|"Firebase Google Sign-In"| Auth["Firebase Auth"]
    Student -->|"HTTPS + Bearer ID Token"| API["FastAPI Backend"]
    API -->|"Verify JWT (uid scoping)"| Auth
    API -->|"PDF Stream -> Chapters & Chunks"| Ingest["PyMuPDF + Chapter Detector"]
    Ingest -->|"Embed Chunks"| GeminiEmbed["Gemini Embedding API"]
    API -->|"Run Mode"| Orch["Orchestrator Agent (Function Calling)"]
    Orch -->|"Tools"| Store["CourseStore / Firestore"]
    Orch -->|"Draft + Retrieved Chunks"| Checker["Citation Checker Agent"]
    Checker -->|"Verified Answer + Steps"| Student
    API <-->|"users/{uid}/courses, chats, quizzes, plans"| Firestore["Cloud Firestore"]
```

## Tech Stack

- **Frontend**: Next.js 15 (App Router, TypeScript), Tailwind CSS, `next-themes`, `lucide-react`, `react-markdown` + `remark-gfm`, Firebase JS SDK (`firebase/app` & `firebase/auth` only).
- **Backend**: Python 3.13, FastAPI, Pydantic v2, PyMuPDF (`pymupdf`), Google GenAI Python SDK (`google-genai`), Firebase Admin SDK (`firebase-admin`).
- **Database & Auth**: Google Cloud Firestore + Firebase Authentication (Google Sign-In).
- **Deployment**: Docker (`backend/Dockerfile`), Render Blueprint (`render.yaml`) or Cloud Run for backend; Vercel for frontend.

## Features

- **Smart PDF Ingestion**: Magic-byte & size validation (25 MB, 300 pages), header/footer cleanup, Urdu/RTL Unicode NFC preservation, scanned-page detection, hierarchical chapter detection (PDF outline -> `Chapter/Unit/Lecture` headings -> font size -> LLM fallback -> fixed parts), and chapter-bounded 500–800 token chunking.
- **Grounded Study Modes**: Chat with 6 zero-prompt starter cards, clickable chapter chips, `Summarise chapter`, `Assignment guide` (hints without solving), `Quiz me` (server-side answer keys + grading), `Subjects` readiness dashboard (`Study this next`), and `Final preparation` day-by-day plans with a last-15-minutes checklist.
- **Transparency & Accessibility**: Collapsible `Agent activity` trace panel, verified page pills (`p. 64`), `Read aloud` (`speechSynthesis`), `Ctrl/Cmd+K` global search (English & Urdu), chat history (pin/rename/delete), saved answers, Light/Dark themes, and English/Urdu RTL layout toggle.

---

## Local Setup

### Prerequisites

- Python 3.13+ (or 3.11+) and `uv` or `pip`
- Node.js 20+ and `npm`
- A Firebase project with Google Sign-In enabled and Firestore created
- A Gemini API key

### 1. Backend Setup

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.lock
```

Create `backend/.env` from `.env.example` (set `ENV=development` and `DEV_AUTH_BYPASS=true` only for local offline testing without Firebase tokens; never enable in production). Run the server:

```bash
uvicorn app.main:app --reload --port 8000
```

Run backend tests:

```bash
.venv/bin/pytest -v
```

### 2. Frontend Setup

```bash
cd frontend
npm install
cp .env.example .env.local
```

Fill in `frontend/.env.local`, then run:

```bash
npm run dev
```

Verify lint and production build:

```bash
npm run lint && npm run build
```

### 3. Validate Environment Variables

```bash
python scripts/check_env.py
```

---

## Environment Variables

Do not commit `.env` or credential files. See [.env.example](file:///Users/lahoregamer/.env.example) and [frontend/.env.example](file:///Users/lahoregamer/Raahnuma/frontend/.env.example).

| Variable | Scope | Purpose |
| --- | --- | --- |
| `ENV` | Backend | Runtime environment (`production` by default; `development` allows local dev auth bypass) |
| `DEV_AUTH_BYPASS` | Backend | Set `true` only with `ENV=development` to bypass token checks locally (refused in production) |
| `DEV_AUTH_UID` | Backend | Test UID used when `DEV_AUTH_BYPASS=true` |
| `GEMINI_API_KEY` | Backend | API key for Gemini generation and embedding calls |
| `GEMINI_MODEL` | Backend | Gemini model name used by orchestrator, checker, quiz, and chapter fallback |
| `GEMINI_EMBEDDING_MODEL` | Backend | Gemini embedding model name used for chunk and query vectors |
| `GEMINI_EMBEDDING_DIM` | Backend | Optional embedding vector dimensionality (e.g., `768`) |
| `FIREBASE_PROJECT_ID` | Backend | Google Cloud / Firebase project ID |
| `FIREBASE_SERVICE_ACCOUNT_JSON` | Backend | Service account JSON string (checked 1st for Firebase Admin init) |
| `GOOGLE_APPLICATION_CREDENTIALS` | Backend | Path to service account JSON file (checked 2nd) |
| `ALLOWED_ORIGINS` | Backend | Comma-separated frontend origins permitted by CORS (e.g., `https://raahnuma.vercel.app`) |
| `PORT` | Backend | HTTP port listened on by Uvicorn inside the container |
| `MAX_UPLOAD_MB` | Backend | Maximum uploaded PDF size in MB (default `25`) |
| `MAX_PAGES` | Backend | Maximum pages per uploaded PDF (default `300`) |
| `PROCESSING_TIMEOUT_SECONDS` | Backend | Max PDF ingestion duration in seconds (default `120`) |
| `RATE_LIMIT_PER_MINUTE` | Backend | Per-user standard route limit per minute (default `60`) |
| `STRICT_RATE_LIMIT_PER_MINUTE` | Backend | Per-user limit for upload/chat/quiz/plan routes (default `15`) |
| `DAILY_MODEL_CALL_CAP` | Backend | Per-user daily cap on AI requests stored in Firestore (default `100`) |
| `COURSE_TTL_DAYS` | Backend | Days before setting `expiresAt` on course documents (default `30`) |
| `NEXT_PUBLIC_API_BASE_URL` | Frontend | Public URL of the deployed FastAPI backend |
| `NEXT_PUBLIC_FIREBASE_API_KEY` | Frontend | Firebase Web App API key |
| `NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN` | Frontend | Firebase Auth domain (`<project>.firebaseapp.com`) |
| `NEXT_PUBLIC_FIREBASE_PROJECT_ID` | Frontend | Firebase project ID |
| `NEXT_PUBLIC_FIREBASE_APP_ID` | Frontend | Firebase Web App ID |

---

## Deployment Steps

### 1. Firebase & Firestore Rules

1. In Firebase Console -> **Authentication** -> **Sign-in method**, enable **Google** and add your Vercel domain to **Authorized domains**.
2. Deploy security rules from [firestore.rules](file:///Users/lahoregamer/Raahnuma/firestore.rules):
   ```bash
   firebase deploy --only firestore:rules
   ```
3. Enable a Firestore TTL policy on `courses.expiresAt` so expired course records are purged automatically:
   ```bash
   gcloud firestore fields ttls update expiresAt \
     --collection-group=courses \
     --enable-ttl \
     --project=<YOUR_PROJECT_ID>
   ```

### 2. Backend on Render (Docker Blueprint)

1. Push this repository to GitHub.
2. In the Render Dashboard, click **New + -> Blueprint** and select the repo (`render.yaml` defines `raahnuma-api` using `backend/Dockerfile` and `/health` health check).
3. Fill in all `sync: false` environment variables in the Render Dashboard (`GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_EMBEDDING_MODEL`, `FIREBASE_PROJECT_ID`, `FIREBASE_SERVICE_ACCOUNT_JSON`, `ALLOWED_ORIGINS`).

### 3. Optional: Backend on Google Cloud Run

```bash
gcloud run deploy raahnuma-api \
  --source ./backend \
  --platform managed \
  --region us-central1 \
  --port 8080 \
  --memory 512Mi \
  --cpu 1 \
  --timeout 180 \
  --max-instances 3 \
  --no-cpu-throttling \
  --set-env-vars ENV=production,FIREBASE_PROJECT_ID=<YOUR_PROJECT_ID>,GEMINI_MODEL=<MODEL>,GEMINI_EMBEDDING_MODEL=<EMBED_MODEL>,ALLOWED_ORIGINS=<VERCEL_URL> \
  --allow-unauthenticated
```

*(Note: On Cloud Run, attach a service account with Firestore permissions so `ApplicationDefault()` works without `FIREBASE_SERVICE_ACCOUNT_JSON`, and store `GEMINI_API_KEY` via Secret Manager `--set-secrets`.)*

### 4. Frontend on Vercel

1. Import the GitHub repository in Vercel.
2. Set **Root Directory** to `frontend` (Framework Preset: Next.js, default build command `npm run build`).
3. Add all five `NEXT_PUBLIC_*` environment variables for Production and Preview environments.
4. Deploy, then copy the Vercel URL into the backend's `ALLOWED_ORIGINS` and Firebase Auth **Authorized domains**.

### 5. Post-Deployment Smoke Test

```bash
python scripts/smoke_test.py https://your-backend-url --allowed-origin https://your-frontend.vercel.app
```

---

## Security Summary

See [docs/SECURITY.md](file:///Users/lahoregamer/Raahnuma/docs/SECURITY.md) for the full threat model, dependency audit (`pip-audit` and `npm audit`), and secret-scan verification. Key protections include verified Firebase ID tokens with strict `users/{uid}` scoping (`404` on cross-user access), `ENV=production` refusal of dev bypasses, streaming PDF size/magic-byte validation without storing raw PDFs, prompt-injection delimiters + citation checker verification, strict CSP/CORS headers, and per-user rate + daily call caps.

---

## How Google Cloud and Gemini Were Used

- **Gemini API (`google-genai` SDK)**:
  - `client.models.embed_content` generates chunk and query embeddings (`RETRIEVAL_DOCUMENT` and `RETRIEVAL_QUERY`) configured via `GEMINI_EMBEDDING_MODEL`.
  - `client.models.generate_content` powers manual function calling in `AgentOrchestrator`, structured JSON chapter boundary fallback (`_LLMChapterProposal`), structured quiz generation (`_RawQuizResponse`), short-answer grading (`_RawGradeVerdict`), and independent claim/citation verification (`CheckerReport`) configured via `GEMINI_MODEL`.
- **Firebase Authentication**: Google Sign-In in the browser and server-side ID token verification (`firebase_admin.auth.verify_id_token(..., check_revoked=True)`).
- **Cloud Firestore**: Stores user-scoped course metadata, batched chunk vectors, chat history, server-side quiz answer keys, quiz attempts, study plans, saved answers, and daily usage counters under `users/{uid}`.
- **Containerized Hosting**: `backend/Dockerfile` supports Cloud Run (via Application Default Credentials) or Render Docker web services.
- **TODO (Credits Redemption)**: *[Add details of Google Cloud / Buildathon credits redemption here once redeemed.]*

## Pilot Results

- **TODO**: *[Insert real student pilot feedback, citation accuracy evaluation on sample university courses, and before/after study observations here once collected.]*

## Known Limitations

- **Scanned / Image-Only PDFs**: `ocr_page()` is currently a stub; documents with >30% image-only pages are rejected with `ScannedDocumentError`.
- **Rate Limits & Free-Tier Cold Starts**: Strict per-user rate limits (`15` req/min on AI endpoints) and daily model caps protect API quotas, and free-tier Render containers spin down after inactivity.
- **In-Memory Rate Limiter & Chunk Cache**: Short-window rate limiting and the 5-minute chunk cache are process-local (suited to single-worker 512 MB instances); daily model call caps are shared in Firestore.
- **Single-Route Client Shell**: The Next.js frontend switches views cleanly in memory rather than syncing every view tab to browser history URLs.

## Roadmap

- Gemini Vision OCR implementation for `ocr_page()` on scanned handwritten/photocopied notes.
- PPTX and DOCX ingestion support alongside PDFs.
- URL route synchronization and automated Playwright E2E UI tests.
- Multi-course exam dashboard comparing readiness across an entire semester's subjects.

## Screenshots

- **TODO**: *[Add screenshots of Sign-In, PDF Upload, Grounded Chat + Citations + Agent Activity, Quiz Mode, Final Study Plan, and Urdu RTL Mode here before final submission.]*
