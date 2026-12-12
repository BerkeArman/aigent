# AIGENT — Air-Gapped Multi-Agent AI Software Studio

**AIGENT** is a 100% local, air-gapped multi-agent software engineering system powered by **CrewAI Flows**, **Ollama**, **FastAPI**, and **React**.  
It turns a single natural-language prompt into verified, Git-sandboxed **FastAPI** backends or **Next.js + Tailwind CSS** web apps on your own hardware — with **zero cloud LLM APIs**, **zero external telemetry**, and a mandatory **Human-in-the-Loop (HITL) Git Diff Approval Gate** before anything reaches `main`.

---

## Key Features

- **100% Local & Air-Gapped (`http://localhost:11434`):** All inference runs locally via Ollama (`qwen2.5:7b` + `qwen2.5-coder:7b`). No `OPENAI_API_KEY`, no cloud APIs, and CrewAI/OpenTelemetry tracing is disabled.
- **4-Agent Deterministic CrewAI Flow (`AigentFlow`):**
  1. **Orchestrator Agent (`ollama/qwen2.5:7b`)** — Breaks your prompt into structured Work Orders (`WBSOutput`) and prepares the final HITL Change Summary.
  2. **Architect Agent (`ollama/qwen2.5:7b`)** — Produces schemas, API/component contracts, and file layouts (`ArchitectureSpec`) with **0% architectural drift**.
  3. **Coding Squad Agent (`ollama/qwen2.5-coder:7b`)** — Generates modular source code and tests (`CodeSubmission`) on top of pre-loaded starter boilerplates (`backend/app/boilerplates/`).
  4. **QA & Review Agent (`ollama/qwen2.5-coder:7b` + Local Checks)** — Runs deterministic verification inside the project sandbox (`ast.parse` + isolated `pytest` for FastAPI; static TypeScript/JSX/import/asset validation + offline `tsc --noEmit` for Next.js) and returns a `QAReport`.
- **Immutable `FrameworkLock` (`frozen=True`):** Permanently locks `target_framework` (`FastAPI`, `Next.js`, `Spring Boot`, `Express`), `architecture_pattern`, and `language` when a project is created.
- **Zero-Token Auto-Heal & Surgical Delta Retries (`retry_count < 3`):**
  - Deterministically auto-fixes trivial 1-line omissions (missing `"use client";`, unimported React hooks, bare `TestClient()`) before QA runs.
  - On QA failures, **Surgical QA Repair Mode** sends *only* the broken file(s) and exact `error_trace` back to `qwen2.5-coder:7b` while preserving healthy files on disk, halting cleanly at `HALTED_CIRCUIT_BREAKER` on the 3rd consecutive failure.
- **Project-Scoped RBAC & Git Branch Sandboxing:**
  - Enforces `ADMIN`, `ENGINEER`, and `VIEWER` permissions per `project_id` via `X-User-Id` (`backend/app/security/rbac.py`).
  - Every run executes inside an isolated repo under `workspaces/<project_id>/` on a temporary branch (`aigent/<run_id>`). `main` stays untouched until explicit human confirmation merges (`--no-ff`) or rolls back the branch and wipes ephemeral sprint state.
- **Antigravity-Style Flat-Prompt Studio UI (`frontend/`):** Dark-mode Vite + React + TypeScript dashboard (`http://127.0.0.1:5173`) with project lock badges, live 5-stage pipeline tracking, collapsible WBS/Architecture/QA drawers, and a color-coded `git diff` approval card.

---

## Architecture Flow

```mermaid
flowchart LR
    UI["Studio UI (5173) / REST API (8000)"] --> RBAC["RBAC Guard (X-User-Id)"]
    RBAC --> Orch["1. Orchestrator (qwen2.5:7b)"]
    Orch --> Arch["2. Architect (qwen2.5:7b)"]
    Arch --> Coder["3. Coding Squad (qwen2.5-coder:7b)"]
    Coder --> Sandbox["workspaces/<project_id> on aigent/<run_id> + Auto-Heal"]
    Sandbox --> QA["4. Local Checks + QA Agent"]
    QA -- "Passed" --> Gate["AWAITING_APPROVAL (git diff vs main)"]
    QA -- "Failed & retry < 3" --> Coder
    QA -- "Failed 3x" --> Halt["HALTED_CIRCUIT_BREAKER"]
    Gate -- "Approve" --> Merge["Merge to main + Wipe Sprint State"]
    Gate -- "Reject" --> Rollback["Discard aigent/<run_id> + Keep main Clean"]
```

---

## Repository Structure

```text
aigent/
├── aigent_project_rules.md         # Hard air-gapped, security, and architectural rules
├── PROGRESS_LOG.md                 # Technical milestone & verification log
├── CODE_CHANGES_GUIDE.md           # Plain-English guide to every module and bug fix
├── backend/
│   ├── requirements.txt            # Python dependencies
│   ├── app/
│   │   ├── main.py                 # FastAPI Control Plane (CORS, RBAC header, /api/* routes)
│   │   ├── config.py               # Ollama endpoint, 7B model IDs, workspaces_root, max retries
│   │   ├── boilerplates/           # Starter templates (FastAPI, Next.js, Spring Boot, Express)
│   │   ├── flow/
│   │   │   ├── aigent_flow.py      # CrewAI Flow state machine, local checks, auto-heal, Git/HITL
│   │   │   └── crews.py            # Ollama LLM setup, 4 agents, surgical retry prompts
│   │   ├── schemas/
│   │   │   ├── state.py            # AigentState, FrameworkLock, RunStage
│   │   │   ├── artifacts.py        # WorkOrder, WBSOutput, ArchitectureSpec, CodeSubmission, QAReport
│   │   │   └── api.py              # Control-plane HTTP request/response schemas
│   │   ├── security/
│   │   │   └── rbac.py             # Project-scoped RBAC (ADMIN / ENGINEER / VIEWER)
│   │   ├── services/
│   │   │   └── run_manager.py      # Background run lifecycle & .aigent_project.json persistence
│   │   └── tools/
│   │       └── git_ops.py          # WorkspaceGitManager (branch isolation, diff, merge, rollback)
│   └── tests/
│       ├── test_phase1_smoke.py        # FrameworkLock & local Ollama smoke test
│       ├── test_phase2_flow.py         # FastAPI E2E flow & 3-strike circuit breaker tests
│       ├── test_nextjs_website.py      # Next.js E2E generation & TSX static validator tests
│       ├── test_phase3_security_git.py # RBAC, Git isolation, auto-heal & surgical retry tests
│       └── test_phase4_api.py          # FastAPI Control Plane API & polling lifecycle tests
├── frontend/
│   ├── package.json                # Vite + React 18 + TypeScript + Tailwind CSS + Lucide icons
│   └── src/
│       ├── App.tsx                 # Studio layout & 2-second run status polling
│       ├── api/client.ts           # Typed HTTP client for http://127.0.0.1:8000/api
│       └── components/             # TopBar, NewProjectModal, PromptBar, ExecutionPipeline, ApprovalGateCard
└── workspaces/                     # Sandboxed generated projects (ignored by Git)
```

---

## Prerequisites

Make sure the following are installed on your machine before downloading AIGENT:

1. **Git** — `git --version`
2. **Python 3.11+** (tested on Python 3.13) — `python3 --version`
3. **Node.js 18+ & npm** — `node -v && npm -v` *(required for the Studio UI and previewing generated Next.js apps)*
4. **Ollama** — Download from [ollama.com](https://ollama.com) and verify `ollama --version`

---

## Installation & Setup

### 1. Clone the Repository
```zsh
git clone https://github.com/BerkeArman/aigent.git
cd aigent
```

### 2. Pull the Required Local Ollama Models
AIGENT uses a two-tier 7B setup sized for 16GB RAM / Apple Silicon machines:
```zsh
ollama pull qwen2.5:7b
ollama pull qwen2.5-coder:7b
```

Start the local Ollama server (if it isn't already running as a background app).  
On 16GB RAM machines, setting `OLLAMA_MAX_LOADED_MODELS=1` prevents memory swapping between the two models:
```zsh
OLLAMA_MAX_LOADED_MODELS=1 ollama serve
```

### 3. Set Up the Backend (`backend/.venv`)

**macOS / Linux (`zsh` / `bash`):**
```zsh
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cd ..
```

**Windows (PowerShell):**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd ..
```

### 4. Install Frontend Dependencies (`frontend/`)
```zsh
cd frontend
npm install
cd ..
```

---

## Running AIGENT (Full-Stack Studio)

Open **two terminals** inside the cloned `aigent/` repository (keep Ollama running at `http://localhost:11434`):

### Terminal 1 — Start the FastAPI Control Plane (`http://127.0.0.1:8000`)
```zsh
cd backend
source .venv/bin/activate
PYTHONPATH=. uvicorn app.main:app --reload --port 8000
```
*(Interactive Swagger API docs are also available at `http://127.0.0.1:8000/docs`.)*

### Terminal 2 — Start the Studio Frontend (`http://127.0.0.1:5173`)
```zsh
cd frontend
npm run dev
```

Open **`http://127.0.0.1:5173`** in your browser!

---

## How to Use AIGENT

1. **Check Status & User ID:** Verify the top bar shows **Ollama Air-Gapped: Online** and your active user ID (defaults to `berke`).
2. **Initialize a Project (`+ New Project`):** Choose a `project_id` (e.g., `my-api` or `my-site`) and lock its framework (`FastAPI` or `Next.js`), architecture pattern (`Clean Architecture`, `Modular Monolith`, etc.), and language. This lock is immutable once created.
3. **Send a Prompt:** Type your feature/app prompt (or click a framework-matched quick-fill chip) and click **Run** (`⌘/Ctrl + Enter`).
4. **Watch the Pipeline:** Follow the 5 live stages (`PLANNING` → `ARCHITECTING` → `CODING` → `QA_VERIFYING` → `AWAITING_APPROVAL`) and inspect collapsible **WBS**, **Architecture Spec**, and **QA Report** drawers.
5. **Approve or Reject at the HITL Gate:** Review the color-coded unified `git diff` against `main` in the Approval Gate card:
   - Click **Approve & Merge to `main`** to commit and merge `aigent/<run_id>` into `main`.
   - Click **Reject & Rollback** to discard `aigent/<run_id>` and leave `main` untouched.

### Running Your Generated Apps

After approving and merging a run, your generated project lives inside `workspaces/<project_id>/`:

- **If it is a generated FastAPI backend:**
  ```zsh
  cd workspaces/<project_id>
  PYTHONPATH=. ../../backend/.venv/bin/uvicorn src.main:app --reload --port 8001
  ```
  Then open `http://127.0.0.1:8001/docs` (use port `8001` so it doesn't collide with AIGENT on `8000`).

- **If it is a generated Next.js website:**
  ```zsh
  cd workspaces/<project_id>
  npm install
  npm run dev
  ```
  Then open `http://localhost:3000`.

---

## Control Plane API Reference

All API endpoints require an `X-User-Id` header (except `/api/health`):

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Returns backend status and configured `ollama_base_url` |
| `POST` | `/api/projects` | Create a sandboxed project with an immutable `FrameworkLock` (`201`) |
| `GET` | `/api/projects` | List projects authorized for `X-User-Id` (`200`) |
| `POST` | `/api/runs` | Queue a background `AigentFlow` run on `aigent/<run_id>` (`202`) |
| `GET` | `/api/runs/{run_id}` | Poll live `AigentState`, `qa_report`, `pending_diff`, and `error_trace` |
| `POST` | `/api/runs/{run_id}/decision` | Submit `{"action": "approve"}` or `{"action": "reject"}` at the HITL gate |

Quick `curl` check:
```zsh
curl -H "X-User-Id: berke" http://127.0.0.1:8000/api/projects
```

---

## Running Automated Tests

### Fast Unit, RBAC, Git & API Suite (No Ollama Required)
Runs all deterministic tests across Phases 2–4 in ~9 seconds:
```zsh
cd backend
source .venv/bin/activate
PYTHONPATH=. pytest tests/test_phase4_api.py tests/test_phase3_security_git.py tests/test_phase2_flow.py tests/test_nextjs_website.py -k "not local_ollama" -v
```

### Live End-to-End Local Ollama Tests
Requires Ollama running locally at `http://localhost:11434` with `qwen2.5:7b` and `qwen2.5-coder:7b`:
```zsh
cd backend
source .venv/bin/activate

# FastAPI Task Tracker end-to-end generation + pytest verification
PYTHONPATH=. pytest tests/test_phase2_flow.py -v -s

# Next.js App Router + Tailwind portfolio website generation + static/tsc check
PYTHONPATH=. pytest tests/test_nextjs_website.py -v -s
```

### Frontend TypeScript & Production Bundle Check
```zsh
cd frontend
npm run build
```

---

## Configuration (`backend/app/config.py`)

Settings can be overridden via environment variables or a `backend/.env` file:

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Local Ollama endpoint |
| `REASONING_MODEL` | `ollama/qwen2.5:7b` | Orchestrator & Architect model |
| `CODING_MODEL` | `ollama/qwen2.5-coder:7b` | Coding Squad & QA model |
| `MAX_QA_RETRIES` | `3` | Hard circuit-breaker limit (`retry_count < 3`) |
| `WORKSPACES_ROOT` | `../workspaces` | Root directory for project-scoped sandboxes |
