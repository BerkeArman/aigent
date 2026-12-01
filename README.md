# AIGENT — Air-Gapped Multi-Agent AI Software Management System

**AIGENT** is a 100% local, air-gapped multi-agent software engineering orchestration system built on **CrewAI Flows** and **Ollama**. It is designed for closed software houses and local developer workstations with zero cloud LLM API dependencies and zero external telemetry.

---

## Core Architecture

AIGENT orchestrates four distinct logical agents inside a deterministic `CrewAI Flow` (`AigentFlow(Flow[AigentState])`) using a two-tier 7B local model budget optimized for 16GB unified memory (Apple M2, `OLLAMA_MAX_LOADED_MODELS=1`):

1. **Orchestrator Agent (`ollama/qwen2.5:7b`)** — Decomposes Epics into structured Work Breakdown Structures (`WBSOutput` / `WorkOrder`) and prepares the final Human-in-the-Loop (HITL) Change Summary.
2. **Architect Agent (`ollama/qwen2.5:7b`)** — Produces domain schemas, API/component contracts, and module layouts (`ArchitectureSpec`) with 0% architectural drift from the immutable `FrameworkLock`.
3. **Coding Squad Agent (`ollama/qwen2.5-coder:7b`)** — Writes modular business logic, UI components, and tests (`CodeSubmission`) on top of pre-loaded framework boilerplates (`backend/app/boilerplates/`).
4. **QA & Review Agent (`ollama/qwen2.5-coder:7b`)** — Runs local static checks and test suites (`ast.parse` + isolated `pytest` for FastAPI; air-gapped TypeScript/JSX static checks + optional offline `tsc --noEmit` for Next.js) and returns a structured `QAReport`.

### Governance & Safety Guarantees
- **100% Local Ollama (`http://localhost:11434`):** No cloud APIs, no `OPENAI_API_KEY`, and CrewAI external tracing/telemetry disabled.
- **Immutable `FrameworkLock` (`frozen=True`):** Locks `target_framework` (`FastAPI`, `Next.js`, `Spring Boot`, `Express`), `architecture_pattern`, and `language` on the initial prompt.
- **Hard Circuit Breaker (`retry_count < 3`):** QA failures loop back to the Coding Squad with the exact `error_trace` and previous diff; on the 3rd consecutive failure, the flow halts cleanly at `HALTED_CIRCUIT_BREAKER`.
- **Workspace Sandboxing:** All generated code, diffs, and test runs stay strictly inside `workspaces/<project_id>/`.
- **Human-in-the-Loop Pause Gate:** Flows pause at `AWAITING_APPROVAL` with a unified diff and Change Summary—no silent merges without explicit approval (`approve_and_merge()`).

---

## Repository Structure

```text
aigent/
├── aigent_project_rules.md       # Hard architectural & security constraints
├── PROGRESS_LOG.md               # Session handoff & milestone status
├── backend/
│   ├── requirements.txt          # Python dependencies
│   ├── app/
│   │   ├── config.py             # Local Ollama & circuit breaker settings
│   │   ├── schemas/              # AigentState, FrameworkLock, and output_pydantic artifacts
│   │   ├── boilerplates/         # Starter templates (FastAPI, Next.js, Spring Boot, Express)
│   │   ├── flow/                 # CrewAI crews (crews.py) and AigentFlow (aigent_flow.py)
│   │   ├── security/             # Reserved for Phase 3 RBAC (rbac.py)
│   │   └── tools/                # Reserved for custom sandbox tools
│   └── tests/
│       ├── test_phase1_smoke.py      # Phase 1 lock immutability & Ollama smoke check
│       ├── test_phase2_flow.py       # FastAPI E2E flow + 3-strike circuit breaker tests
│       └── test_nextjs_website.py    # Next.js App Router website E2E + TSX validator tests
└── workspaces/                   # Project-scoped sandbox outputs (ignored by Git)
```

---

## Quick Start (Team Setup)

### 1. Prerequisites
- **Python 3.11+**
- **Ollama** installed and running at `http://localhost:11434`
- **Node.js / npm** (optional, for previewing generated Next.js websites)

### 2. Pull Required Local Models
```zsh
ollama pull qwen2.5:7b
ollama pull qwen2.5-coder:7b
```
*(On 16GB RAM machines, set `OLLAMA_MAX_LOADED_MODELS=1` to avoid memory thrashing.)*

### 3. Install Backend Dependencies
```zsh
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 4. Run Verification Suites
```zsh
cd backend
source .venv/bin/activate

# FastAPI end-to-end flow + circuit breaker tests
PYTHONPATH=. pytest tests/test_phase2_flow.py -v -s

# Next.js App Router + Tailwind website generation & verification tests
PYTHONPATH=. pytest tests/test_nextjs_website.py -v -s
```
