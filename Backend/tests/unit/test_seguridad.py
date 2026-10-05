"""Pruebas unitarias de `bovapp.services.security`.

Cubre:
- Hash y verificación de contraseñas con bcrypt (sal distinta por hash,
  contraseñas con tildes, límite de 72 bytes, hashes vacíos o corruptos).
- Creación y lectura de JWT de acceso y de refresh: duración (8 horas el de
  acceso; 7 o 30 días el de refresh según "mantener sesión iniciada"),
  contenido del payload, expiración, firma alterada, otro secreto, otro
  algoritmo, `alg: none`, tipo de token equivocado y `sub` inválido.
- CSRF de doble envío (cookie + header) y los parámetros de las cookies
  httpOnly que arman los endpoints de login, incluido el header Set-Cookie
  real que produce Starlette con esos parámetros (Max-Age y Expires).
- Los rechazos por firma, algoritmo o formato se verifican por su mensaje
  ("Token inválido: ..."), para que una prueba no pase por otro motivo
  (tipo de token equivocado o expiración).

La configuración se fija con un `Settings(_env_file=None, ...)` propio y el
reloj de creación de tokens se congela con monkeypatch, así las pruebas no
dependen del `.env` del desarrollador ni de la hora real (salvo al validar
un token recién creado, que PyJWT compara contra su propio reloj).
"""
from __future__ import annotations

import base64
import json
import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from uuid import UUID

import jwt
import pytest
from starlette.responses import Response

from bovapp.config import Settings
from bovapp.services import security
from bovapp.services.security import (
    COOKIE_ACCESS,
    COOKIE_CSRF,
    COOKIE_REFRESH,
    HEADER_CSRF,
    TokenError,
    cookie_kwargs_access,
    cookie_kwargs_csrf,
    cookie_kwargs_refresh,
    create_access_token,
    create_refresh_token,
    decode_token,
    get_user_id_from_token,
    hash_password,
    new_csrf_token,
    verify_csrf,
    verify_password,
)

# 64+ bytes: suficiente incluso para HS512 (evita InsecureKeyLengthWarning).
SECRETO = "secreto-de-prueba-seguridad-0123456789abcdef-0123456789abcdef-xyz"
OTRO_SECRETO = "otro-secreto-totalmente-distinto-9876543210"
USUARIO = UUID("7f1c2d3e-4b5a-4c6d-8e9f-0a1b2c3d4e5f")
INSTANTE = datetime(2026, 9, 28, 15, 30, tzinfo=timezone.utc)
INSTANTE_PASADO = datetime(2020, 1, 1, 12, 0, tzinfo=timezone.utc)
# Mensaje de rechazo de la capa JWT (firma, algoritmo o formato). Es distinto de
# "Token tipo inválido" y de "Token expirado", así una prueba de firma no pasa
# por un motivo equivocado.
RECHAZO_DE_FIRMA = r"^Token inválido: "


# ─────────────────────────── Fixtures y helpers ───────────────────────────


def _ajustes(**cambios) -> Settings:
    base = dict(
        auth_jwt_secret=SECRETO,
        auth_jwt_algorithm="HS256",
        auth_access_token_minutes=480,
        auth_refresh_token_days_short=7,
        auth_refresh_token_days_long=30,
        auth_cookie_secure=False,
        auth_cookie_samesite="lax",
        auth_cookie_domain="",
    )
    base.update(cambios)
    return Settings(_env_file=None, **base)


@pytest.fixture
def ajustes(monkeypatch) -> Settings:
    """Configuración de autenticación conocida, sin leer el `.env` real."""
    s = _ajustes()
    monkeypatch.setattr(security, "get_settings", lambda: s)
    return s


@pytest.fixture
def usar_ajustes(monkeypatch):
    """Permite cambiar la configuración dentro de una prueba."""

    def _usar(**cambios) -> Settings:
        s = _ajustes(**cambios)
        monkeypatch.setattr(security, "get_settings", lambda: s)
        return s

    return _usar


@pytest.fixture
def reloj_congelado(monkeypatch):
    """Congela el reloj con el que se crean los tokens y las cookies."""
    monkeypatch.setattr(security, "_now_utc", lambda: INSTANTE)
    return INSTANTE


def _payload_sin_verificar(token: str) -> dict:
    return jwt.decode(token, options={"verify_signature": False})


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _payload_valido(kind: str = "access") -> dict:
    ahora = datetime.now(timezone.utc)
    return {
        "sub": str(USUARIO),
        "kind": kind,
        "iat": ahora,
        "exp": ahora + timedelta(hours=1),
    }


# ─────────────────────────── Contraseñas ───────────────────────────


@pytest.fixture(scope="module")
def hash_base() -> str:
    """Un solo hash bcrypt reutilizado (cada hash cuesta ~0.25 s)."""
    return hash_password("Bus-K1R-ñandú-2026")


def test_hash_no_contiene_la_contrasena_y_es_bcrypt_de_12_rondas(hash_base):
    assert "Bus-K1R" not in hash_base
    assert hash_base.startswith("$2b$12$")


def test_verifica_la_contrasena_correcta_con_tildes_y_enie(hash_base):
    assert verify_password("Bus-K1R-ñandú-2026", hash_base) is True


def test_rechaza_contrasena_incorrecta(hash_base):
    assert verify_password("Bus-K1R-nandu-2026", hash_base) is False
    assert verify_password("", hash_base) is False


def test_la_verificacion_distingue_mayusculas(hash_base):
    assert verify_password("bus-k1r-ñandú-2026", hash_base) is False


def test_misma_contrasena_produce_hashes_distintos_por_la_sal(hash_base):
    otro = hash_password("Bus-K1R-ñandú-2026")
    assert otro != hash_base
    assert verify_password("Bus-K1R-ñandú-2026", otro) is True


@pytest.mark.parametrize("hash_invalido", ["", None])
def test_hash_vacio_devuelve_false(hash_invalido):
    assert verify_password("cualquier-cosa", hash_invalido) is False


@pytest.mark.parametrize(
    "hash_invalido",
    ["no-es-un-hash", "$2b$12$corto", "$argon2id$v=19$m=65536,t=3,p=4$xxxx$yyyy"],
)
def test_hash_corrupto_devuelve_false_sin_lanzar_excepcion(hash_invalido):
    assert verify_password("cualquier-cosa", hash_invalido) is False


def test_contrasena_de_mas_de_72_bytes_se_puede_guardar_y_verificar():
    larga = "clave-muy-larga-" + "x" * 100
    h = hash_password(larga)
    assert verify_password(larga, h) is True
    assert verify_password("clave-muy-larga-", h) is False


def test_solo_cuentan_los_primeros_72_bytes_de_la_contrasena():
    """Límite documentado de bcrypt: lo que va después del byte 72 se ignora.

    Se mide en BYTES UTF-8: 36 eñes ya son 72 bytes.
    """
    h = hash_password("ñ" * 36 + "sufijo-A")
    assert verify_password("ñ" * 36 + "sufijo-B-distinto", h) is True
    assert verify_password("ñ" * 35 + "n", h) is False


# ─────────────────────────── Creación de JWT ───────────────────────────


def test_token_de_acceso_dura_8_horas_y_lleva_el_usuario(ajustes, reloj_congelado):
    token, expira = create_access_token(USUARIO)

    assert expira == INSTANTE + timedelta(hours=8)
    payload = _payload_sin_verificar(token)
    assert payload["sub"] == str(USUARIO)
    assert payload["kind"] == "access"
    assert payload["is_superadmin"] is False
    assert payload["iat"] == int(INSTANTE.timestamp())
    assert payload["exp"] == int(expira.timestamp())


def test_token_de_acceso_marca_superadmin(ajustes, reloj_congelado):
    token, _ = create_access_token(USUARIO, is_superadmin=True)
    assert _payload_sin_verificar(token)["is_superadmin"] is True


def test_duracion_del_token_de_acceso_sale_de_la_configuracion(usar_ajustes, reloj_congelado):
    usar_ajustes(auth_access_token_minutes=15)
    _, expira = create_access_token(USUARIO)
    assert expira == INSTANTE + timedelta(minutes=15)


def test_refresh_sin_recordarme_dura_7_dias(ajustes, reloj_congelado):
    token, expira = create_refresh_token(USUARIO)

    assert expira == INSTANTE + timedelta(days=7)
    payload = _payload_sin_verificar(token)
    assert payload["kind"] == "refresh"
    assert payload["remember_me"] is False
    assert payload["sub"] == str(USUARIO)


def test_refresh_con_recordarme_dura_30_dias(ajustes, reloj_congelado):
    token, expira = create_refresh_token(USUARIO, remember_me=True)

    assert expira == INSTANTE + timedelta(days=30)
    assert _payload_sin_verificar(token)["remember_me"] is True


def test_el_token_se_firma_con_el_secreto_configurado(ajustes):
    token, _ = create_access_token(USUARIO)
    # Con el secreto correcto PyJWT lo acepta; con otro, no.
    assert jwt.decode(token, SECRETO, algorithms=["HS256"])["sub"] == str(USUARIO)
    with pytest.raises(jwt.InvalidSignatureError):
        jwt.decode(token, OTRO_SECRETO, algorithms=["HS256"])


# ─────────────────────────── Lectura de JWT ───────────────────────────


def test_lee_un_token_de_acceso_recien_creado(ajustes):
    token, _ = create_access_token(USUARIO, is_superadmin=True)

    payload = decode_token(token, "access")
    assert payload["sub"] == str(USUARIO)
    assert payload["is_superadmin"] is True
    assert get_user_id_from_token(token) == USUARIO


def test_lee_un_refresh_recien_creado_pidiendo_tipo_refresh(ajustes):
    token, _ = create_refresh_token(USUARIO, remember_me=True)

    assert decode_token(token, "refresh")["remember_me"] is True
    assert get_user_id_from_token(token, expected_kind="refresh") == USUARIO


def test_token_de_acceso_expirado_se_rechaza(ajustes, monkeypatch):
    monkeypatch.setattr(security, "_now_utc", lambda: INSTANTE_PASADO)
    token, _ = create_access_token(USUARIO)

    with pytest.raises(TokenError, match="expirado"):
        decode_token(token, "access")


def test_refresh_expirado_se_rechaza_aunque_tenga_recordarme(ajustes, monkeypatch):
    monkeypatch.setattr(security, "_now_utc", lambda: INSTANTE_PASADO)
    token, _ = create_refresh_token(USUARIO, remember_me=True)

    with pytest.raises(TokenError, match="expirado"):
        get_user_id_from_token(token, expected_kind="refresh")


def test_access_no_sirve_como_refresh(ajustes):
    token, _ = create_access_token(USUARIO)
    with pytest.raises(TokenError, match="esperaba 'refresh'"):
        decode_token(token, "refresh")


def test_refresh_no_sirve_como_access(ajustes):
    token, _ = create_refresh_token(USUARIO)
    with pytest.raises(TokenError, match="esperaba 'access'"):
        decode_token(token, "access")
    # get_user_id_from_token espera "access" por defecto.
    with pytest.raises(TokenError, match="esperaba 'access'"):
        get_user_id_from_token(token)


def test_payload_alterado_para_ser_superadmin_se_rechaza(ajustes):
    token, _ = create_access_token(USUARIO, is_superadmin=False)
    cabecera, cuerpo, firma = token.split(".")
    payload = _payload_sin_verificar(token)
    payload["is_superadmin"] = True
    cuerpo_falso = _b64url(json.dumps(payload).encode())

    with pytest.raises(TokenError, match=RECHAZO_DE_FIRMA):
        decode_token(f"{cabecera}.{cuerpo_falso}.{firma}", "access")


def test_firma_alterada_se_rechaza(ajustes):
    token, _ = create_access_token(USUARIO)
    cabecera, cuerpo, firma = token.split(".")
    # Se cambia un carácter del medio (los del final pueden ser bits de relleno).
    medio = len(firma) // 2
    nuevo = "A" if firma[medio] != "A" else "B"
    firma_mala = firma[:medio] + nuevo + firma[medio + 1:]

    with pytest.raises(TokenError, match=RECHAZO_DE_FIRMA):
        decode_token(f"{cabecera}.{cuerpo}.{firma_mala}", "access")


def test_token_firmado_con_otro_secreto_se_rechaza(ajustes):
    token = jwt.encode(_payload_valido(), OTRO_SECRETO, algorithm="HS256")
    with pytest.raises(TokenError, match=RECHAZO_DE_FIRMA):
        decode_token(token, "access")


def test_token_firmado_con_otro_algoritmo_se_rechaza(ajustes):
    """Aunque use el secreto correcto, solo se acepta el algoritmo configurado."""
    token = jwt.encode(_payload_valido(), SECRETO, algorithm="HS512")
    with pytest.raises(TokenError, match=RECHAZO_DE_FIRMA):
        decode_token(token, "access")


def test_token_sin_firma_alg_none_se_rechaza(ajustes):
    cabecera = _b64url(json.dumps({"alg": "none", "typ": "JWT"}).encode())
    payload = _payload_valido()
    payload["iat"] = int(payload["iat"].timestamp())
    payload["exp"] = int(payload["exp"].timestamp())
    cuerpo = _b64url(json.dumps(payload).encode())

    with pytest.raises(TokenError, match=RECHAZO_DE_FIRMA):
        decode_token(f"{cabecera}.{cuerpo}.", "access")


def test_token_sin_tipo_se_rechaza(ajustes):
    payload = _payload_valido()
    del payload["kind"]
    token = jwt.encode(payload, SECRETO, algorithm="HS256")
    with pytest.raises(TokenError, match="tipo inválido"):
        decode_token(token, "access")


def test_token_sin_sub_se_rechaza(ajustes):
    payload = _payload_valido()
    del payload["sub"]
    token = jwt.encode(payload, SECRETO, algorithm="HS256")
    with pytest.raises(TokenError, match="sin 'sub' válido"):
        decode_token(token, "access")


def test_sub_que_no_es_uuid_se_rechaza_al_extraer_el_usuario(ajustes):
    payload = _payload_valido()
    payload["sub"] = "admin"
    token = jwt.encode(payload, SECRETO, algorithm="HS256")

    # El payload es válido como JWT, pero el sub no identifica a un usuario.
    assert decode_token(token, "access")["sub"] == "admin"
    with pytest.raises(TokenError, match="UUID"):
        get_user_id_from_token(token)


@pytest.mark.parametrize("basura", ["", "esto-no-es-un-jwt", "a.b.c", "Bearer abc.def.ghi"])
def test_texto_que_no_es_jwt_se_rechaza(ajustes, basura):
    with pytest.raises(TokenError, match=RECHAZO_DE_FIRMA):
        decode_token(basura, "access")


# ─────────────────────────── CSRF ───────────────────────────


def test_tokens_csrf_son_aleatorios_y_seguros_para_cookie():
    tokens = {new_csrf_token() for _ in range(20)}
    assert len(tokens) == 20
    for t in tokens:
        # 32 bytes de entropía en base64 url-safe: 43 caracteres sin relleno.
        assert len(t) >= 43
        assert re.fullmatch(r"[A-Za-z0-9_\-]+", t)


def test_csrf_valido_cuando_cookie_y_header_coinciden():
    t = new_csrf_token()
    assert verify_csrf(t, t) is True


def test_csrf_invalido_si_cookie_y_header_difieren():
    assert verify_csrf(new_csrf_token(), new_csrf_token()) is False
    assert verify_csrf("abc123", "abc124") is False


def test_csrf_invalido_si_difieren_en_longitud():
    t = new_csrf_token()
    assert verify_csrf(t, t + "x") is False
    assert verify_csrf(t[:-1], t) is False


@pytest.mark.parametrize(
    "cookie, header",
    [(None, "abc"), ("abc", None), (None, None), ("", ""), ("", "abc"), ("abc", "")],
)
def test_csrf_invalido_si_falta_cookie_o_header(cookie, header):
    assert verify_csrf(cookie, header) is False


@pytest.mark.xfail(
    strict=True,
    raises=TypeError,
    reason=(
        "BUG: verify_csrf usa secrets.compare_digest con str, que lanza TypeError "
        "si hay caracteres no ASCII; una cookie/header manipulado produce un 500 "
        "en vez de un 403."
    ),
)
@pytest.mark.parametrize(
    "cookie, header",
    [
        ("clave-ñ", "clave-á"),
        # Caso más realista: la cookie es el token ASCII que emitió el servidor y
        # solo el header llega manipulado (misma longitud, un carácter no ASCII).
        ("clave-x", "clave-ñ"),
    ],
)
def test_csrf_con_caracteres_no_ascii_devuelve_false_sin_excepcion(cookie, header):
    assert verify_csrf(cookie, header) is False


def test_nombres_de_cookies_y_header_son_el_contrato_con_los_clientes():
    """El frontend lee `bov_csrf` y envía `X-CSRF-Token`; Android usa las mismas."""
    assert (COOKIE_ACCESS, COOKIE_REFRESH, COOKIE_CSRF) == ("bov_access", "bov_refresh", "bov_csrf")
    assert HEADER_CSRF == "X-CSRF-Token"


# ─────────────────────────── Cookies ───────────────────────────


def test_cookie_de_acceso_es_httponly_y_vive_hasta_la_expiracion(ajustes, reloj_congelado):
    expira = INSTANTE + timedelta(hours=8)
    kw = cookie_kwargs_access(expira)

    # `expires` se valida aparte, por su efecto real en el header Set-Cookie
    # (ver test_set_cookie_lleva_expires_igual_a_la_expiracion). Aquí no se fija
    # su tipo para no convertir en contrato el valor que hoy se manda.
    assert "expires" in kw
    assert {k: v for k, v in kw.items() if k != "expires"} == {
        "max_age": 8 * 3600,
        "path": "/",
        "httponly": True,
        "secure": False,
        "samesite": "lax",
    }


def test_cookie_de_refresh_es_httponly(ajustes, reloj_congelado):
    kw = cookie_kwargs_refresh(INSTANTE + timedelta(days=30))
    assert kw["httponly"] is True
    assert kw["max_age"] == 30 * 24 * 3600


def test_cookie_csrf_no_es_httponly_para_que_el_frontend_la_lea(ajustes, reloj_congelado):
    kw = cookie_kwargs_csrf(INSTANTE + timedelta(days=7))
    assert kw["httponly"] is False
    assert kw["max_age"] == 7 * 24 * 3600


def test_cookies_respetan_secure_samesite_y_dominio_configurados(usar_ajustes, reloj_congelado):
    usar_ajustes(
        auth_cookie_secure=True,
        auth_cookie_samesite="strict",
        auth_cookie_domain=".bovapp.test",
    )
    for fabrica in (cookie_kwargs_access, cookie_kwargs_refresh, cookie_kwargs_csrf):
        kw = fabrica(INSTANTE + timedelta(hours=1))
        assert kw["secure"] is True
        assert kw["samesite"] == "strict"
        assert kw["domain"] == ".bovapp.test"


def test_sin_dominio_configurado_no_se_envia_domain(ajustes, reloj_congelado):
    assert "domain" not in cookie_kwargs_access(INSTANTE + timedelta(hours=1))


def test_expiracion_en_el_pasado_da_max_age_cero(ajustes, reloj_congelado):
    kw = cookie_kwargs_access(INSTANTE - timedelta(minutes=5))
    assert kw["max_age"] == 0


def test_los_parametros_de_cookie_funcionan_con_set_cookie_de_starlette(ajustes, reloj_congelado):
    respuesta = Response()
    respuesta.set_cookie(
        COOKIE_ACCESS, "valor-token", **cookie_kwargs_access(INSTANTE + timedelta(hours=8))
    )
    respuesta.set_cookie(
        COOKIE_CSRF, "valor-csrf", **cookie_kwargs_csrf(INSTANTE + timedelta(hours=8))
    )
    cabeceras = [v.decode("latin-1") for k, v in respuesta.raw_headers if k == b"set-cookie"]

    acceso = next(c for c in cabeceras if c.startswith("bov_access="))
    csrf = next(c for c in cabeceras if c.startswith("bov_csrf="))
    assert "HttpOnly" in acceso
    assert "Max-Age=28800" in acceso
    assert "Path=/" in acceso
    assert "samesite=lax" in acceso.lower()
    assert "HttpOnly" not in csrf


def _atributo_de_cookie(linea_set_cookie: str, nombre: str) -> str | None:
    for parte in linea_set_cookie.split(";"):
        clave, _, valor = parte.strip().partition("=")
        if clave.lower() == nombre.lower():
            return valor
    return None


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason=(
        "BUG: _cookie_kwargs manda expires=int(expire.timestamp()), pero Starlette "
        "(http.cookies) interpreta un entero como SEGUNDOS DESDE AHORA; el header "
        "Set-Cookie sale con Expires ~56 años en el futuro (año 2082-2083) en vez "
        "de la fecha de expiración del token. Hoy lo tapa Max-Age, que tiene "
        "prioridad en los navegadores y en OkHttp."
    ),
)
@pytest.mark.parametrize(
    "fabrica, nombre_cookie",
    [
        (cookie_kwargs_access, COOKIE_ACCESS),
        (cookie_kwargs_refresh, COOKIE_REFRESH),
        (cookie_kwargs_csrf, COOKIE_CSRF),
    ],
)
def test_set_cookie_lleva_expires_igual_a_la_expiracion(
    ajustes, reloj_congelado, fabrica, nombre_cookie
):
    """Tal como lo usa api/auth.py: response.set_cookie(nombre, valor, **kwargs)."""
    expira = INSTANTE + timedelta(hours=8)
    respuesta = Response()
    respuesta.set_cookie(nombre_cookie, "valor", **fabrica(expira))
    (linea,) = [v.decode("latin-1") for k, v in respuesta.raw_headers if k == b"set-cookie"]

    expires = _atributo_de_cookie(linea, "expires")
    assert expires is not None, linea
    # Debe ser la fecha absoluta de expiración (lun 28/09/2026 23:30 UTC),
    # coherente con Max-Age=28800 contado desde el instante congelado.
    assert parsedate_to_datetime(expires) == expira, linea
