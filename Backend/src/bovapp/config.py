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
    openai_model: str = "gpt-5.4-mini"
    # Para modelos con reasoning (GPT-5 series, o-series, etc.). Si está vacío
    # NO se manda el parámetro `reasoning_effort` — útil para modelos que no lo
    # soportan (gpt-4o, gpt-4o-mini, etc.). Para activar reasoning poné uno de:
    # "minimal" | "low" | "medium" | "high" | "xhigh".
    openai_reasoning_effort: str = "high"
    deepseek_api_key: str = ""
    deepseek_model: str = "deepseek-reasoner"
    elevenlabs_api_key: str = ""
    # Voz por defecto: "Bella" (femenina, multilingüe). Cambialo por cualquier voice_id
    # de tu cuenta ElevenLabs (https://elevenlabs.io/app/voice-library).
    elevenlabs_voice_id: str = "AwmgI32PB22lsT7wnBFH"
    # Modelo: turbo_v2_5 (latencia ~150ms, buena calidad, multilingüe).
    # Alternativas: eleven_flash_v2_5 (más rápido), eleven_multilingual_v2 (más calidad).
    elevenlabs_model: str = "eleven_turbo_v2_5"

    # === Fase 7: Auth (JWT + CSRF + cookies httpOnly) ===
    # Secret para firmar JWTs. En producción generá uno random largo y guardalo
    # en el .env (NO commitearlo). En dev local podemos dejarlo así.
    auth_jwt_secret: str = "cambia-este-secreto"
    auth_jwt_algorithm: str = "HS256"
    # Access token: 8 horas (decisión del usuario). Refresh: 7 días normal,
    # 30 días si marca "mantener sesión iniciada" en login.
    auth_access_token_minutes: int = 8 * 60  # 480
    auth_refresh_token_days_short: int = 7
    auth_refresh_token_days_long: int = 30
    # Cookies. `secure=True` solo si servís por HTTPS (en dev local con http://
    # tiene que ser False, sino el browser no las guarda).
    auth_cookie_secure: bool = False
    # `samesite=Lax` permite POST cross-origin desde top-level navigations
    # (es lo que necesitamos para el frontend Vite en otro puerto).
    auth_cookie_samesite: str = "lax"
    auth_cookie_domain: str = ""  # vacío = host actual
    # Bootstrap del primer admin (decidido: env var + autocreación en startup).
    # Si están definidas y NO hay ningún superadmin en BD al arrancar, se crea uno.
    bootstrap_admin_email: str = ""
    bootstrap_admin_password: str = ""
    bootstrap_admin_display_name: str = "Admin"

    # === Fase 6: Facturas (OCR) ===
    # Modelo de Vision para el OCR de facturas (imagen/PDF escaneado).
    openai_vision_model: str = "gpt-4o"
    # Limpieza de borradores huérfanos: facturas subidas que quedaron como
    # borrador (guardada=False) y nunca se guardaron ni registraron (ej. el user
    # cerró el navegador de golpe). Se borran las más viejas que este TTL.
    invoice_draft_ttl_hours: int = 6
    # Cada cuánto corre la limpieza (en minutos). 0 o menos la desactiva.
    invoice_draft_cleanup_interval_minutes: int = 60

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
