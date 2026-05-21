"""Smoke test post-Fase 7.2: login + crear bus + listar buses (que era el bug
original que disparó toda la auth)."""
import asyncio
import sys

sys.path.insert(0, "/app/src")

import httpx

from bovapp.db import SessionLocal
from bovapp.models import User
from bovapp.services.security import hash_password


async def ensure_admin() -> tuple[str, str]:
    email = "admin@bovapp.example.com"
    password = "test-admin-123!"
    from sqlalchemy import select
    async with SessionLocal() as db:
        u = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
        if u is None:
            u = (await db.execute(select(User).where(User.is_default.is_(True)))).scalar_one()
        u.email = email
        u.password_hash = hash_password(password)
        u.is_superadmin = True
        u.display_name = "Test Admin"
        await db.commit()
    return email, password


async def main() -> None:
    email, password = await ensure_admin()
    base = "http://localhost:8000"
    async with httpx.AsyncClient(base_url=base, timeout=10) as client:
        r = await client.post(
            "/api/auth/login",
            json={"email": email, "password": password, "remember_me": False},
        )
        assert r.status_code == 200, r.text
        csrf = r.json()["csrf_token"]
        print(f"1) Login OK: csrf={csrf[:16]}...")

        # 2. Listar buses (debería estar vacío para este user, o tener los del default)
        r = await client.get("/api/buses")
        print(f"2) GET /buses (con sesión): {r.status_code} → {len(r.json())} buses")

        # 3. Crear bus CON CSRF
        r = await client.post(
            "/api/buses",
            headers={"X-CSRF-Token": csrf},
            json={"placa": "T9X-001", "alias": "test", "modelo": "Toyota Coaster"},
        )
        print(f"3) POST /buses con CSRF: {r.status_code}")
        if r.status_code in (200, 201):
            print(f"   bus creado: id={r.json()['id']}, user_id implícito")
        else:
            print(f"   body: {r.text[:200]}")

        # 4. POST sin CSRF (debería fallar)
        r = await client.post(
            "/api/buses",
            json={"placa": "Y8Z-999", "alias": "csrf-fail", "modelo": "x"},
        )
        print(f"4) POST sin CSRF: {r.status_code} (esperado 403)")

        # 5. Listar de nuevo: ahora debería tener el bus creado
        r = await client.get("/api/buses")
        buses = r.json()
        print(f"5) GET /buses post-create: {r.status_code} → {len(buses)} buses")
        for b in buses[-3:]:
            print(f"   - id={b['id']}, alias={b['alias']}, placa={b['placa']}")

        # 6. Sin sesión: 401
        async with httpx.AsyncClient(base_url=base) as fresh:
            r = await fresh.get("/api/buses")
            print(f"6) GET /buses sin sesión: {r.status_code} (esperado 401)")


if __name__ == "__main__":
    asyncio.run(main())
