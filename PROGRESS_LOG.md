# AIGENT — Development Progress Log & Session Memory

**Date:** 2026-11-26  
**Milestone:** Phase 2 Complete + Next.js App Router Generation & Verification Added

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

### Tests, Tooling & Reference Docs
- [`backend/tests/test_phase2_flow.py`](file:///Users/berke/aigent/backend/tests/test_phase2_flow.py) — Tests boilerplate/sandbox isolation (`FrameworkLock` immutability & `../escape` rejection), deterministic 3-strike circuit breaker halt (`HALTED_CIRCUIT_BREAKER`), and live local Ollama FastAPI Task Tracker E2E flow.
- [`backend/tests/test_nextjs_website.py`](file:///Users/berke/aigent/backend/tests/test_nextjs_website.py) — Separate test suite for Next.js App Router boilerplate + TSX validator (`test_nextjs_boilerplate_and_static_validator`) and live local Ollama Next.js portfolio generation (`test_nextjs_portfolio_website_local_ollama`) with `flow.usage_metrics` token usage reporting.
- [`.vscode/settings.json`](file:///Users/berke/aigent/.vscode/settings.json) — Configures `python.defaultInterpreterPath` (`${workspaceFolder}/backend/.venv/bin/python`) and `python.analysis.extraPaths` (`backend`, `workspaces/proj-phase2-tasks`).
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

---

## 4. Quick Commands to Resume Development

Ensure local Ollama is running (`http://localhost:11434`) with `qwen2.5:7b` and `qwen2.5-coder:7b` available (`ollama list`).

```zsh
# 1. Run FastAPI Phase 2 tests (full live local Ollama suite)
cd /Users/berke/aigent/backend
source .venv/bin/activate
PYTHONPATH=. pytest tests/test_phase2_flow.py -v -s

# 2. Run Next.js website generation & verification suite
cd /Users/berke/aigent/backend
source .venv/bin/activate
PYTHONPATH=. pytest tests/test_nextjs_website.py -v -s

# 3. Preview generated Next.js portfolio site
cd /Users/berke/aigent/workspaces/proj-website-demo
npm run dev
```

*(Note: Running CrewAI tests inside a restricted sandbox that blocks `/Users/berke/Library/Application Support/crewai/credentials/secret.key` requires running outside that restriction.)*

---

## 5. Known Minor Issues & Next Steps (Phase 3+)

### Minor Polish Items
- **Placeholder `<img>` paths in Next.js:** `qwen2.5-coder:7b` emitted `<img src='/project1.jpg' ... />` inside `workspaces/proj-website-demo/src/app/page.tsx` even though `public/project*.jpg` does not exist (showing `[?]` icons in the browser). Adding a check in `_validate_nextjs_workspace` for missing local `/...` image assets in `public/` (or auto-enforcing Tailwind gradient/SVG placeholders) would catch this during QA.
- **Pydantic deprecation warning in `backend/app/config.py`:** `Settings` uses legacy `class Config:` instead of `model_config = SettingsConfigDict(env_file=".env")`.

### Planned Next Milestones (Phase 3 & Frontend)
1. **RBAC Security (`backend/app/security/rbac.py`):** Enforce `user_id` access checks against every requested `project_id` on all API routes and workspace operations.
2. **FastAPI Control-Plane API (`backend/`):** Expose endpoints to initialize projects with immutable `FrameworkLock`, trigger `AigentFlow`, stream/poll run state (`AigentState`), and handle stateless HITL Approve/Reject actions (`approve_and_merge()`).
3. **Project-Scoped Git Sandboxing:** Branch/commit/diff/merge automation strictly inside `workspaces/<project_id>/` (no silent merges onto `main`).
4. **Frontend UI (`frontend/`):** Flat-prompt natural language input connected to the Orchestrator, upfront `FrameworkLock` selectors on project initialization, and an interactive HITL Approval Gate card displaying modified files, unified diffs, and QA results.
