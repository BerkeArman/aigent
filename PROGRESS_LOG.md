# AIGENT — Development Progress Log & Session Memory

**Date:** 2026-12-12  
**Milestone:** Phase 5 Complete (Antigravity-Style Flat-Prompt Frontend UI + End-to-End Local Stack)  
**Companion Human-Readable Changelog (MUST UPDATE AFTER EVERY CODE CHANGE):** [`CODE_CHANGES_GUIDE.md`](file:///Users/berke/aigent/CODE_CHANGES_GUIDE.md)  
**Latest Daily Engineering Report:** [`DAILY_REPORT_2026-12-12.md`](file:///Users/berke/aigent/DAILY_REPORT_2026-12-12.md)

---

## 1. Core Architectural & Security Constraints (`aigent_project_rules.md`)

Read [`aigent_project_rules.md`](file:///Users/berke/aigent/aigent_project_rules.md) before modifying any code:

- **100% Local AI Only (Air-Gapped):** All LLM calls route through `http://localhost:11434` via CrewAI's `LLM` class (`backend/app/config.py`). No cloud APIs (OpenAI, Anthropic, Gemini) and no external telemetry (`CREWAI_TRACING_ENABLED=false`, `CREWAI_DISABLE_TELEMETRY=true`, `OTEL_SDK_DISABLED=true`, `memory=False`, `tracing=False`).
- **Two-Tier 7B Hardware Budget (Apple M2, 16GB Unified Memory, `OLLAMA_MAX_LOADED_MODELS=1`):**
  - Orchestrator & Architect: `ollama/qwen2.5:7b` (`context_window_size=32768`)
  - Coding Squad & QA/Review: `ollama/qwen2.5-coder:7b` (`context_window_size=32768`)
- **Immutable `FrameworkLock`:** Marked `ConfigDict(frozen=True)` (`target_framework`, `architecture_pattern`, `language`). Enforced across every Flow transition with 0% architectural drift.
- **Hard Circuit Breaker:** Enforce `retry_count < 3` on QA-to-Coding loops. On the 3rd failure, transition to `RunStage.HALTED_CIRCUIT_BREAKER` and halt cleanly.
- **Project-Scoped Sandboxing & Zero Leakage:** All generated code, temporary files, and test runs live strictly inside `workspaces/<project_id>/` derived from `settings.workspaces_root` (no hardcoded absolute paths, no cross-project memory).
- **HITL Approval Gate:** Flows pause cleanly at `RunStage.AWAITING_APPROVAL` with a Change Summary + unified diff (`pending_diff`). Explicit human approval via `approve_and_merge()` transitions to `RunStage.APPROVED_MERGED` and wipes ephemeral sprint state.

---

## 2. Files Created & Updated Today

### Schemas (`backend/app/schemas/`)
- [`backend/app/schemas/artifacts.py`](file:///Users/berke/aigent/backend/app/schemas/artifacts.py) — Strict Pydantic v2 `output_pydantic` handoff contracts: `WorkOrder`, `WBSOutput`, `ArchitectureSpec`, `FileArtifact`, `CodeSubmission`, `QAReport`.
- [`backend/app/schemas/__init__.py`](file:///Users/berke/aigent/backend/app/schemas/__init__.py) — Re-exports state models (`AigentState`, `FrameworkLock`, `RunStage`) alongside all Phase 2 artifact models.

### Boilerplates (`backend/app/boilerplates/`)
- [`backend/app/boilerplates/__init__.py`](file:///Users/berke/aigent/backend/app/boilerplates/__init__.py) — Implements `get_boilerplate()` and `format_boilerplate_context()`:
  - **`_fastapi_boilerplate`**: `src/__init__.py`, `src/domain/__init__.py`, `src/services/__init__.py`, `src/routers/__init__.py`, `src/routers/health.py` (`health_router` with explicit `typing` imports), `src/main.py` mounting `health_router`, `tests/__init__.py`, `tests/test_health.py`.
  - **`_nextjs_boilerplate`**: Complete minimal Next.js App Router + TypeScript + Tailwind CSS starter (`package.json`, `tsconfig.json` with `@/*` -> `./src/*`, `next.config.mjs`, `postcss.config.mjs`, `tailwind.config.ts`, `src/app/globals.css`, `src/app/layout.tsx`, `src/app/page.tsx`, `src/components/.gitkeep`).
  - Starter skeletons for `Spring Boot` (`src/main/java/com/aigent/Application.java`) and `Express` (`package.json`, `src/server.js`).

### CrewAI Flow & Local Ollama Crews (`backend/app/flow/`)
- [`backend/app/flow/__init__.py`](file:///Users/berke/aigent/backend/app/flow/__init__.py) — Exports `AigentFlow`, `get_project_workspace`, `build_hitl_change_summary`, LLM getters, agent factories, and crew runners.
- [`backend/app/flow/crews.py`](file:///Users/berke/aigent/backend/app/flow/crews.py) — Configures local Ollama `LLM` instances (`context_window_size=32768`, coding retry temperature `0.2` when `retry_count > 0`), defines the 4 logical agents with `allow_delegation=False`, and implements:
  - `run_orchestrator_wbs_crew()` & `run_architect_crew()` (`ollama/qwen2.5:7b`)
  - `run_coding_crew()` & `run_qa_crew()` (`ollama/qwen2.5-coder:7b`)
  - Framework-specific prompt rules:
    - **FastAPI:** Exact directories (`src/domain/`, `src/services/` plural, `src/routers/`, `src/main.py`, `tests/` — forbidding `src/service/`), absolute `src.` imports, `<Entity>Create`/`<Entity>` model split, module-level singleton service with `.clear()`, no `Depends()` pattern, and `from src.main import app` in `tests/`.
    - **Next.js:** Modular components under `src/components/*.tsx`, `@/components/<Name>` imports wired into `src/app/page.tsx`, `"use client";` directive template for interactive components, Tailwind CSS only (no `.css` imports or external icon packages), preserve starter config files.
  - Deterministic QA hard gate in `run_qa_crew()` (forces `passed=False` if `local_passed` is `False`), transparent `error_trace` + `pending_diff` retry logging, and `build_hitl_change_summary()`.
- [`backend/app/flow/aigent_flow.py`](file:///Users/berke/aigent/backend/app/flow/aigent_flow.py) — Implements `AigentFlow(Flow[AigentState])` (`@start`, `@listen`, `or_`, `@router`, `memory=None`, `tracing=False`):
  - **Workspace Sandboxing:** `get_workspaces_root()`, `get_project_workspace()`, `_safe_workspace_target()`, and `materialize_submission_in_workspace()` (preserves `node_modules` and `.next`, writes clean boilerplate + `CodeSubmission`, computes unified diff into `state.pending_diff`).
  - **Local Verification (`run_local_workspace_checks`):**
    - `FastAPI`: Static `ast.parse` syntax check across `.py` files + isolated `pytest -v --tb=short` inside `workspaces/<project_id>/`.
    - `Next.js` (`_validate_nextjs_workspace`): Air-gapped `.ts`/`.tsx` checks (ensures `src/app/page.tsx` default export, modular `src/components/*.tsx`, balanced `{}`/`()`/`[]` delimiters ignoring JSX apostrophes, `@/` & relative import resolution, `"use client";` directive on hook/event components), plus offline `npx --no-install tsc --noEmit` when `node_modules` is present.
  - **Governance & Lifecycle:** `_verify_lock()`, `route_qa_result()` enforcing `retry_count < settings.max_qa_retries` (`< 3`), `prepare_approval_gate()`, `halt_circuit_breaker()`, and `approve_and_merge()`.

### Phase 3: RBAC Security, Project-Scoped Git Sandboxing & Polish (2026-12-11)
- [`backend/app/config.py`](file:///Users/berke/aigent/backend/app/config.py) — Migrated `Settings` to Pydantic v2 `SettingsConfigDict(env_file=".env", extra="ignore")`, eliminating the Pydantic deprecation warning.
- [`backend/app/schemas/state.py`](file:///Users/berke/aigent/backend/app/schemas/state.py) — Added `RunStage.REJECTED` and `git_branch` / `merge_commit` fields on `AigentState`.
- [`backend/app/security/rbac.py`](file:///Users/berke/aigent/backend/app/security/rbac.py) & [`backend/app/security/__init__.py`](file:///Users/berke/aigent/backend/app/security/__init__.py) — Implemented project-scoped RBAC (`Role.ADMIN`, `Role.ENGINEER`, `Role.VIEWER`, `AccessDeniedError`, `ProjectRBAC`, singleton `rbac_manager`, and `register_project_owner`) with pre-seeded `ADMIN` access for `berke` on demo/test projects.
- [`backend/app/tools/git_ops.py`](file:///Users/berke/aigent/backend/app/tools/git_ops.py) & [`backend/app/tools/__init__.py`](file:///Users/berke/aigent/backend/app/tools/__init__.py) — Implemented `WorkspaceGitManager` strictly confined inside `workspaces/<project_id>/` (`ensure_repo`, `checkout_run_branch`, `stage_and_get_diff`, `commit_and_merge_to_main`, `discard_run_branch`).
- [`backend/app/flow/aigent_flow.py`](file:///Users/berke/aigent/backend/app/flow/aigent_flow.py) — Enforced `"execute"` RBAC at `plan_epic()` before any LLM/disk access; isolated coding output onto `aigent/<run_id>` with real `git diff --cached main` in `pending_diff`; added `"approve"` RBAC + `--no-ff` merge to `main` in `approve_and_merge()`; added `reject_and_rollback()` transitioning to `RunStage.REJECTED` and discarding `aigent/<run_id>`; added missing `public/` image asset detection in `_validate_nextjs_workspace()`.
- [`backend/tests/test_phase3_security_git.py`](file:///Users/berke/aigent/backend/tests/test_phase3_security_git.py) — Fast deterministic suite covering unauthorized user blocking, role permissions, Git approve/merge lifecycle, Git reject/rollback lifecycle, and Next.js missing `public/` image QA rejection.

### Phase 4: FastAPI Control-Plane API (2026-12-11)
- [`backend/app/schemas/api.py`](file:///Users/berke/aigent/backend/app/schemas/api.py) & [`backend/app/schemas/__init__.py`](file:///Users/berke/aigent/backend/app/schemas/__init__.py) — Added HTTP contract schemas: `ProjectCreateRequest`, `ProjectResponse`, `RunCreateRequest`, `RunStatusResponse`, and `DecisionRequest`.
- [`backend/app/services/run_manager.py`](file:///Users/berke/aigent/backend/app/services/run_manager.py) & [`backend/app/services/__init__.py`](file:///Users/berke/aigent/backend/app/services/__init__.py) — Implemented `AigentControlPlane` (singleton `control_plane`) for project registration (`.aigent_project.json` + Git init + RBAC owner), RBAC-filtered project listing, non-blocking daemon-thread `AigentFlow` runs (`start_run`), live polling (`get_run`), and HITL `decide_run` (`approve` / `reject`).
- [`backend/app/main.py`](file:///Users/berke/aigent/backend/app/main.py) — FastAPI Control Plane (`v0.4.0`) with CORS (`localhost:5173`, `localhost:3000`), `X-User-Id` RBAC dependency, structured exception handlers (`403`/`404`/`400`/`409`), and endpoints: `GET /api/health`, `POST /api/projects`, `GET /api/projects`, `POST /api/runs`, `GET /api/runs/{run_id}`, `POST /api/runs/{run_id}/decision`.
- [`backend/app/flow/aigent_flow.py`](file:///Users/berke/aigent/backend/app/flow/aigent_flow.py) & [`backend/app/tools/git_ops.py`](file:///Users/berke/aigent/backend/app/tools/git_ops.py) — Preserved `.aigent_project.json` in workspace `.gitignore` and materialization; added `change_summary` property and optional `commit_message` / `approver_id` support to `approve_and_merge()` and `reject_and_rollback()`.
- [`backend/tests/test_phase4_api.py`](file:///Users/berke/aigent/backend/tests/test_phase4_api.py) — Fast deterministic `TestClient` suite verifying health, project creation/duplication, RBAC `403` enforcement, async polling to `AWAITING_APPROVAL`, HITL `approve` (`APPROVED_MERGED` + `merge_commit`), and HITL `reject` (`REJECTED` + untouched `main`).

### Phase 5: Antigravity-Style Flat-Prompt Frontend UI (2026-12-12)
- [`frontend/package.json`](file:///Users/berke/aigent/frontend/package.json), [`frontend/vite.config.ts`](file:///Users/berke/aigent/frontend/vite.config.ts), [`frontend/tailwind.config.js`](file:///Users/berke/aigent/frontend/tailwind.config.js), [`frontend/postcss.config.js`](file:///Users/berke/aigent/frontend/postcss.config.js), & [`frontend/index.html`](file:///Users/berke/aigent/frontend/index.html) — Air-gapped Vite + React 18 + TypeScript + Tailwind CSS v3 + `lucide-react` setup on port `5173` (zero external CDNs, fonts, or telemetry).
- [`frontend/src/api/client.ts`](file:///Users/berke/aigent/frontend/src/api/client.ts) — Typed HTTP client talking exclusively to `http://127.0.0.1:8000/api` (`VITE_API_BASE_URL`), attaching `X-User-Id` on every request (`checkHealth`, `listProjects`, `createProject`, `startRun`, `getRunStatus`, `submitDecision`) and surfacing structured `403`/`400`/`404`/`409` messages.
- [`frontend/src/components/TopBar.tsx`](file:///Users/berke/aigent/frontend/src/components/TopBar.tsx) — Live Ollama air-gapped health pill, project switcher + `+ New Project`, immutable `FrameworkLock` pill (`🔒 Framework · Pattern · Language`), and `X-User-Id` RBAC user switcher.
- [`frontend/src/components/NewProjectModal.tsx`](file:///Users/berke/aigent/frontend/src/components/NewProjectModal.tsx) — Upfront project initialization modal locking `target_framework`, `architecture_pattern`, and auto-filled `language`.
- [`frontend/src/components/PromptBar.tsx`](file:///Users/berke/aigent/frontend/src/components/PromptBar.tsx) — Flat natural-language Epic prompt bar connected to the Orchestrator with framework-matched quick-fill example chips and `⌘/Ctrl + Enter` dispatch.
- [`frontend/src/components/ExecutionPipeline.tsx`](file:///Users/berke/aigent/frontend/src/components/ExecutionPipeline.tsx) — Horizontal 5-stage stepper (`PLANNING` → `ARCHITECTING` → `CODING` → `QA_VERIFYING` → `AWAITING_APPROVAL`), `retry_count / 3` badge, `aigent/<run_id>` branch pill, and collapsible WBS / Architecture / QA drawers.
- [`frontend/src/components/ApprovalGateCard.tsx`](file:///Users/berke/aigent/frontend/src/components/ApprovalGateCard.tsx) — Interactive HITL gate with color-coded unified `git diff` viewer, optional commit message input, **Approve & Merge to `main`** / **Reject & Rollback** actions, and terminal outcome banners (`APPROVED_MERGED`, `REJECTED`, `HALTED_CIRCUIT_BREAKER`).
- [`frontend/src/App.tsx`](file:///Users/berke/aigent/frontend/src/App.tsx) — High-contrast `bg-zinc-950` dark assembly with 2s run polling while in-flight and automatic stop on paused/terminal stages.
- [`backend/app/main.py`](file:///Users/berke/aigent/backend/app/main.py) & [`backend/app/services/run_manager.py`](file:///Users/berke/aigent/backend/app/services/run_manager.py) — Added `http://127.0.0.1:5173` / `http://127.0.0.1:3000` CORS origins and auto-restored project owner RBAC grants from `.aigent_project.json` across backend reloads.

### Tests, Tooling & Reference Docs
- [`backend/tests/test_phase2_flow.py`](file:///Users/berke/aigent/backend/tests/test_phase2_flow.py) — Tests boilerplate/sandbox isolation (`FrameworkLock` immutability & `../escape` rejection), deterministic 3-strike circuit breaker halt (`HALTED_CIRCUIT_BREAKER`), and live local Ollama FastAPI Task Tracker E2E flow.
- [`backend/tests/test_nextjs_website.py`](file:///Users/berke/aigent/backend/tests/test_nextjs_website.py) — Separate test suite for Next.js App Router boilerplate + TSX validator (`test_nextjs_boilerplate_and_static_validator`) and live local Ollama Next.js portfolio generation (`test_nextjs_portfolio_website_local_ollama`) with `flow.usage_metrics` token usage reporting.
- [`.vscode/settings.json`](file:///Users/berke/aigent/.vscode/settings.json) — Configures `python.defaultInterpreterPath` (`${workspaceFolder}/backend/.venv/bin/python`) and `python.analysis.extraPaths` (`backend`, `workspaces/proj-phase2-tasks`).
- [`.gitignore`](file:///Users/berke/aigent/.gitignore), [`README.md`](file:///Users/berke/aigent/README.md), & [`workspaces/.gitkeep`](file:///Users/berke/aigent/workspaces/.gitkeep) — Added comprehensive GitHub documentation (full clone/install/2-terminal run/test/generated-app guide, Mermaid architecture diagram, API reference, and configuration table), workspace ignore rules, initialized local Git repo on `main`, and installed GitHub CLI (`gh`).
- [`PHASE2_EXPLANATION.txt`](file:///Users/berke/aigent/PHASE2_EXPLANATION.txt) & [`PHASE2_TEST_OUTPUT.txt`](file:///Users/berke/aigent/PHASE2_TEST_OUTPUT.txt) — Phase 2 code explanation and saved FastAPI `pytest` log.

---

## 3. Verified Results & Generated Demo Workspaces

1. **FastAPI Flow (`tests/test_phase2_flow.py`):**
   - **Result:** `3 passed in 123.30s` (`FINAL STAGE: AWAITING_APPROVAL`, `RETRIES USED: 0`)
   - **Workspace:** [`workspaces/proj-phase2-tasks/`](file:///Users/berke/aigent/workspaces/proj-phase2-tasks) (`src/domain/task.py`, `src/services/task_service.py`, `src/routers/health.py`, `src/routers/tasks_router.py`, `src/main.py`, `tests/test_health.py`, `tests/test_tasks.py`).
   - *(Also updated `workspaces/proj-phase2-tasks/src/domain/task.py` earlier during inspection to replace deprecated `datetime.utcnow()` with `_utc_now()` using `datetime.now(timezone.utc)`; note re-running `test_phase2_flow.py` overwrites that workspace from the latest Coding Squad output.)*

2. **Next.js Flow (`tests/test_nextjs_website.py`):**
   - **Result:** `2 passed in 293.24s` (`FINAL STAGE: AWAITING_APPROVAL`, `RETRIES USED: 1`, `TOKEN USAGE (CrewAI Flow): total=11457, prompt=8710, completion=2747, requests=6`)
   - Verified with both air-gapped TSX static checks and `npx --no-install tsc --noEmit`.
   - **Workspace:** [`workspaces/proj-website-demo/`](file:///Users/berke/aigent/workspaces/proj-website-demo) (`tailwind.config.ts`, `postcss.config.mjs`, `src/app/layout.tsx`, `src/app/page.tsx`, `src/components/HeroSection.tsx`, `src/components/ProjectShowcaseCard.tsx`, `src/components/ContactForm.tsx`).
   - Verified live rendering in browser via `npm install && npm run dev` at `http://localhost:3000` with dark-mode Tailwind CSS styling.

3. **Phase 3 Security, Git Sandboxing & Phase 2 Unit Suite (`tests/test_phase3_security_git.py` + `tests/test_phase2_flow.py -k "not local_ollama"`):**
   - **Result:** `7 passed, 1 deselected in 6.34s` with **0 warnings**.
   - Verified unauthorized `user_id` blocking before LLM/disk access, `VIEWER`/`ENGINEER`/`ADMIN` RBAC permissions, `aigent/<run_id>` isolation + `--no-ff` merge to `main` + ephemeral diff wipe, `reject_and_rollback()` leaving `main` unmodified, and Next.js missing `public/` image QA rejection.

4. **Phase 4 API + Phase 3 Security/Git + Phase 2 Unit Suite (`tests/test_phase4_api.py` + `tests/test_phase3_security_git.py` + `tests/test_phase2_flow.py -k "not local_ollama"`):**
   - **Result:** `11 passed, 1 deselected in 7.86s` with **0 warnings**.
   - Verified `GET /api/health`, `POST/GET /api/projects` + duplicate `400`, RBAC `403` on missing/unauthorized `X-User-Id`, non-blocking `POST /api/runs` (`202`) + polling `GET /api/runs/{run_id}`, HITL `approve` (`APPROVED_MERGED` + `merge_commit` + wiped `pending_diff`), and HITL `reject` (`REJECTED` + untouched `main`).

5. **Phase 5 Frontend Build (`npm run build` in `frontend/`):**
   - **Result:** `tsc -b && vite build` succeeded in `963ms` with **0 TypeScript/Vite errors** and **0 npm vulnerabilities**.

6. **QA → Coder Retry Loop & Next.js Prompt/Static Validation Polish (`crews.py`, `aigent_flow.py`, `state.py`):**
   - Fixed prompt truncation & recency attention on QA retries: moved `URGENT QA FAILURE ON PREVIOUS ATTEMPT` (`error_trace`) to the **very bottom** of `Task.description`, replaced the bloated 9-file boilerplate `git diff` with clean coder-submitted file snapshots (`AigentState.previous_files_context`, wiped on approve/reject), compacted starter boilerplate listing on `retry_count > 0`, and passed `extra_body={"options": {"num_ctx": 8192}}` (`context_window_size=8192`).
   - Strengthened Next.js coder rules and air-gapped static checks (`_validate_nextjs_workspace`): line-1 `"use client";` guidance on interactive components and `src/app/page.tsx`, explicit check catching invalid TypeScript symbol imports from `.css` files (e.g. `import { Feature } from '@/app/globals.css'`), and explicit check catching unimported React hooks (`useState`, `useEffect`, etc.).
   - Added Next.js vertical landing-page layout rules in `crews.py` (`min-h-screen bg-slate-950 text-slate-100`, `<header>`, `<section>` blocks in `max-w-6xl mx-auto px-6 py-16 space-y-20`, forbidding bare horizontal `flex` on `<main>`, forbidding placeholder `"Feature 1"` copy and full-page `onClick` wrappers).
   - Fixed `AigentControlPlane.start_run()` in `run_manager.py` to hydrate `.aigent_project.json` + owner RBAC before `rbac_manager.authorize(...)` so `POST /api/runs` works immediately after `uvicorn --reload` without requiring a frontend page refresh.
   - **Surgical Broken-File Delta Retries & Zero-Token Auto-Heal (`aigent_flow.py`, `crews.py`, `state.py`):**
     - Added `_auto_heal_source()` during workspace materialization to deterministically fix trivial 1-line `7B` omissions in **0 LLM tokens** before QA runs: auto-prepending `"use client";` on interactive `.tsx`/`.jsx`, auto-importing missing React hooks (`useState`, `useEffect`, etc.) from `"react"`, and auto-fixing bare `TestClient()` -> `TestClient(app)` in FastAPI tests.
     - Added `AigentState.submitted_files_map` (auto-wiped on `approve_and_merge()` / `reject_and_rollback()`) and `prior_submitted_files` support in `materialize_submission_in_workspace()` so healthy files from prior attempts stay preserved on disk during retries while keeping the complete unified `git diff` against `main` for HITL approval.
     - Added `select_broken_files_for_retry()` and a lean `SURGICAL QA REPAIR MODE` prompt in `run_coding_crew()` on `retry_count > 0` that omits WBS, ArchitectureSpec, Boilerplate, and healthy file source code—sending **only** the broken file(s) referenced in `error_trace` and instructing `qwen2.5-coder:7b` to return **only** the patched file(s) (~70–85% token reduction on retries).
   - **Result:** `15 passed, 2 deselected` in `tests/test_phase4_api.py`, `tests/test_phase3_security_git.py`, `tests/test_phase2_flow.py`, and `tests/test_nextjs_website.py`.

---

## 4. Quick Commands to Run AIGENT (2-Terminal Full Stack)

Ensure local Ollama is running (`http://localhost:11434`) with `qwen2.5:7b` and `qwen2.5-coder:7b` available (`ollama list`).

```zsh
# Terminal 1 — Start AIGENT FastAPI Control Plane (port 8000)
cd /Users/berke/aigent/backend
source .venv/bin/activate
PYTHONPATH=. uvicorn app.main:app --reload --port 8000

# Terminal 2 — Start AIGENT Flat-Prompt Frontend UI (http://127.0.0.1:5173)
cd /Users/berke/aigent/frontend
npm run dev
```

### Verification Suites
```zsh
# Fast Phase 4 API + Phase 3 RBAC/Git + Phase 2 unit tests (no Ollama needed)
cd /Users/berke/aigent/backend
source .venv/bin/activate
PYTHONPATH=. pytest tests/test_phase4_api.py tests/test_phase3_security_git.py tests/test_phase2_flow.py -k "not local_ollama" -v

# Full live local Ollama E2E tests (FastAPI & Next.js)
PYTHONPATH=. pytest tests/test_phase2_flow.py -v -s
PYTHONPATH=. pytest tests/test_nextjs_website.py -v -s

# Production frontend typecheck & bundle check
cd /Users/berke/aigent/frontend
npm run build
```

*(Note: Running CrewAI tests inside a restricted sandbox that blocks `/Users/berke/Library/Application Support/crewai/credentials/secret.key` requires running outside that restriction.)*
