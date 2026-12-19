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
    # soportan (gpt-4o, gpt-4o-mini, etc.). Para activar reasoning pon uno de:
    # "minimal" | "low" | "medium" | "high" | "xhigh".
    openai_reasoning_effort: str = "high"
    # Asistente rápido por voz (quick_mode). OpenAI retira modelos cada cierto
    # tiempo: el 11/12/2026 dejó de existir `gpt-5-mini` (estaba fijo en el
    # código) y la voz quedó respondiendo "Tuve un problema técnico". Por eso
    # el modelo se configura aquí (OPENAI_VOICE_MODEL) y hay un respaldo en
    # otro proveedor. gpt-5.4-mini con tools en /v1/chat/completions solo
    # admite reasoning_effort "none" ("minimal" ya no existe en la serie 5.4).
    openai_voice_model: str = "gpt-5.4-mini"
    openai_voice_reasoning_effort: str = "none"
    # Respaldo de la voz en DeepSeek si el modelo de OpenAI falla (retirado,
    # parámetro no admitido, sin saldo, caída). Vacío = sin respaldo.
    voice_fallback_model: str = "deepseek-flash"
    deepseek_api_key: str = ""
    deepseek_model: str = "deepseek-v4-pro"
    elevenlabs_api_key: str = ""
    # Voz por defecto: "Bella" (femenina, multilingüe). Cámbialo por cualquier voice_id
    # de tu cuenta ElevenLabs (https://elevenlabs.io/app/voice-library).
    elevenlabs_voice_id: str = "AwmgI32PB22lsT7wnBFH"
    # Modelo: turbo_v2_5 (latencia ~150ms, buena calidad, multilingüe).
    # Alternativas: eleven_flash_v2_5 (más rápido), eleven_multilingual_v2 (más calidad).
    elevenlabs_model: str = "eleven_turbo_v2_5"

    # === Fase 7: Auth (JWT + CSRF + cookies httpOnly) ===
    # Secret para firmar JWTs. En producción genera uno random largo y guárdalo
    # en el .env (NO commitearlo). En dev local podemos dejarlo así.
    auth_jwt_secret: str = "cambia-este-secreto"
    auth_jwt_algorithm: str = "HS256"
    # Access token: 8 horas (decisión del usuario). Refresh: 7 días normal,
    # 30 días si marca "mantener sesión iniciada" en login.
    auth_access_token_minutes: int = 8 * 60  # 480
    auth_refresh_token_days_short: int = 7
    auth_refresh_token_days_long: int = 30
    # Cookies. `secure=True` solo si sirves por HTTPS (en dev local con http://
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

    # === Fase 16: Object Storage (R2 en prod, disco local en dev) ===
    # "local" → disco en /app/data (default, ideal para dev local)
    # "r2"    → Cloudflare R2 (o cualquier S3-compatible) — para prod
    storage_backend: str = "local"
    # Base local cuando storage_backend="local". Sin trailing slash.
    storage_local_base: str = "/app/data"
    # Credenciales R2 (solo necesarias cuando storage_backend="r2"):
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket: str = ""
    # Endpoint S3 API de R2. Cloudflare lo da en el dashboard del API token.
    # Formato típico: https://<account_id>.r2.cloudflarestorage.com
    # Si está vacío y r2_account_id está seteado, lo derivamos solos.
    r2_endpoint_url: str = ""
    # Región S3. R2 es agnóstico; usar "auto".
    r2_region: str = "auto"

    @property
    def r2_endpoint(self) -> str:
        """Endpoint efectivo: el explícito si existe, sino derivado del account_id."""
        if self.r2_endpoint_url:
            return self.r2_endpoint_url
        if self.r2_account_id:
            return f"https://{self.r2_account_id}.r2.cloudflarestorage.com"
        return ""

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
