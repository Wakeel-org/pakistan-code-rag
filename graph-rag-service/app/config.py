from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    qdrant_url: str = "http://qdrant:6333"
    qdrant_collection: str = "pk_legal"
    qdrant_timeout_sec: float = 120.0

    class Config:
        env_prefix = ""
        case_sensitive = False


settings = Settings()
