"""Pruebas de integración de la autenticación de la API (web y móvil).

Cubre, contra la app real y una base SQLite en memoria:
- Login web: credenciales correctas e incorrectas, cookies emitidas
  (`bov_access` y `bov_refresh` httpOnly, `bov_csrf` legible) y duración de
  la sesión según `remember_me`.
- `GET /api/auth/me` con y sin sesión, con tokens vencidos, de otro tipo o de
  un usuario que ya no existe.
- Renovación web (`/refresh`): rotación del token CSRF, conservación de
  `remember_me` y rechazo de un token de renovación vencido.
- Cierre de sesión (`/logout`).
- Login y renovación móvil: tokens en el cuerpo, `Authorization: Bearer`, sin
  cookies ni CSRF.
- Protección CSRF de doble envío en las mutaciones web (403 sin cabecera, con
  cabecera distinta o sin cookie) y la excepción del Bearer.
- Alta de usuarios (`/register`), reservada al superadmin.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
import pytest
from ayudas_api_integracion import CONTRASENA_PRUEBA, crear_bus
from sqlalchemy import select

from bovapp.config import get_settings
from bovapp.models import Bus, User
from bovapp.services.security import (
    COOKIE_ACCESS,
    COOKIE_CSRF,
    COOKIE_REFRESH,
    HEADER_CSRF,
    create_access_token,
    create_refresh_token,
    hash_password,
)

EMAIL = "ana@bovapp.pe"


def _set_cookies(resp) -> dict[str, str]:  # noqa: ANN001
    """Mapa nombre -> línea Set-Cookie completa de una respuesta."""
    salida: dict[str, str] = {}
    for linea in resp.headers.get_list("set-cookie"):
        nombre = linea.split("=", 1)[0].strip()
        salida[nombre] = linea
    return salida


def _max_age(linea_set_cookie: str) -> int:
    for parte in linea_set_cookie.split(";"):
        parte = parte.strip()
        if parte.lower().startswith("max-age="):
            return int(parte.split("=", 1)[1])
    raise AssertionError(f"Set-Cookie sin Max-Age: {linea_set_cookie}")


def _token(payload: dict) -> str:
    ajustes = get_settings()
    return jwt.encode(payload, ajustes.auth_jwt_secret, algorithm=ajustes.auth_jwt_algorithm)


# ─────────────────────────────── Login web ───────────────────────────────


async def test_login_correcto_emite_cookies_y_devuelve_usuario_y_csrf(
    crear_usuario, cliente_anonimo
):
    usuario = await crear_usuario(EMAIL, nombre="Ana")

    resp = await cliente_anonimo.post(
        "/api/auth/login", json={"email": EMAIL, "password": CONTRASENA_PRUEBA}
    )

    assert resp.status_code == 200
    cuerpo = resp.json()
    assert cuerpo["user"]["id"] == str(usuario.id)
    assert cuerpo["user"]["email"] == EMAIL
    assert cuerpo["user"]["display_name"] == "Ana"
    assert cuerpo["user"]["is_superadmin"] is False
    assert cuerpo["user"]["last_login_at"] is not None
    assert "password_hash" not in cuerpo["user"]
    assert cuerpo["csrf_token"]

    cookies = _set_cookies(resp)
    assert set(cookies) >= {COOKIE_ACCESS, COOKIE_REFRESH, COOKIE_CSRF}
    # Los JWT no son legibles desde JavaScript; el CSRF sí (doble envío).
    assert "httponly" in cookies[COOKIE_ACCESS].lower()
    assert "httponly" in cookies[COOKIE_REFRESH].lower()
    assert "httponly" not in cookies[COOKIE_CSRF].lower()
    assert cliente_anonimo.cookies.get(COOKIE_CSRF) == cuerpo["csrf_token"]


async def test_login_con_contrasena_incorrecta_responde_401_sin_cookies(
    crear_usuario, cliente_anonimo
):
    await crear_usuario(EMAIL)

    resp = await cliente_anonimo.post(
        "/api/auth/login", json={"email": EMAIL, "password": "otra-clave"}
    )

    assert resp.status_code == 401
    assert resp.json()["detail"] == "Credenciales inválidas"
    assert resp.headers.get_list("set-cookie") == []


async def test_login_con_email_inexistente_da_el_mismo_error_generico(cliente_anonimo):
    resp = await cliente_anonimo.post(
        "/api/auth/login", json={"email": "nadie@bovapp.pe", "password": "x"}
    )

    assert resp.status_code == 401
    # Mismo mensaje que la contraseña incorrecta: no revela si el email existe.
    assert resp.json()["detail"] == "Credenciales inválidas"


async def test_login_de_usuario_sin_contrasena_configurada_se_rechaza(
    crear_usuario, cliente_anonimo
):
    await crear_usuario(EMAIL, contrasena=None)

    resp = await cliente_anonimo.post(
        "/api/auth/login", json={"email": EMAIL, "password": CONTRASENA_PRUEBA}
    )

    assert resp.status_code == 401


async def test_login_con_email_mal_formado_responde_422(cliente_anonimo):
    resp = await cliente_anonimo.post(
        "/api/auth/login", json={"email": "no-es-un-email", "password": "x"}
    )

    assert resp.status_code == 422


async def test_login_funciona_con_hash_de_produccion(crear_usuario, cliente_anonimo):
    """El hash de `hash_password` (bcrypt de 12 rondas) se verifica en el login."""
    await crear_usuario(EMAIL, password_hash=hash_password("clave-produccion-9"))

    ok = await cliente_anonimo.post(
        "/api/auth/login", json={"email": EMAIL, "password": "clave-produccion-9"}
    )
    mal = await cliente_anonimo.post(
        "/api/auth/login", json={"email": EMAIL, "password": "clave-produccion-8"}
    )

    assert ok.status_code == 200
    assert mal.status_code == 401


async def test_remember_me_alarga_la_cookie_de_renovacion(crear_usuario, cliente_anonimo):
    await crear_usuario(EMAIL)
    # Las duraciones salen de la configuración (7/30 días y 8 horas por
    # defecto); se leen de ahí para no depender del `.env` de cada máquina.
    ajustes = get_settings()
    dia = 24 * 3600
    corta_esperada = ajustes.auth_refresh_token_days_short * dia
    larga_esperada = ajustes.auth_refresh_token_days_long * dia
    acceso_esperado = ajustes.auth_access_token_minutes * 60
    assert larga_esperada > corta_esperada

    corta = await cliente_anonimo.post(
        "/api/auth/login", json={"email": EMAIL, "password": CONTRASENA_PRUEBA}
    )
    larga = await cliente_anonimo.post(
        "/api/auth/login",
        json={"email": EMAIL, "password": CONTRASENA_PRUEBA, "remember_me": True},
    )

    max_age_corta = _max_age(_set_cookies(corta)[COOKIE_REFRESH])
    max_age_larga = _max_age(_set_cookies(larga)[COOKIE_REFRESH])
    assert corta_esperada - 60 <= max_age_corta <= corta_esperada
    assert larga_esperada - 60 <= max_age_larga <= larga_esperada
    # La cookie CSRF vive lo mismo que la de renovación (toda la sesión).
    assert larga_esperada - 60 <= _max_age(_set_cookies(larga)[COOKIE_CSRF]) <= larga_esperada
    # El access token dura lo mismo con o sin remember_me.
    for resp in (corta, larga):
        max_age_acceso = _max_age(_set_cookies(resp)[COOKIE_ACCESS])
        assert acceso_esperado - 60 <= max_age_acceso <= acceso_esperado


# ─────────────────────────────── /me ───────────────────────────────


async def test_me_sin_sesion_responde_401_con_www_authenticate(cliente_anonimo):
    resp = await cliente_anonimo.get("/api/auth/me")

    assert resp.status_code == 401
    assert resp.headers.get("www-authenticate") == "Bearer"


async def test_me_con_sesion_devuelve_el_usuario_de_la_cookie(usuario_a):
    resp = await usuario_a.get("/api/auth/me")

    assert resp.status_code == 200
    assert resp.json()["id"] == str(usuario_a.usuario_id)
    assert resp.json()["email"] == usuario_a.email


async def test_me_con_cookie_de_acceso_basura_responde_401(nuevo_cliente):
    cliente = nuevo_cliente()
    cliente.cookies.set(COOKIE_ACCESS, "esto-no-es-un-jwt")

    resp = await cliente.get("/api/auth/me")

    assert resp.status_code == 401


async def test_me_con_token_de_acceso_vencido_responde_401(crear_usuario, nuevo_cliente):
    usuario = await crear_usuario(EMAIL)
    vencido = _token(
        {
            "sub": str(usuario.id),
            "kind": "access",
            "iat": datetime(2020, 1, 1, tzinfo=UTC),
            "exp": datetime(2020, 1, 1, 8, tzinfo=UTC),
        }
    )
    cliente = nuevo_cliente()

    resp = await cliente.get("/api/auth/me", headers={"Authorization": f"Bearer {vencido}"})

    assert resp.status_code == 401


async def test_me_con_token_firmado_con_otro_secreto_responde_401(crear_usuario, nuevo_cliente):
    usuario = await crear_usuario(EMAIL)
    # Vencimiento fijo muy lejano: el único motivo de rechazo es la firma.
    falso = jwt.encode(
        {
            "sub": str(usuario.id),
            "kind": "access",
            "exp": datetime(2099, 1, 1, tzinfo=UTC),
        },
        "otro-secreto-que-no-es-el-del-servidor",
        algorithm="HS256",
    )
    cliente = nuevo_cliente()

    resp = await cliente.get("/api/auth/me", headers={"Authorization": f"Bearer {falso}"})

    assert resp.status_code == 401


async def test_refresh_token_no_sirve_como_token_de_acceso(crear_usuario, nuevo_cliente):
    usuario = await crear_usuario(EMAIL)
    refresh, _ = create_refresh_token(usuario.id)
    cliente = nuevo_cliente()

    resp = await cliente.get("/api/auth/me", headers={"Authorization": f"Bearer {refresh}"})

    assert resp.status_code == 401


async def test_token_de_usuario_eliminado_deja_de_servir(usuario_a, db):
    usuario = await db.get(User, usuario_a.usuario_id)
    await db.delete(usuario)
    await db.commit()

    resp = await usuario_a.get("/api/auth/me")

    assert resp.status_code == 401


async def test_bearer_invalido_no_recurre_a_la_cookie_valida(usuario_a):
    resp = await usuario_a.get("/api/auth/me", headers={"Authorization": "Bearer basura"})

    assert resp.status_code == 401


# ─────────────────────────────── Refresh web ───────────────────────────────


async def test_refresh_rota_el_csrf_y_el_anterior_deja_de_valer(usuario_a):
    csrf_viejo = usuario_a.csrf

    resp = await usuario_a.post("/api/auth/refresh", csrf=False)

    assert resp.status_code == 200
    csrf_nuevo = resp.json()["csrf_token"]
    assert csrf_nuevo != csrf_viejo
    assert usuario_a.cliente.cookies.get(COOKIE_CSRF) == csrf_nuevo
    assert resp.json()["user"]["id"] == str(usuario_a.usuario_id)

    # Con el token viejo la mutación se rechaza; con el nuevo pasa.
    rechazada = await usuario_a.post(
        "/api/buses",
        json={"placa": "ABC-123", "alias": "k1r"},
        csrf=False,
        headers={HEADER_CSRF: csrf_viejo},
    )
    assert rechazada.status_code == 403
    usuario_a.csrf = csrf_nuevo
    aceptada = await usuario_a.post("/api/buses", json={"placa": "ABC-123", "alias": "k1r"})
    assert aceptada.status_code == 201


async def test_refresh_sin_cookie_responde_401(cliente_anonimo):
    resp = await cliente_anonimo.post("/api/auth/refresh")

    assert resp.status_code == 401
    assert resp.json()["detail"] == "Refresh token faltante"


async def test_refresh_con_token_de_acceso_en_la_cookie_se_rechaza(crear_usuario, nuevo_cliente):
    usuario = await crear_usuario(EMAIL)
    acceso, _ = create_access_token(usuario.id)
    cliente = nuevo_cliente()
    cliente.cookies.set(COOKIE_REFRESH, acceso)

    resp = await cliente.post("/api/auth/refresh")

    assert resp.status_code == 401


async def test_refresh_de_usuario_eliminado_responde_401(usuario_a, db):
    usuario = await db.get(User, usuario_a.usuario_id)
    await db.delete(usuario)
    await db.commit()

    resp = await usuario_a.post("/api/auth/refresh", csrf=False)

    assert resp.status_code == 401
    assert resp.json()["detail"] == "User no existe"


async def test_refresh_conserva_remember_me(crear_usuario, iniciar_sesion):
    await crear_usuario(EMAIL)
    sesion = await iniciar_sesion(EMAIL, remember_me=True)

    resp = await sesion.post("/api/auth/refresh", csrf=False)

    assert resp.status_code == 200
    nuevo_refresh = sesion.cliente.cookies.get(COOKIE_REFRESH)
    ajustes = get_settings()
    datos = jwt.decode(
        nuevo_refresh, ajustes.auth_jwt_secret, algorithms=[ajustes.auth_jwt_algorithm]
    )
    assert datos["kind"] == "refresh"
    assert datos["remember_me"] is True
    larga = ajustes.auth_refresh_token_days_long * 24 * 3600
    assert larga - 60 <= _max_age(_set_cookies(resp)[COOKIE_REFRESH]) <= larga


async def test_refresh_con_token_de_renovacion_vencido_responde_401_sin_cookies(
    crear_usuario, nuevo_cliente
):
    usuario = await crear_usuario(EMAIL)
    vencido = _token(
        {
            "sub": str(usuario.id),
            "kind": "refresh",
            "remember_me": True,
            "iat": datetime(2020, 1, 1, tzinfo=UTC),
            "exp": datetime(2020, 1, 31, tzinfo=UTC),
        }
    )
    cliente = nuevo_cliente()
    cliente.cookies.set(COOKIE_REFRESH, vencido)

    web = await cliente.post("/api/auth/refresh")
    movil = await nuevo_cliente().post(
        "/api/auth/refresh-mobile", json={"refresh_token": vencido}
    )

    assert web.status_code == 401
    assert web.json()["detail"] == "Token expirado"
    # Un refresh rechazado no debe emitir una sesión nueva.
    assert web.headers.get_list("set-cookie") == []
    assert movil.status_code == 401


# ─────────────────────────────── Logout ───────────────────────────────


async def test_logout_borra_las_tres_cookies_y_cierra_la_sesion(usuario_a):
    resp = await usuario_a.post("/api/auth/logout", csrf=False)

    assert resp.status_code == 204
    cookies = _set_cookies(resp)
    for nombre in (COOKIE_ACCESS, COOKIE_REFRESH, COOKIE_CSRF):
        assert nombre in cookies
        assert _max_age(cookies[nombre]) == 0
    assert usuario_a.cliente.cookies.get(COOKIE_ACCESS) is None

    despues = await usuario_a.get("/api/auth/me")
    assert despues.status_code == 401


# ─────────────────────────────── Móvil ───────────────────────────────


async def test_login_movil_devuelve_tokens_en_el_cuerpo_sin_cookies(
    crear_usuario, cliente_anonimo
):
    usuario = await crear_usuario(EMAIL)

    resp = await cliente_anonimo.post(
        "/api/auth/login-mobile", json={"email": EMAIL, "password": CONTRASENA_PRUEBA}
    )

    assert resp.status_code == 200
    cuerpo = resp.json()
    assert cuerpo["access_token"] and cuerpo["refresh_token"]
    assert cuerpo["user"]["id"] == str(usuario.id)
    assert "csrf_token" not in cuerpo
    assert resp.headers.get_list("set-cookie") == []
    acceso = datetime.fromisoformat(cuerpo["access_expires_at"])
    renovacion = datetime.fromisoformat(cuerpo["refresh_expires_at"])
    ajustes = get_settings()
    # Sin remember_me: la renovación dura la sesión corta; el acceso, unas horas.
    esperado = timedelta(days=ajustes.auth_refresh_token_days_short) - timedelta(
        minutes=ajustes.auth_access_token_minutes
    )
    assert abs((renovacion - acceso) - esperado) < timedelta(seconds=5)


async def test_login_movil_con_contrasena_incorrecta_responde_401(
    crear_usuario, cliente_anonimo
):
    await crear_usuario(EMAIL)

    resp = await cliente_anonimo.post(
        "/api/auth/login-mobile", json={"email": EMAIL, "password": "mala"}
    )

    assert resp.status_code == 401


async def test_bearer_movil_autentica_y_muta_sin_csrf(crear_usuario, nuevo_cliente, db):
    usuario = await crear_usuario(EMAIL)
    login = await nuevo_cliente().post(
        "/api/auth/login-mobile", json={"email": EMAIL, "password": CONTRASENA_PRUEBA}
    )
    token = login.json()["access_token"]
    movil = nuevo_cliente()
    cabeceras = {"Authorization": f"Bearer {token}"}

    me = await movil.get("/api/auth/me", headers=cabeceras)
    creado = await movil.post(
        "/api/buses", json={"placa": "MOV-001", "alias": "m1"}, headers=cabeceras
    )

    assert me.status_code == 200
    assert me.json()["id"] == str(usuario.id)
    assert creado.status_code == 201
    bus = (await db.execute(select(Bus).where(Bus.placa == "MOV-001"))).scalar_one()
    assert bus.user_id == usuario.id


async def test_refresh_movil_entrega_un_par_nuevo_valido(crear_usuario, nuevo_cliente):
    await crear_usuario(EMAIL)
    login = await nuevo_cliente().post(
        "/api/auth/login-mobile",
        json={"email": EMAIL, "password": CONTRASENA_PRUEBA, "remember_me": True},
    )

    resp = await nuevo_cliente().post(
        "/api/auth/refresh-mobile", json={"refresh_token": login.json()["refresh_token"]}
    )

    assert resp.status_code == 200
    nuevo = resp.json()
    me = await nuevo_cliente().get(
        "/api/auth/me", headers={"Authorization": f"Bearer {nuevo['access_token']}"}
    )
    assert me.status_code == 200
    ajustes = get_settings()
    datos = jwt.decode(
        nuevo["refresh_token"], ajustes.auth_jwt_secret, algorithms=[ajustes.auth_jwt_algorithm]
    )
    assert datos["remember_me"] is True


async def test_refresh_movil_rechaza_un_token_de_acceso(crear_usuario, nuevo_cliente):
    await crear_usuario(EMAIL)
    login = await nuevo_cliente().post(
        "/api/auth/login-mobile", json={"email": EMAIL, "password": CONTRASENA_PRUEBA}
    )

    resp = await nuevo_cliente().post(
        "/api/auth/refresh-mobile", json={"refresh_token": login.json()["access_token"]}
    )

    assert resp.status_code == 401


# ─────────────────────────────── CSRF ───────────────────────────────


async def test_mutacion_web_sin_cabecera_csrf_responde_403_y_no_crea_nada(usuario_a, db):
    resp = await usuario_a.post(
        "/api/buses", json={"placa": "ABC-123", "alias": "k1r"}, csrf=False
    )

    assert resp.status_code == 403
    assert "CSRF" in resp.json()["detail"]
    assert (await db.execute(select(Bus))).scalars().all() == []


async def test_mutacion_web_con_csrf_distinto_a_la_cookie_responde_403(usuario_a):
    otro = "x" * len(usuario_a.csrf)

    resp = await usuario_a.post(
        "/api/buses",
        json={"placa": "ABC-123", "alias": "k1r"},
        csrf=False,
        headers={HEADER_CSRF: otro},
    )

    assert resp.status_code == 403


async def test_mutacion_web_sin_cookie_csrf_responde_403_aunque_haya_cabecera(usuario_a):
    usuario_a.cliente.cookies.delete(COOKIE_CSRF)

    resp = await usuario_a.post("/api/buses", json={"placa": "ABC-123", "alias": "k1r"})

    assert resp.status_code == 403


async def test_patch_y_delete_sin_csrf_se_rechazan_y_no_cambian_el_bus(usuario_a):
    bus = await crear_bus(usuario_a, "ABC-123", "k1r")

    patch = await usuario_a.patch(
        f"/api/buses/{bus['id']}", json={"alias": "cambiado"}, csrf=False
    )
    borrado = await usuario_a.delete(f"/api/buses/{bus['id']}", csrf=False)

    assert patch.status_code == 403
    assert borrado.status_code == 403
    actual = await usuario_a.get(f"/api/buses/{bus['id']}")
    assert actual.status_code == 200
    assert actual.json()["alias"] == "k1r"


async def test_lecturas_no_exigen_csrf(usuario_a):
    await crear_bus(usuario_a, "ABC-123", "k1r")

    resp = await usuario_a.get("/api/buses")

    assert resp.status_code == 200
    assert [b["alias"] for b in resp.json()] == ["k1r"]


async def test_bearer_falso_salta_el_csrf_pero_no_autentica(usuario_a, db):
    """Un Bearer inválido omite el CSRF, pero tampoco usa la cookie: 401."""
    resp = await usuario_a.post(
        "/api/buses",
        json={"placa": "ABC-123", "alias": "k1r"},
        csrf=False,
        headers={"Authorization": "Bearer inventado"},
    )

    assert resp.status_code == 401
    assert (await db.execute(select(Bus))).scalars().all() == []


async def test_cabecera_authorization_no_bearer_no_exime_del_csrf(usuario_a):
    resp = await usuario_a.post(
        "/api/buses",
        json={"placa": "ABC-123", "alias": "k1r"},
        csrf=False,
        headers={"Authorization": "Basic YWJjOmRlZg=="},
    )

    assert resp.status_code == 403


# ─────────────────────────────── Registro ───────────────────────────────


async def test_superadmin_registra_un_usuario_que_luego_puede_entrar(
    crear_usuario, iniciar_sesion, db
):
    await crear_usuario("admin@bovapp.pe", superadmin=True)
    admin = await iniciar_sesion("admin@bovapp.pe")

    resp = await admin.post(
        "/api/auth/register",
        json={
            "email": "nuevo@bovapp.pe",
            "password": "clave-larga-1",
            "display_name": "Nuevo",
        },
    )

    assert resp.status_code == 201
    assert resp.json()["email"] == "nuevo@bovapp.pe"
    assert resp.json()["is_superadmin"] is False
    nuevo = (
        await db.execute(select(User).where(User.email == "nuevo@bovapp.pe"))
    ).scalar_one()
    assert nuevo.password_hash and nuevo.password_hash != "clave-larga-1"
    sesion_nuevo = await iniciar_sesion("nuevo@bovapp.pe", "clave-larga-1")
    assert sesion_nuevo.usuario_id == UUID(resp.json()["id"])


async def test_registro_por_usuario_comun_responde_403(usuario_a):
    resp = await usuario_a.post(
        "/api/auth/register",
        json={"email": "x@bovapp.pe", "password": "clave-larga-1", "display_name": "X"},
    )

    assert resp.status_code == 403
    assert resp.json()["detail"] == "Requiere permisos de superadmin"


async def test_registro_sin_csrf_responde_403(crear_usuario, iniciar_sesion):
    await crear_usuario("admin@bovapp.pe", superadmin=True)
    admin = await iniciar_sesion("admin@bovapp.pe")

    resp = await admin.post(
        "/api/auth/register",
        json={"email": "x@bovapp.pe", "password": "clave-larga-1", "display_name": "X"},
        csrf=False,
    )

    assert resp.status_code == 403


@pytest.mark.parametrize(
    ("email", "password", "esperado"),
    [
        ("admin@bovapp.pe", "clave-larga-1", 409),  # email ya registrado
        ("corta@bovapp.pe", "1234567", 422),  # menos de 8 caracteres
    ],
)
async def test_registro_rechaza_email_duplicado_y_contrasena_corta(
    crear_usuario, iniciar_sesion, email, password, esperado
):
    await crear_usuario("admin@bovapp.pe", superadmin=True)
    admin = await iniciar_sesion("admin@bovapp.pe")

    resp = await admin.post(
        "/api/auth/register",
        json={"email": email, "password": password, "display_name": "X"},
    )

    assert resp.status_code == esperado
