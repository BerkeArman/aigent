import shutil

from app.boilerplates import get_boilerplate
from app.config import settings
from app.flow import AigentFlow, get_project_workspace
from app.flow.aigent_flow import run_local_workspace_checks
from app.schemas.artifacts import ArchitectureSpec, WBSOutput
from app.schemas.state import FrameworkLock, RunStage


def test_nextjs_boilerplate_and_static_validator(tmp_path):
    """Verify Next.js App Router boilerplate completeness and air-gapped TSX static checks."""
    lock = FrameworkLock(
        target_framework="Next.js",
        architecture_pattern="Modular Monolith",
        language="TypeScript",
    )
    bp = get_boilerplate(lock)
    for expected in (
        "package.json",
        "tsconfig.json",
        "next.config.mjs",
        "postcss.config.mjs",
        "tailwind.config.ts",
        "src/app/globals.css",
        "src/app/layout.tsx",
        "src/app/page.tsx",
        "src/components/.gitkeep",
    ):
        assert expected in bp

    # Materialize boilerplate + a broken interactive component missing "use client"
    ws = tmp_path / "nextjs-check"
    ws.mkdir()
    for rel, content in bp.items():
        target = ws / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    (ws / "src/components/BadForm.tsx").write_text(
        'import { useState } from "react";\n'
        "export default function BadForm() {\n"
        '  const [v, setV] = useState("");\n'
        "  return <form onSubmit={() => {}}><input value={v} /></form>;\n"
        "}\n",
        encoding="utf-8",
    )
    passed, output = run_local_workspace_checks(ws, lock, ["src/components/BadForm.tsx"])
    assert passed is False
    assert "use client" in output

    # Fix with "use client" directive and valid wiring in page.tsx
    (ws / "src/components/BadForm.tsx").write_text(
        '"use client";\n'
        'import { useState } from "react";\n'
        "export default function BadForm() {\n"
        '  const [v, setV] = useState("");\n'
        "  return <form onSubmit={() => {}}><input value={v} onChange={(e) => setV(e.target.value)} /></form>;\n"
        "}\n",
        encoding="utf-8",
    )
    (ws / "src/app/page.tsx").write_text(
        'import BadForm from "@/components/BadForm";\n'
        "export default function HomePage() {\n"
        "  return <main><BadForm /></main>;\n"
        "}\n",
        encoding="utf-8",
    )
    passed, output = run_local_workspace_checks(
        ws, lock, ["src/components/BadForm.tsx", "src/app/page.tsx"]
    )
    assert passed is True, output


def test_nextjs_portfolio_website_local_ollama():
    """Live end-to-end Next.js website generation & verification using 100% local Ollama."""
    project_id = "proj-website-demo"
    workspace = get_project_workspace(project_id)
    src_dir = workspace / "src"
    if src_dir.exists():
        shutil.rmtree(src_dir)

    lock = FrameworkLock(
        target_framework="Next.js",
        architecture_pattern="Modular Monolith",
        language="TypeScript",
    )

    flow = AigentFlow()
    summary = flow.kickoff(
        inputs={
            "run_id": "run-nextjs-001",
            "project_id": project_id,
            "user_id": "berke",
            "epic_prompt": (
                "Build a modern personal portfolio website with a hero section, "
                "project showcase cards, and a contact form."
            ),
            "lock": lock,
        }
    )

    usage = flow.usage_metrics
    tsx_files = sorted(
        str(p.relative_to(workspace)).replace("\\", "/")
        for p in workspace.rglob("*.tsx")
        if "node_modules" not in p.parts
    )

    print(f"\nFINAL STAGE: {flow.state.stage.value}")
    print(f"RETRIES USED: {flow.state.retry_count}")
    print(
        "TOKEN USAGE (CrewAI Flow): "
        f"total={usage.total_tokens}, "
        f"prompt={usage.prompt_tokens}, "
        f"completion={usage.completion_tokens}, "
        f"requests={usage.successful_requests}"
    )
    if usage.total_tokens == 0:
        est_output_tokens = (
            len(flow.state.wbs_summary)
            + len(flow.state.architecture_spec)
            + len(flow.state.pending_diff)
            + len(flow.state.qa_report)
        ) // 4
        print(
            f"TOKEN USAGE (approx output estimate when Ollama omits structured-output counts): "
            f"~{est_output_tokens} tokens"
        )
    print(f"GENERATED TSX FILES: {tsx_files}")

    assert flow.state.lock == lock
    wbs = WBSOutput.model_validate_json(flow.state.wbs_summary)
    assert len(wbs.work_orders) >= 1

    arch = ArchitectureSpec.model_validate_json(flow.state.architecture_spec)
    assert arch.enforced_framework == "Next.js"
    assert arch.enforced_architecture == "Modular Monolith"

    assert workspace.exists()
    assert "src/app/page.tsx" in tsx_files
    assert any(path.startswith("src/components/") for path in tsx_files)
    assert flow.state.pending_diff != ""
    assert flow.state.retry_count < settings.max_qa_retries
    assert flow.state.qa_passed is True
    assert flow.state.stage == RunStage.AWAITING_APPROVAL
    assert "AWAITING_APPROVAL" in str(summary)
