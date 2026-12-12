from __future__ import annotations

import os
import re
from pathlib import Path

# Air-gapped enforcement: disable external telemetry & cloud tracing prior to CrewAI import
os.environ.setdefault("CREWAI_TRACING_ENABLED", "false")
os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
os.environ.setdefault("OTEL_SDK_DISABLED", "true")

from crewai import Agent, Crew, LLM, Task

from app.boilerplates import format_boilerplate_context
from app.config import settings
from app.schemas.artifacts import (
    ArchitectureSpec,
    CodeSubmission,
    QAReport,
    WBSOutput,
)
from app.schemas.state import AigentState


def get_reasoning_llm() -> LLM:
    """Tier 1 LLM (ollama/qwen2.5:7b) for Orchestrator and Architect."""
    return LLM(
        model=settings.reasoning_model,
        base_url=settings.ollama_base_url,
        temperature=0.0,
        context_window_size=8192,
        extra_body={"options": {"num_ctx": 8192}},
    )


def get_coding_llm(temperature: float = 0.0) -> LLM:
    """Tier 2 LLM (ollama/qwen2.5-coder:7b) for Coding Squad and QA & Review."""
    return LLM(
        model=settings.coding_model,
        base_url=settings.ollama_base_url,
        temperature=temperature,
        context_window_size=8192,
        extra_body={"options": {"num_ctx": 8192}},
    )


def create_orchestrator_agent(llm: LLM | None = None) -> Agent:
    return Agent(
        role="AIGENT Orchestrator Agent",
        goal=(
            "Decompose software Epics into deterministic Work Breakdown Structures "
            "(WBS) while strictly honoring the immutable FrameworkLock."
        ),
        backstory=(
            "Lead engineering orchestrator in an air-gapped software house. "
            "Produces concise, structured work orders with zero architectural drift."
        ),
        llm=llm or get_reasoning_llm(),
        allow_delegation=False,
        verbose=False,
    )


def create_architect_agent(llm: LLM | None = None) -> Agent:
    return Agent(
        role="AIGENT Architect Agent",
        goal=(
            "Produce concrete domain schemas, API contracts, and module layouts "
            "with 0% architectural drift from the locked framework and pattern."
        ),
        backstory=(
            "Principal software architect specializing in modular air-gapped services. "
            "Never introduces unauthorized frameworks or cloud dependencies."
        ),
        llm=llm or get_reasoning_llm(),
        allow_delegation=False,
        verbose=False,
    )


def create_coding_agent(llm: LLM | None = None) -> Agent:
    return Agent(
        role="AIGENT Coding Squad Agent",
        goal=(
            "Implement clean, modular business logic and runnable unit tests "
            "on top of the pre-loaded framework boilerplate."
        ),
        backstory=(
            "Senior implementation squad writing self-contained, testable code "
            "strictly adhering to the Architect's contracts and QA feedback."
        ),
        llm=llm or get_coding_llm(),
        allow_delegation=False,
        verbose=False,
    )


def create_qa_agent(llm: LLM | None = None) -> Agent:
    return Agent(
        role="AIGENT QA & Review Agent",
        goal=(
            "Evaluate local pytest execution results and static checks, returning "
            "accurate pass/fail QA reports and actionable error traces."
        ),
        backstory=(
            "Rigorous quality gatekeeper for an air-gapped software house. "
            "Never approves code when pytest or static verification fails."
        ),
        llm=llm or get_coding_llm(),
        allow_delegation=False,
        verbose=False,
    )


def run_orchestrator_wbs_crew(state: AigentState) -> WBSOutput:
    """Run Orchestrator Agent (qwen2.5:7b) to decompose the Epic into a WBS."""
    if state.lock is None:
        raise ValueError("FrameworkLock must be set before running Orchestrator.")

    focus_hint = (
        "Keep work orders focused on modular React/TypeScript components under "
        "`src/components/`, Tailwind CSS styling, interactive form state, and "
        "page wiring in `src/app/page.tsx`."
        if state.lock.target_framework == "Next.js"
        else "Keep work orders focused on domain models, service logic, API endpoints, "
        "and automated unit tests."
    )

    orchestrator = create_orchestrator_agent()
    task = Task(
        description=(
            f"Decompose the following Epic into 2 to 4 concrete WorkOrders.\n"
            f"Epic: {state.epic_prompt}\n"
            f"Immutable FrameworkLock:\n"
            f"  - target_framework: {state.lock.target_framework}\n"
            f"  - architecture_pattern: {state.lock.architecture_pattern}\n"
            f"  - language: {state.lock.language}\n"
            f"{focus_hint}"
        ),
        expected_output="Valid JSON matching WBSOutput (epic_summary and work_orders).",
        output_pydantic=WBSOutput,
        agent=orchestrator,
    )
    crew = Crew(
        agents=[orchestrator],
        tasks=[task],
        memory=False,
        tracing=False,
        verbose=False,
    )
    result = crew.kickoff()
    if result.pydantic is None:
        raise RuntimeError("Orchestrator Agent failed to return structured WBSOutput.")
    return result.pydantic


def run_architect_crew(state: AigentState, wbs: WBSOutput) -> ArchitectureSpec:
    """Run Architect Agent (qwen2.5:7b) to produce the ArchitectureSpec."""
    if state.lock is None:
        raise ValueError("FrameworkLock must be set before running Architect.")

    if state.lock.target_framework == "Next.js":
        framework_rules = (
            "STRICT DIRECTORY & IMPORT CONVENTIONS (Next.js App Router / TypeScript):\n"
            "  - Use ONLY `src/components/` for modular React/TypeScript UI components (`.tsx`) "
            "and `src/app/page.tsx` as the main page entrypoint.\n"
            "  - Preserve starter boilerplate files: `package.json`, `tsconfig.json`, "
            "`next.config.mjs`, `src/app/globals.css`, and `src/app/layout.tsx`.\n"
            "  - Use `@/components/<Name>` path aliases (configured in `tsconfig.json`) and clean "
            "Tailwind CSS utility classes. No external UI/icon packages required.\n"
            "  - In `db_schema`, describe client-side TypeScript interfaces/props; in `api_contracts`, "
            "describe component props and interactive form state; in `module_layout`, list exact "
            "`src/components/*.tsx` paths and `src/app/page.tsx`."
        )
    else:
        framework_rules = (
            "STRICT DIRECTORY & IMPORT CONVENTIONS (FastAPI / Python):\n"
            "  - Use ONLY these exact directories: `src/domain/`, `src/services/` (plural — "
            "FORBID `src/service/`), `src/routers/`, `src/main.py`, and `tests/`.\n"
            "  - Preserve `src/routers/health.py`, `src/main.py` (which includes `health_router`), "
            "and `tests/test_health.py`.\n"
            "  - All imports in Python modules MUST use absolute `src.` prefixes "
            "(`from src.domain...`, `from src.services...`, `from src.routers...`) and "
            "`from src.main import app` in `tests/`.\n"
            "  - Use lowercase Python 3.13 built-in `list[...]` and `dict[...]` in `api_contracts` "
            "(do NOT write `List[...]` or `Dict[...]` and do NOT use FastAPI `Depends()`).\n"
            "  - Design clean in-memory storage (no external DB servers required) and specify "
            "exact JSON request/response schemas and HTTP status codes (POST=201, GET=200) in `api_contracts`."
        )

    architect = create_architect_agent()
    task = Task(
        description=(
            f"Design the system architecture for Epic: {state.epic_prompt}\n"
            f"WBS Summary: {wbs.epic_summary}\n"
            f"Work Orders: {[wo.model_dump() for wo in wbs.work_orders]}\n"
            f"STRICT IMMUTABLE LOCK (0% drift allowed):\n"
            f"  - enforced_framework MUST be '{state.lock.target_framework}'\n"
            f"  - enforced_architecture MUST be '{state.lock.architecture_pattern}'\n"
            f"  - language: '{state.lock.language}'\n"
            f"{framework_rules}"
        ),
        expected_output=(
            "Valid JSON matching ArchitectureSpec with enforced_framework, "
            "enforced_architecture, db_schema, api_contracts, and module_layout."
        ),
        output_pydantic=ArchitectureSpec,
        agent=architect,
    )
    crew = Crew(
        agents=[architect],
        tasks=[task],
        memory=False,
        tracing=False,
        verbose=False,
    )
    result = crew.kickoff()
    if result.pydantic is None:
        raise RuntimeError(
            "Architect Agent failed to return structured ArchitectureSpec."
        )
    return result.pydantic


_PREV_FILE_BLOCK_RE = re.compile(
    r"^--- FILE:\s*(.+?)\s*---\n([\s\S]*?)(?=^--- FILE:|\Z)",
    re.MULTILINE,
)


def _extract_submitted_files(state: AigentState) -> dict[str, str]:
    """Return map of previously submitted files from state (or parsed fallback context)."""
    if state.submitted_files_map:
        return dict(state.submitted_files_map)
    parsed: dict[str, str] = {}
    if state.previous_files_context:
        for match in _PREV_FILE_BLOCK_RE.finditer(state.previous_files_context):
            parsed[match.group(1).strip()] = match.group(2).rstrip() + "\n"
    return parsed


def select_broken_files_for_retry(
    state: AigentState,
) -> tuple[dict[str, str], list[str]]:
    """Pinpoint ONLY the broken files referenced in error_trace so retries avoid reading/rewriting healthy code."""
    files_map = _extract_submitted_files(state)
    if not files_map:
        return {}, []

    trace = state.error_trace or ""
    broken_paths: list[str] = []
    generic_stems = {"index", "__init__", "main", "page", "layout", "app"}

    for rel_path in sorted(files_map):
        p = Path(rel_path)
        stem_hit = (
            p.stem not in generic_stems
            and len(p.stem) >= 4
            and re.search(rf"\b{re.escape(p.stem)}\b", trace) is not None
        )
        if rel_path in trace or p.name in trace or stem_hit:
            broken_paths.append(rel_path)

    # For FastAPI HTTP status assertion mismatches in tests/, also expose router/main contracts
    if (
        state.lock is not None
        and state.lock.target_framework == "FastAPI"
        and broken_paths
        and all(bp.startswith("tests/") for bp in broken_paths)
        and "AssertionError" in trace
    ):
        for rel_path in sorted(files_map):
            if (
                rel_path == "src/main.py" or rel_path.startswith("src/routers/")
            ) and rel_path not in broken_paths:
                broken_paths.append(rel_path)

    if not broken_paths:
        broken_paths = sorted(files_map.keys())

    broken_files = {p: files_map[p] for p in broken_paths}
    healthy_paths = [p for p in sorted(files_map) if p not in broken_files]
    return broken_files, healthy_paths


def run_coding_crew(
    state: AigentState, boilerplate: dict[str, str]
) -> CodeSubmission:
    """Run Coding Squad Agent (qwen2.5-coder:7b) on top of framework boilerplate (or surgical delta mode on retry)."""
    if state.lock is None:
        raise ValueError("FrameworkLock must be set before running Coding Squad.")

    coder_temp = 0.2 if state.retry_count > 0 else 0.0
    coder = create_coding_agent(llm=get_coding_llm(temperature=coder_temp))

    # SURGICAL DELTA RETRY PATH: Inspect & patch ONLY broken files (saves 70-85% tokens)
    broken_files, healthy_paths = (
        select_broken_files_for_retry(state)
        if (state.retry_count > 0 and state.error_trace)
        else ({}, [])
    )
    if state.retry_count > 0 and state.error_trace and broken_files:
        print(
            f"\n[QA RETRY #{state.retry_count}] Surgical delta repair targeting ONLY broken file(s): "
            f"{list(broken_files.keys())} (preserving {len(healthy_paths)} healthy file(s))\n"
            f"Error trace:\n{state.error_trace}\n",
            flush=True,
        )
        broken_code_dump = "\n\n".join(
            f"--- FILE: {path} ---\n{content.rstrip()}"
            for path, content in broken_files.items()
        )
        if state.lock.target_framework == "Next.js":
            compact_rules = (
                "NEXT.JS SURGICAL REPAIR RULES:\n"
                "- Put `\"use client\";` on line 1 of any `.tsx` file using hooks or `onClick`/`onChange`/`onSubmit`, "
                "and import used hooks (`import { useState } from \"react\";`).\n"
                "- NEVER import TypeScript interfaces from `.css` files (`@/app/globals.css`) — define `interface` inline.\n"
                "- Use `@/components/<Name>` imports, Tailwind CSS classes only (no missing `/public` image paths), "
                "and raw valid TypeScript/JSX (no markdown ``` fences)."
            )
        else:
            compact_rules = (
                "FASTAPI SURGICAL REPAIR RULES:\n"
                "- Use exact directories (`src/domain/`, `src/services/`, `src/routers/`, `src/main.py`, `tests/`) "
                "and absolute `src.` imports + `from typing import Any, Dict, List, Optional`.\n"
                "- Always pass `app` to `TestClient(app)`, export module-level singleton service with `.clear()`, "
                "never use `Depends()`, and output raw valid Python (no markdown ``` fences)."
            )

        task = Task(
            description=(
                f"=== SURGICAL QA REPAIR MODE (RETRY #{state.retry_count}) ===\n"
                f"Epic: {state.epic_prompt}\n"
                f"Locked Constraints: Framework={state.lock.target_framework}, "
                f"Architecture={state.lock.architecture_pattern}, Language={state.lock.language}\n"
                f"Healthy files ALREADY preserved in workspace (DO NOT rewrite these unless required "
                f"to fix an import/prop mismatch): {healthy_paths}\n\n"
                f"{compact_rules}\n\n"
                f"=== BROKEN CODE TO INSPECT & FIX ===\n"
                f"{broken_code_dump}\n\n"
                f"=== EXACT QA ERRORS YOU MUST FIX RIGHT NOW ===\n"
                f"{state.error_trace}\n\n"
                "DELTA PATCH INSTRUCTIONS (MANDATORY — DO NOT REWRITE FROM SCRATCH):\n"
                "1. Fix EVERY QA error reported above in the broken file(s).\n"
                "2. Return ONLY the modified (or newly created missing) file(s) in `CodeSubmission.files`. "
                "Do NOT waste tokens re-outputting healthy files that already work — they stay preserved on disk!"
            ),
            expected_output="Valid JSON matching CodeSubmission containing ONLY the patched/created file(s).",
            output_pydantic=CodeSubmission,
            agent=coder,
        )
        crew = Crew(
            agents=[coder],
            tasks=[task],
            memory=False,
            tracing=False,
            verbose=False,
        )
        result = crew.kickoff()
        if result.pydantic is None:
            raise RuntimeError(
                "Coding Squad Agent failed to return structured CodeSubmission on retry."
            )
        return result.pydantic

    retry_section = ""
    if state.retry_count > 0 and state.error_trace:
        print(
            f"\n[QA RETRY #{state.retry_count}] Transparent error_trace from failed attempt:\n"
            f"{state.error_trace}\n",
            flush=True,
        )
        retry_section = (
            f"\n\n=== URGENT QA FAILURE ON PREVIOUS ATTEMPT (RETRY #{state.retry_count}) ===\n"
            f"EXACT QA ERRORS YOU MUST FIX RIGHT NOW:\n{state.error_trace}\n"
            f"Previous diff:\n{state.pending_diff}\n"
            "=========================================================================="
        )

    if state.lock.target_framework == "Next.js":
        implementation_rules = (
            "STRICT NEXT.JS APP ROUTER + TYPESCRIPT + TAILWIND PATTERN (FOLLOW EXACTLY):\n"
            "1. MODULAR COMPONENTS (`src/components/`): Create clean, modular React/TypeScript "
            "components under `src/components/*.tsx` (e.g., `src/components/Hero.tsx`, "
            "`src/components/ProjectShowcase.tsx`, `src/components/ContactForm.tsx`), each exporting "
            "a default React component (`export default function ...()`).\n"
            "2. MANDATORY `\"use client\";` & HOOK IMPORTS: Put `\"use client\";` as LINE 1 of "
            "`src/app/page.tsx` AND as LINE 1 of EVERY `src/components/*.tsx` file that uses "
            "`useState`, `useEffect`, `onSubmit`, `onClick`, or `onChange` (or passes callback props). "
            "Whenever you use `useState` or `useEffect`, explicitly import them from `\"react\"`:\n"
            '   "use client";\n'
            '   import { useState, type FormEvent } from "react";\n'
            "   export default function ContactForm() {\n"
            '     const [name, setName] = useState("");\n'
            '     return <form onSubmit={(e: FormEvent) => e.preventDefault()} className="space-y-4">...</form>;\n'
            "   }\n"
            "3. TAILWIND CSS ONLY (NEVER IMPORT FROM `.css`): Style all components exclusively with "
            "Tailwind CSS `className=\"...\"` utilities (e.g. `bg-slate-900 text-white rounded-xl p-6 grid gap-6`). "
            "NEVER write `import './Component.css'` and NEVER import TypeScript types/interfaces from "
            "`@/app/globals.css` — define all TypeScript `interface` declarations inline inside your `.tsx` file.\n"
            "4. WIRE INTO `src/app/page.tsx` WITH REAL VERTICAL WEBSITE LAYOUT: Start `src/app/page.tsx` "
            "with `\"use client\";` on line 1, import all created components using `@/components/<Name>`, "
            "and stack sections VERTICALLY (NEVER use bare `flex` without `flex-col` on `<main>`, which "
            "squishes sections side-by-side!). Wrap `<main>` in `<div className=\"min-h-screen bg-slate-950 "
            "text-slate-100\">` with a top `<header>`/`<nav>` bar, a `<section>` hero banner, and "
            "vertically stacked `<section>` blocks (`max-w-6xl mx-auto px-6 py-16 space-y-20`) plus a "
            "`<footer>`. Use realistic domain copy (never placeholder strings like `'Feature 1'` or "
            "`'Description of Project 1'`), and NEVER put `onClick` on a full-page wrapper `<div>`.\n"
            "5. PRESERVE BOILERPLATE CONFIGS: Do NOT overwrite `package.json`, `tsconfig.json`, "
            "`next.config.mjs`, `postcss.config.mjs`, `tailwind.config.ts`, `src/app/globals.css`, "
            "or `src/app/layout.tsx` — submit ONLY your new `src/components/*.tsx` files and updated `src/app/page.tsx`.\n"
            "6. AIR-GAPPED SELF-CONTAINED UI & STRICT PROPS: Use ONLY `react`, `next`, HTML/JSX, "
            "inline SVGs, and Tailwind CSS gradients/cards for visuals (NEVER reference non-existent "
            "`/project1.jpg` local images or external URLs). Ensure every prop passed from "
            "`src/app/page.tsx` (such as `className`) is explicitly typed on the component's props.\n"
            "7. Output raw valid TypeScript/JSX code in `files[*].content` (no markdown ``` fences)."
        )
    else:
        implementation_rules = (
            "STRICT FASTAPI IMPLEMENTATION PATTERN (FOLLOW EXACTLY):\n"
            "1. EXACT DIRECTORIES ONLY: `src/domain/`, `src/services/` (plural — NEVER `src/service/`), "
            "`src/routers/`, `src/main.py`, and `tests/`.\n"
            "2. IMPORTS: Always use absolute `src.` imports (`from src.domain...`, `from src.services...`, "
            "`from src.routers...`) and `from src.main import app` in `tests/`. Start EVERY `.py` file "
            "with `from typing import Any, Dict, List, Optional` so `List[...]` NEVER raises `NameError`.\n"
            "3. SEPARATE REQUEST & RESPONSE MODELS (`src/domain/`): Always start domain files with "
            "`from pydantic import BaseModel` and define a request body `BaseModel` "
            "(without `id`, e.g. `class TaskCreate(BaseModel): title: str; completed: bool = False`) "
            "AND a response `BaseModel` (with `id`, e.g. `class Task(BaseModel): id: int; title: str; completed: bool = False`).\n"
            "4. MODULE SINGLETON SERVICE (`src/services/`): Export ONE module-level instance at the bottom "
            "of the service file (e.g. `task_service = TaskService()` with a `clear()` method) and import "
            "that exact `task_service` variable in `src/routers/` and `tests/` — NEVER call `TaskService()` "
            "again in routers/tests and NEVER use `Depends()`.\n"
            "5. ROUTER TEMPLATE (`src/routers/`) & `src/main.py`: Follow this exact router pattern "
            "(NO `Depends` import or parameter anywhere!):\n"
            "   from typing import Any, Dict, List, Optional\n"
            "   from fastapi import APIRouter\n"
            "   from src.domain.<mod> import <Item>Create, <Item>\n"
            "   from src.services.<mod>_service import <item>_service\n"
            "   router = APIRouter()\n"
            "   @router.post('/<items>', response_model=<Item>, status_code=201)\n"
            "   def create_item(payload: <Item>Create):\n"
            "       return <item>_service.create(payload)\n"
            "   @router.get('/<items>', response_model=List[<Item>], status_code=200)\n"
            "   def get_items():\n"
            "       return <item>_service.list_all()\n"
            "   In `src/main.py`, keep `health_router` mounted and add `app.include_router(router)`.\n"
            "6. TESTS TEMPLATE (`tests/`): ALWAYS import `app` and pass `app` into `TestClient(app)` "
            "(NEVER call bare `TestClient()` without `app`!):\n"
            "   from fastapi.testclient import TestClient\n"
            "   from src.main import app\n"
            "   from src.services.<mod>_service import <item>_service\n"
            "   client = TestClient(app)\n"
            "   Call `<item>_service.clear()` at the top of EVERY test function so tests start with an "
            "empty store, and assert `status_code == 201` on POST and `status_code == 200` on GET.\n"
            "7. BACKEND-ONLY LOCK: Because FrameworkLock is `FastAPI`, generate ONLY Python REST API and "
            "`pytest` files (do NOT attempt to build React/HTML frontend files). Output raw valid Python "
            "code in `files[*].content` (no markdown ``` fences, no uninstalled packages, no `datetime.utcnow()`)."
        )

    task = Task(
        description=(
            f"Implement the application code for Epic: {state.epic_prompt}\n"
            f"Locked Constraints: Framework={state.lock.target_framework}, "
            f"Architecture={state.lock.architecture_pattern}, Language={state.lock.language}\n"
            f"WBS:\n{state.wbs_summary}\n"
            f"Architecture Spec:\n{state.architecture_spec}\n\n"
            f"Pre-loaded Starter Boilerplate:\n{format_boilerplate_context(boilerplate)}\n"
            f"{implementation_rules}"
            f"{retry_section}"
        ),
        expected_output="Valid JSON matching CodeSubmission with summary and files list.",
        output_pydantic=CodeSubmission,
        agent=coder,
    )
    crew = Crew(
        agents=[coder],
        tasks=[task],
        memory=False,
        tracing=False,
        verbose=False,
    )
    result = crew.kickoff()
    if result.pydantic is None:
        raise RuntimeError(
            "Coding Squad Agent failed to return structured CodeSubmission."
        )
    return result.pydantic


def run_qa_crew(
    state: AigentState,
    local_passed: bool,
    local_output: str,
    modified_files: list[str],
) -> QAReport:
    """Run QA & Review Agent (qwen2.5-coder:7b) to review local pytest & static checks."""
    if state.lock is None:
        raise ValueError("FrameworkLock must be set before running QA Agent.")

    qa_agent = create_qa_agent()
    task = Task(
        description=(
            f"Review the automated verification results for project '{state.project_id}'.\n"
            f"Locked Constraints: Framework={state.lock.target_framework}, "
            f"Architecture={state.lock.architecture_pattern}\n"
            f"Modified/Generated Files: {modified_files}\n"
            f"Deterministic Local Verification & Static Check Passed: {local_passed}\n"
            f"Execution Output:\n{local_output}\n\n"
            "RULES:\n"
            f"- If Deterministic Local Verification Passed is False, `passed` MUST be false "
            "and `error_trace` MUST summarize the exact failure cause and fix needed.\n"
            "- If Deterministic Local Verification Passed is True, set `passed` to true, "
            "summarize the passing verification in `test_summary`, and set `error_trace` to ''."
        ),
        expected_output="Valid JSON matching QAReport (passed, test_summary, error_trace).",
        output_pydantic=QAReport,
        agent=qa_agent,
    )
    crew = Crew(
        agents=[qa_agent],
        tasks=[task],
        memory=False,
        tracing=False,
        verbose=False,
    )
    result = crew.kickoff()
    if result.pydantic is None:
        raise RuntimeError("QA & Review Agent failed to return structured QAReport.")

    report: QAReport = result.pydantic
    # Deterministic hard gate: LLM can never mark a failing pytest suite as passed
    if not local_passed:
        combined_trace = (
            f"{report.error_trace}\n\n[Pytest/Static Output]\n{local_output}".strip()
            if report.error_trace
            else local_output
        )
        return QAReport(
            passed=False,
            test_summary=report.test_summary or "Local QA verification failed.",
            error_trace=combined_trace,
        )
    return report


def build_hitl_change_summary(
    state: AigentState, modified_files: list[str]
) -> str:
    """Prepare the Orchestrator's HITL Change Summary for AWAITING_APPROVAL."""
    files_bullets = "\n".join(f"  - {path}" for path in modified_files) or "  (none)"
    return (
        "=== AIGENT HITL APPROVAL GATE — CHANGE SUMMARY ===\n"
        f"Project ID: {state.project_id} | Run ID: {state.run_id}\n"
        f"Locked Stack: {state.lock.target_framework if state.lock else 'N/A'} "
        f"({state.lock.architecture_pattern if state.lock else 'N/A'})\n"
        f"Stage: {state.stage.value} | QA Passed: {state.qa_passed} | "
        f"Retries Used: {state.retry_count}\n"
        f"Modified/Created Files:\n{files_bullets}\n"
        f"QA Summary: {state.qa_report}\n"
        f"Pending Unified Diff:\n{state.pending_diff}\n"
        "Status: Paused at AWAITING_APPROVAL. Explicit human confirmation required to merge."
    )
