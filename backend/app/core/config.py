from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "Agentic Calendar Backend"
    ENV: str = "development"
    DATABASE_URL: str
    FRONTEND_URL: str = "http://localhost:3000"

    GEMINI_API_KEY: str
    GEMINI_CHAT_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-001"
    
    MCP_API_KEY: str = ""
    MCP_DEFAULT_USER_EMAIL: Optional[str] = None

    
    GOOGLE_CLIENT_ID: str
    GOOGLE_CLIENT_SECRET: str
    GOOGLE_REDIRECT_URI: str = "http://localhost:8000/api/auth/google/callback"
    GOOGLE_SCOPES: list[str] = [
        "openid",
        "https://www.googleapis.com/auth/userinfo.email",
        "https://www.googleapis.com/auth/userinfo.profile",
        "https://www.googleapis.com/auth/calendar",
    ]

   
    SESSION_SECRET: str
    SESSION_COOKIE_NAME: str = "chela_session"
    SESSION_MAX_AGE_SECONDS: int = 60 * 60 * 24 * 7  
    TOKEN_ENCRYPTION_KEY: str  

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()