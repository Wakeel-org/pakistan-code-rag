from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    llm_backend: str = "ollama"  # ollama | openai (LM Studio, vLLM, etc.)
    ollama_host: str = "http://host.docker.internal:11434"
    openai_base_url: str = "http://host.docker.internal:1234/v1"
    openai_api_key: str = "lm-studio"
    ollama_model: str = "qwen3:latest"
    qdrant_url: str = "http://qdrant:6333"
    qdrant_collection: str = "pk_legal"
    graph_rag_url: str = "http://graph-rag-service:8080"
    max_iterations: int = 2
    retrieve_limit: int = 12
    embed_model: str = "nomic-embed-text:v1.5"
    qdrant_timeout_sec: float = 120.0

    class Config:
        env_prefix = ""
        case_sensitive = False


settings = Settings()
