from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path
from pydantic import Field

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).parent.parent / ".env", extra="ignore")
    db_user: str
    db_password: str
    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str
    workos_api_key: str
    workos_client_id: str
    session_secret: str = Field(min_length=32)
    app_url: str = "http://localhost:8000"
    authkit_domain: str
    mcp_url: str = "http://127.0.0.1:8001"

settings = Settings()   