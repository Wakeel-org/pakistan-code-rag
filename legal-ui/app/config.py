from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    prototype_mode: bool = False  # PROTOTYPE_MODE=true — demo data on browse/graph/home
    live_queries: bool = True  # LIVE_QUERIES=true — POST /research/query hits RAG agent
    rag_agent_url: str = "http://localhost:8000"
    graph_rag_url: str = "http://localhost:8080"
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "pk_legal"
    qdrant_timeout_sec: float = 120.0
    corpus_dir: Path = Path("/corpus/PakLAW")
    workspace_dir: Path = Path("/workspace")
    mock_dir: Path = Path(__file__).resolve().parents[1] / "mock" / "fixtures"
    query_timeout_sec: float = 900.0

    def model_post_init(self, __context: object) -> None:
        root = Path(__file__).resolve().parents[1]
        law_root = Path(__file__).resolve().parents[2]
        if not Path("/corpus").exists():
            object.__setattr__(self, "corpus_dir", law_root / "PakLAW")
        if not Path("/workspace").exists():
            object.__setattr__(self, "workspace_dir", law_root / "workspace")
        object.__setattr__(self, "mock_dir", root / "mock" / "fixtures")


settings = Settings()
