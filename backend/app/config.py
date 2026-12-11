from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # 100% Air-Gapped Local Ollama Endpoint
    ollama_base_url: str = "http://localhost:11434"

    # Two-tier 7B setup optimized for Apple M2 (16GB Unified Memory)
    reasoning_model: str = "ollama/qwen2.5:7b"       # Orchestrator & Architect
    coding_model: str = "ollama/qwen2.5-coder:7b"    # Coding Squad & QA

    # Governance & Circuit Breaker Constraints
    max_qa_retries: int = 3  # Enforces retry < 3 rule
    workspaces_root: str = "../workspaces"


settings = Settings()

