"""Smoke test del flujo de auth con cookies httpOnly + CSRF.

Pasos:
  1. Bootstrap admin (vía env vars + lifespan; lo simulamos creando user a mano si no existe)
  2. POST /api/auth/login → setea cookies + devuelve user + csrf_token
  3. GET /api/auth/me → con cookies, devuelve el user
  4. POST /api/auth/register (con CSRF) → crea un user normal
  5. POST /api/auth/logout → borra cookies
  6. GET /api/auth/me → 401 (sin sesión)
"""
import asyncio
import sys

sys.path.insert(0, "/app/src")

import httpx

from bovapp.db import SessionLocal
from bovapp.models import User
from bovapp.services.security import hash_password


async def ensure_admin() -> tuple[str, str]:
    """Crea (o asegura) un admin para el test, sin depender del lifespan."""
    email = "admin@bovapp.example.com"
    password = "test-admin-123!"
    from sqlalchemy import select
    async with SessionLocal() as db:
        u = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
        if u is None:
            # Buscar el is_default user (creado en migración 7f4b9c2d5e80) y upgradearlo
            u = (await db.execute(select(User).where(User.is_default.is_(True)))).scalar_one()
        u.email = email
        u.password_hash = hash_password(password)
        u.is_superadmin = True
        u.display_name = "Test Admin"
        await db.commit()
    return email, password


async def main() -> None:
    email, password = await ensure_admin()
    print(f"Admin asegurado: {email}")

    base = "http://localhost:8000"
    async with httpx.AsyncClient(base_url=base, timeout=10) as client:
        # 1. Login
        r = await client.post(
            "/api/auth/login",
            json={"email": email, "password": password, "remember_me": False},
        )
        print(f"\n1) POST /login: {r.status_code}")
        assert r.status_code == 200, r.text
        body = r.json()
        csrf = body["csrf_token"]
        print(f"   user: {body['user']['email']} (admin: {body['user']['is_superadmin']})")
        print(f"   csrf_token: {csrf[:20]}...")
        cookies_set = list(r.cookies.keys())
        print(f"   cookies seteadas: {cookies_set}")
        assert {"bov_access", "bov_refresh", "bov_csrf"}.issubset(set(cookies_set))

        # 2. GET /me con cookies
        r = await client.get("/api/auth/me")
        print(f"\n2) GET /me: {r.status_code}")
        assert r.status_code == 200
        print(f"   user: {r.json()['email']}")

        # 3. POST /register (con CSRF en header)
        r = await client.post(
            "/api/auth/register",
            headers={"X-CSRF-Token": csrf},
            json={
                "email": "ramiro@bovapp.example.com",
                "password": "ramiro-pass-456",
                "display_name": "Ramiro",
                "is_superadmin": False,
            },
        )
        print(f"\n3) POST /register (con CSRF): {r.status_code}")
        if r.status_code in (200, 201):
            print(f"   user creado: {r.json()['email']}")
        else:
            print(f"   body: {r.text[:200]}")

        # 4. POST /register SIN CSRF (debería fallar con 403)
        r = await client.post(
            "/api/auth/register",
            json={
                "email": "no-csrf@bovapp.example.com",
                "password": "12345678",
                "display_name": "Pirata",
            },
        )
        print(f"\n4) POST /register sin CSRF: {r.status_code} (esperado 403)")

        # 5. Refresh
        r = await client.post("/api/auth/refresh")
        print(f"\n5) POST /refresh: {r.status_code}")
        assert r.status_code == 200, r.text
        new_csrf = r.json()["csrf_token"]
        print(f"   nuevo csrf: {new_csrf[:20]}... (distinto: {new_csrf != csrf})")

        # 6. Logout
        r = await client.post("/api/auth/logout")
        print(f"\n6) POST /logout: {r.status_code}")

        # 7. GET /me después de logout (sin cookies) → 401
        async with httpx.AsyncClient(base_url=base) as fresh:
            r = await fresh.get("/api/auth/me")
            print(f"\n7) GET /me sin sesión: {r.status_code} (esperado 401)")


if __name__ == "__main__":
    asyncio.run(main())
