"""Smoke test del flujo completo de generate_document + download."""
import asyncio
import sys

sys.path.insert(0, "/app/src")

import httpx

from bovapp.services.tool_executor import execute_tool


async def main() -> None:
    # 1. Llamar confirm_data_for_document
    print("=== 1. confirm_data_for_document ===")
    result = await execute_tool(
        "confirm_data_for_document",
        {
            "summary": "Voy a generar un PDF de prueba con la portada de la flota. "
                       "Período: Mayo 2026. Ingresos S/ 87,600. ¿Te parece bien?",
            "format_pending": "pdf",
        },
        db=None,  # type: ignore[arg-type]  # esta tool no usa db
    )
    print(result)

    # 2. Llamar generate_document directamente
    print("\n=== 2. generate_document ===")
    result = await execute_tool(
        "generate_document",
        {
            "format": "pdf",
            "base_name": "prueba_tool_flow",
            "slides": [
                {
                    "template": "flota/01_portada",
                    "data": {
                        "titulo": "Reporte Tool Test",
                        "subtitulo": "Mayo 2026",
                        "total_ingresos": 87600,
                        "total_gastos": 41000,
                        "ganancia_neta": 39600,
                    },
                }
            ],
        },
        db=None,  # type: ignore[arg-type]  # esta tool tampoco
    )
    print(result)

    if not result.get("ok"):
        return

    download_url = result["download_url"]
    download_id = result["download_id"]
    print(f"\n=== 3. GET {download_url} ===")
    async with httpx.AsyncClient(base_url="http://localhost:8000", timeout=30) as client:
        r = await client.get(download_url)
        print(f"Status: {r.status_code}")
        print(f"Content-Type: {r.headers.get('content-type')}")
        print(f"Content-Disposition: {r.headers.get('content-disposition')}")
        print(f"Bytes: {len(r.content)}")

    # 4. analyze_uploaded_pdf con file_id inválido (esperamos error con mensaje útil)
    print("\n=== 4. analyze_uploaded_pdf (file_id inválido) ===")
    result = await execute_tool(
        "analyze_uploaded_pdf",
        {"file_id": "noexiste123"},
        db=None,  # type: ignore[arg-type]
    )
    print(result)


if __name__ == "__main__":
    asyncio.run(main())
