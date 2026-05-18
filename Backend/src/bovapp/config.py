from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = "bovapp"
    postgres_password: str = "changeme"
    postgres_db: str = "bovapp"

    redis_host: str = "localhost"
    redis_port: int = 6379

    app_env: str = "development"
    app_debug: bool = True
    app_cors_origins: str = "http://localhost:5173"

    # === Fase 4: IA ===
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    deepseek_api_key: str = ""
    deepseek_model: str = "deepseek-chat"
    elevenlabs_api_key: str = ""
    # Voz por defecto: "Bella" (femenina, multilingüe). Cambialo por cualquier voice_id
    # de tu cuenta ElevenLabs (https://elevenlabs.io/app/voice-library).
    elevenlabs_voice_id: str = "EXAVITQu4vr4xnSDxMaL"
    # Modelo: turbo_v2_5 (latencia ~150ms, buena calidad, multilingüe).
    # Alternativas: eleven_flash_v2_5 (más rápido), eleven_multilingual_v2 (más calidad).
    elevenlabs_model: str = "eleven_turbo_v2_5"

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def database_url_sync(self) -> str:
        return (
            f"postgresql+psycopg2://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.app_cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
