# AIGENT — Project Rules & Engineering Constraints

> **Notice to AI Coding Agents (Antigravity / Cursor / Copilot):**
> Read this file before modifying any code. Every rule below is a hard architectural and security requirement for **AIGENT (Multi-Agent AI Supported Management System)** targeting closed, air-gapped software houses.

---

## 1. 100% Local AI Only (Air-Gapped Requirement)
* **NO Cloud LLM APIs:** Never introduce OpenAI, Anthropic, Google Gemini API, or any external cloud inference endpoints. Do not require `OPENAI_API_KEY` or external telemetry.
* **Local Ollama Endpoint:** All LLM calls must route through `http://localhost:11434` via CrewAI's `LLM` class (`app/config.py`).
* **Hardware Budget (Apple M2, 16GB Unified Memory):**
  * Reasoning / Orchestration / Architecture tier: `ollama/qwen2.5:7b`
  * Coding Squad / QA tier: `ollama/qwen2.5-coder:7b`
  * Assume `OLLAMA_MAX_LOADED_MODELS=1`. Do not add extra model families that cause memory thrashing.

---

## 2. Core Architecture & CrewAI Flow Governance
* **Deterministic Orchestration:** All multi-agent execution must be wrapped in a **CrewAI Python Flow** (`@start`, `@listen`, `@router`) using the shared Pydantic state (`AigentState` in `app/schemas/state.py`).
* **Four Distinct Logical Agents:**
  1. **Orchestrator Agent:** Decomposes Epics into WBS/tasks, dispatches work, enforces circuit breakers, and prepares the final HITL Change Summary.
  2. **Architect Agent:** Produces DB schemas, system designs, and API contracts with 0% architectural drift.
  3. **Coding Squad Agent:** Writes modular business logic on top of pre-loaded framework boilerplates (`app/boilerplates/`).
  4. **QA & Review Agent:** Runs local `pytest` suites and static checks, returning structured pass/fail reports and error traces.
* **Immutable Framework Lock:** `FrameworkLock` (`target_framework`, `architecture_pattern`, `language`) is set on the first user prompt and marked `frozen=True`. Never allow downstream agents or routes to mutate it.
* **Hard Circuit Breaker:** Enforce `retry_count < 3` on QA-to-Coding loops. On the 3rd failure, transition state to `HALTED_CIRCUIT_BREAKER` and stop execution cleanly.
* **Structured Outputs:** Use strict Pydantic models (`output_pydantic`) for all inter-agent handoffs to minimize token waste and parsing errors.

---

## 3. Memory Security & Zero-Leakage Isolation
* **Project-Scoped Sandboxing:** All generated code, Git branches, test runs, and temporary artifacts must live strictly inside `workspaces/<project_id>/`.
* **No Cross-Project Memory:** Never create a global shared vector database or persistent cross-project memory store.
* **Ephemeral Sprint Memory:** Short-term sprint state, pending diffs, and intermediate traces must be auto-wiped immediately after human approval and merge.
* **RBAC:** Every API endpoint and workspace operation must validate `user_id` access against the requested `project_id` via `app/security/rbac.py`.

---

## 4. Human-in-the-Loop (HITL) & Frontend UX
* **No Silent Merges:** Agents must never directly overwrite main branches or apply final changes without explicit human confirmation.
* **Stateless Pause/Resume:** The Flow must pause at `AWAITING_APPROVAL`, return a clear **Change Summary** (modified files, unified diffs, QA test results) to the frontend, and only merge/apply upon receiving an explicit Approve action.
* **Flat-Prompt UI:** The frontend (`frontend/`) exposes a single clean natural-language prompt bar connected to the Orchestrator, plus upfront Framework/Architecture lock selectors on project initialization and an interactive Approval Gate card.

---

## 5. Development & Verification Standards
* Keep Python dependencies inside `backend/.venv` and run tests from `backend/` using `PYTHONPATH=. pytest -v`.
* Do not hardcode absolute paths; derive workspace paths from `settings.workspaces_root`.
* Preserve the repository structure under `aigent/backend/` and `aigent/frontend/`.