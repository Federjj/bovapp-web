"""Smoke test del flujo de BusinessProfile + tool LLM."""
import asyncio
import sys

sys.path.insert(0, "/app/src")

import httpx

from bovapp.db import SessionLocal
from bovapp.services.tool_executor import execute_tool


async def main() -> None:
    base = "http://localhost:8000"
    async with httpx.AsyncClient(base_url=base, timeout=10) as client:
        # 1. GET inicial: debería existir el row vacío
        r = await client.get("/api/business/profile")
        print(f"1) GET profile inicial: {r.status_code}")
        print(f"   {r.json()}")

        # 2. PUT con datos esenciales
        update = {
            "razon_social": "Transportes Ramiro E.I.R.L.",
            "ruc": "20512345678",
            "direccion": "Av. España 1234",
            "ciudad": "Trujillo",
            "provincia": "Trujillo",
            "telefono": "+51 944 555 666",
            "email": "ramiro@ejemplo.com",
            "rep_primer_nombre": "Ramiro",
            "rep_apellido_paterno": "Perez",
            "rep_apellido_materno": "Gomez",
            "rep_dni": "12345678",
            "rep_cargo": "Titular Gerente",
            "regimen_tributario": "MYPE",
            "giro_negocio": "Transporte de pasajeros",
        }
        r = await client.put("/api/business/profile", json=update)
        print(f"\n2) PUT profile: {r.status_code}")
        print(f"   razon_social: {r.json()['razon_social']}")
        print(f"   nombre_completo_representante: {r.json()['nombre_completo_representante']}")

        # 3. GET de nuevo: debe tener los datos
        r = await client.get("/api/business/profile")
        print(f"\n3) GET profile post-PUT: {r.status_code}")
        print(f"   ruc={r.json()['ruc']}, ciudad={r.json()['ciudad']}, "
              f"regimen={r.json()['regimen_tributario']}")

        # 4. Listar régimenes para el dropdown
        r = await client.get("/api/business/regimenes")
        print(f"\n4) Regimenes options: {r.json()}")

    # 5. Llamar la tool LLM get_business_profile
    print("\n5) Tool LLM get_business_profile:")
    async with SessionLocal() as db:
        result = await execute_tool("get_business_profile", {}, db)
    print(f"   razon_social: {result['razon_social']}")
    print(f"   ruc: {result['ruc']}")
    print(f"   representante.nombre_completo: {result['representante']['nombre_completo']}")
    print(f"   ciudad: {result['ciudad']}, provincia: {result['provincia']}")
    print(f"   exists: {result['exists']}")


if __name__ == "__main__":
    asyncio.run(main())
