import pytest
from pydantic import BaseModel, ValidationError
from crewai import Agent, Task, Crew, LLM
from app.config import settings
from app.schemas.state import FrameworkLock, AigentState


class SmokeCheckOutput(BaseModel):
    status: str
    enforced_framework: str
    enforced_architecture: str


def test_framework_lock_immutability():
    lock = FrameworkLock(
        target_framework="FastAPI",
        architecture_pattern="Clean Architecture",
        language="Python",
    )
    with pytest.raises(ValidationError):
        lock.target_framework = "Next.js"


def test_local_ollama_structured_output():
    lock = FrameworkLock(
        target_framework="FastAPI",
        architecture_pattern="Clean Architecture",
        language="Python",
    )
    state = AigentState(
        run_id="run-001",
        project_id="proj-alpha",
        user_id="berke",
        epic_prompt="Build a user authentication service",
        lock=lock,
    )

    local_llm = LLM(
        model=settings.reasoning_model,
        base_url=settings.ollama_base_url,
        temperature=0.0,
    )

    orchestrator = Agent(
        role="AIGENT Orchestrator",
        goal="Confirm locked project constraints in strict JSON.",
        backstory="Air-gapped software house PM controller.",
        llm=local_llm,
        verbose=False,
    )

    task = Task(
        description=(
            f"Acknowledge the locked constraints: Framework={state.lock.target_framework}, "
            f"Architecture={state.lock.architecture_pattern}. Set status to 'READY'."
        ),
        expected_output="JSON with status, enforced_framework, and enforced_architecture.",
        output_pydantic=SmokeCheckOutput,
        agent=orchestrator,
    )

    crew = Crew(agents=[orchestrator], tasks=[task], verbose=False)
    result = crew.kickoff()

    assert result.pydantic is not None
    assert result.pydantic.enforced_framework == "FastAPI"
    assert result.pydantic.enforced_architecture == "Clean Architecture"

