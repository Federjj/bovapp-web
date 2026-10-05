"""Pruebas unitarias de `bovapp.config.Settings`.

Nunca se lee el `.env` real: cada `Settings` se crea con `_env_file=None`
(o con un `.env` temporal escrito por la prueba) y las variables de entorno
que fija `conftest.py` se borran con monkeypatch cuando la prueba necesita
ver los valores por defecto. Cubre:
- Valores por defecto importantes (auth, cookies, almacenamiento, facturas,
  claves de API vacías).
- Parseo desde variables de entorno: booleanos, enteros, lista de orígenes
  CORS separada por comas; errores de validación con valores inválidos.
- Propiedades derivadas: URLs de base de datos y endpoint de R2.
- Prioridad: argumentos > variables de entorno > archivo `.env`; claves
  desconocidas del `.env` se ignoran.
- `get_settings`: se lee una sola vez por proceso (caché). Estas pruebas
  vacían la caché y trabajan en una carpeta temporal para no leer el `.env` real.
"""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from bovapp.config import Settings, get_settings


@pytest.fixture
def entorno_limpio(monkeypatch):
    """Quita del entorno todas las variables que Settings podría leer."""
    for campo in Settings.model_fields:
        monkeypatch.delenv(campo.upper(), raising=False)
        monkeypatch.delenv(campo, raising=False)
    return monkeypatch


def _ajustes(**kwargs) -> Settings:
    return Settings(_env_file=None, **kwargs)


# ─────────────────────────── Valores por defecto ───────────────────────────


def test_valores_por_defecto_de_autenticacion(entorno_limpio):
    s = _ajustes()
    assert s.auth_jwt_algorithm == "HS256"
    assert s.auth_access_token_minutes == 480  # 8 horas
    assert s.auth_refresh_token_days_short == 7
    assert s.auth_refresh_token_days_long == 30
    assert s.auth_cookie_secure is False  # dev local por http://
    assert s.auth_cookie_samesite == "lax"
    assert s.auth_cookie_domain == ""


def test_valores_por_defecto_de_entorno_y_base_de_datos(entorno_limpio):
    s = _ajustes()
    assert s.app_env == "development"
    assert s.app_debug is True
    assert s.postgres_host == "localhost"
    assert s.postgres_port == 5432
    assert s.redis_port == 6379
    assert s.cors_origins_list == ["http://localhost:5173"]


def test_por_defecto_no_hay_claves_de_api_ni_admin_inicial(entorno_limpio):
    s = _ajustes()
    assert s.openai_api_key == ""
    assert s.deepseek_api_key == ""
    assert s.elevenlabs_api_key == ""
    assert s.bootstrap_admin_email == ""
    assert s.bootstrap_admin_password == ""
    assert s.bootstrap_admin_display_name == "Admin"


def test_por_defecto_el_almacenamiento_es_local_y_r2_esta_vacio(entorno_limpio):
    s = _ajustes()
    assert s.storage_backend == "local"
    assert s.storage_local_base == "/app/data"
    assert s.r2_bucket == ""
    assert s.r2_region == "auto"
    assert s.r2_endpoint == ""


def test_valores_por_defecto_de_limpieza_de_borradores_de_facturas(entorno_limpio):
    s = _ajustes()
    assert s.invoice_draft_ttl_hours == 6
    assert s.invoice_draft_cleanup_interval_minutes == 60


# ─────────────────────────── Parseo desde el entorno ───────────────────────────


@pytest.mark.parametrize("valor", ["false", "False", "FALSE", "0", "no", "off", "f", "n"])
def test_booleanos_falsos_desde_variables_de_entorno(entorno_limpio, valor):
    entorno_limpio.setenv("APP_DEBUG", valor)
    entorno_limpio.setenv("AUTH_COOKIE_SECURE", valor)
    s = _ajustes()
    assert s.app_debug is False
    assert s.auth_cookie_secure is False


@pytest.mark.parametrize("valor", ["true", "True", "TRUE", "1", "yes", "on", "t", "y"])
def test_booleanos_verdaderos_desde_variables_de_entorno(entorno_limpio, valor):
    entorno_limpio.setenv("APP_DEBUG", valor)
    entorno_limpio.setenv("AUTH_COOKIE_SECURE", valor)
    s = _ajustes()
    assert s.app_debug is True
    assert s.auth_cookie_secure is True


@pytest.mark.parametrize("valor", ["quizas", "2", "verdadero"])
def test_booleano_invalido_es_error_de_validacion(entorno_limpio, valor):
    entorno_limpio.setenv("AUTH_COOKIE_SECURE", valor)
    with pytest.raises(ValidationError):
        _ajustes()


def test_enteros_desde_variables_de_entorno(entorno_limpio):
    entorno_limpio.setenv("POSTGRES_PORT", "6543")
    entorno_limpio.setenv("AUTH_ACCESS_TOKEN_MINUTES", "15")
    entorno_limpio.setenv("INVOICE_DRAFT_CLEANUP_INTERVAL_MINUTES", "0")
    s = _ajustes()
    assert s.postgres_port == 6543
    assert s.auth_access_token_minutes == 15
    assert s.invoice_draft_cleanup_interval_minutes == 0


def test_entero_invalido_es_error_de_validacion(entorno_limpio):
    entorno_limpio.setenv("POSTGRES_PORT", "cinco-mil")
    with pytest.raises(ValidationError):
        _ajustes()


def test_los_nombres_de_variables_no_distinguen_mayusculas(entorno_limpio):
    entorno_limpio.setenv("Storage_Backend", "r2")
    assert _ajustes().storage_backend == "r2"


def test_variables_desconocidas_se_ignoran(entorno_limpio):
    entorno_limpio.setenv("VARIABLE_QUE_NO_EXISTE", "x")
    s = _ajustes(campo_que_no_existe="y")
    assert not hasattr(s, "campo_que_no_existe")


# ─────────────────────────── Lista de orígenes CORS ───────────────────────────


@pytest.mark.parametrize(
    "crudo, lista",
    [
        ("http://localhost:5173", ["http://localhost:5173"]),
        (
            "https://bovapp.pe, https://www.bovapp.pe",
            ["https://bovapp.pe", "https://www.bovapp.pe"],
        ),
        (" https://a.pe ,,https://b.pe , ", ["https://a.pe", "https://b.pe"]),
        ("", []),
        (" , ,", []),
    ],
)
def test_cors_origins_list_separa_por_comas_y_descarta_vacios(entorno_limpio, crudo, lista):
    assert _ajustes(app_cors_origins=crudo).cors_origins_list == lista


def test_cors_desde_variable_de_entorno(entorno_limpio):
    entorno_limpio.setenv("APP_CORS_ORIGINS", "https://a.pe,https://b.pe")
    assert _ajustes().cors_origins_list == ["https://a.pe", "https://b.pe"]


# ─────────────────────────── Propiedades derivadas ───────────────────────────


def test_urls_de_base_de_datos_async_y_sync(entorno_limpio):
    s = _ajustes(
        postgres_user="usuario",
        postgres_password="clave",
        postgres_host="db.interna",
        postgres_port=6000,
        postgres_db="bov",
    )
    assert s.database_url == "postgresql+asyncpg://usuario:clave@db.interna:6000/bov"
    assert s.database_url_sync == "postgresql+psycopg2://usuario:clave@db.interna:6000/bov"


def test_endpoint_r2_explicito_tiene_prioridad(entorno_limpio):
    s = _ajustes(r2_account_id="cuenta123", r2_endpoint_url="https://s3.ejemplo.test")
    assert s.r2_endpoint == "https://s3.ejemplo.test"


def test_endpoint_r2_se_deriva_del_account_id(entorno_limpio):
    s = _ajustes(r2_account_id="cuenta123")
    assert s.r2_endpoint == "https://cuenta123.r2.cloudflarestorage.com"


def test_sin_account_id_ni_endpoint_no_hay_endpoint_r2(entorno_limpio):
    assert _ajustes().r2_endpoint == ""


# ─────────────────────────── Prioridad de fuentes ───────────────────────────


def test_lee_un_archivo_env_explicito(entorno_limpio, tmp_path):
    archivo = tmp_path / "prueba.env"
    archivo.write_text(
        "APP_ENV=produccion\nAPP_DEBUG=false\nPOSTGRES_PORT=7000\n"
        "APP_CORS_ORIGINS=https://a.pe, https://b.pe\n",
        encoding="utf-8",
    )
    s = Settings(_env_file=archivo)
    assert s.app_env == "produccion"
    assert s.app_debug is False
    assert s.postgres_port == 7000
    assert s.cors_origins_list == ["https://a.pe", "https://b.pe"]


def test_variable_de_entorno_gana_al_archivo_env(entorno_limpio, tmp_path):
    archivo = tmp_path / "prueba.env"
    archivo.write_text("APP_ENV=desde-archivo\n", encoding="utf-8")
    entorno_limpio.setenv("APP_ENV", "desde-entorno")
    assert Settings(_env_file=archivo).app_env == "desde-entorno"


def test_argumento_explicito_gana_a_la_variable_de_entorno(entorno_limpio):
    entorno_limpio.setenv("APP_ENV", "desde-entorno")
    assert _ajustes(app_env="desde-argumento").app_env == "desde-argumento"


def test_claves_desconocidas_del_archivo_env_se_ignoran(entorno_limpio, tmp_path):
    """El `.env` real mezcla variables de Docker/Vite que Settings no declara."""
    archivo = tmp_path / "prueba.env"
    archivo.write_text(
        "VITE_API_URL=http://localhost:8000\nCOMPOSE_PROJECT_NAME=bovapp\n"
        "POSTGRES_DB=bov_pruebas\n",
        encoding="utf-8",
    )
    s = Settings(_env_file=archivo)
    assert s.postgres_db == "bov_pruebas"
    assert not hasattr(s, "vite_api_url")


def test_archivo_env_con_utf8(entorno_limpio, tmp_path):
    archivo = tmp_path / "prueba.env"
    archivo.write_text("BOOTSTRAP_ADMIN_DISPLAY_NAME=Señor Muñoz\n", encoding="utf-8")
    assert Settings(_env_file=archivo).bootstrap_admin_display_name == "Señor Muñoz"


# ─────────────────────────── get_settings ───────────────────────────


@pytest.fixture
def cache_de_get_settings_aislada(monkeypatch, tmp_path):
    """Vacía la caché de `get_settings` antes y después de la prueba.

    Se cambia el directorio de trabajo a una carpeta temporal para que el
    `.env` relativo de `Settings` no encuentre el `.env` real del desarrollador.
    Al terminar, la caché queda vacía y el siguiente consumidor la reconstruye
    igual que antes (con el directorio y el entorno originales).
    """
    monkeypatch.chdir(tmp_path)
    get_settings.cache_clear()
    yield monkeypatch
    get_settings.cache_clear()


def test_get_settings_se_lee_una_sola_vez_por_proceso(cache_de_get_settings_aislada):
    """Los servicios comparten una sola configuración: un cambio posterior en el
    entorno no se ve hasta reiniciar el proceso."""
    entorno = cache_de_get_settings_aislada
    entorno.setenv("APP_ENV", "primera-lectura")
    primera = get_settings()

    entorno.setenv("APP_ENV", "cambio-en-caliente")
    segunda = get_settings()

    assert segunda is primera
    assert segunda.app_env == "primera-lectura"
    assert get_settings.cache_info().hits >= 1


def test_get_settings_toma_las_variables_de_entorno(cache_de_get_settings_aislada):
    entorno = cache_de_get_settings_aislada
    entorno.setenv("AUTH_ACCESS_TOKEN_MINUTES", "90")
    entorno.setenv("STORAGE_BACKEND", "r2")
    s = get_settings()
    assert s.auth_access_token_minutes == 90
    assert s.storage_backend == "r2"
