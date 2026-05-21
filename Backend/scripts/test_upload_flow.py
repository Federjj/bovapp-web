"""Smoke test del flujo de upload de PDF.

Genera un PDF de prueba con Playwright (reutiliza slides_to_pdf), lo sube al
endpoint /api/uploads/pdf y verifica que el texto se extrae correctamente.
"""
import asyncio
import sys

sys.path.insert(0, "/app/src")

import httpx

from bovapp.services.documents import slides_to_pdf


async def main() -> None:
    # 1. Generar un PDF de prueba (1 slide simple)
    slides = [
        {
            "template": "flota/01_portada",
            "data": {
                "titulo": "Contrato de Prueba",
                "subtitulo": "Periodo: Mayo 2026",
                "total_ingresos": 87600,
                "total_gastos": 41000,
                "ganancia_neta": 39600,
            },
        }
    ]
    pdf_bytes = await slides_to_pdf(slides)
    print(f"1) PDF generado: {len(pdf_bytes)} bytes")

    base = "http://localhost:8000"
    async with httpx.AsyncClient(base_url=base, timeout=30) as client:
        # 2. POST /api/uploads/pdf con multipart
        files = {"file": ("contrato_test.pdf", pdf_bytes, "application/pdf")}
        r = await client.post("/api/uploads/pdf", files=files)
        print(f"2) Upload status: {r.status_code}")
        if r.status_code != 201:
            print(f"   Body: {r.text}")
            return
        info = r.json()
        file_id = info["file_id"]
        print(f"   file_id={file_id}, pages={info['pages']}, size={info['size_bytes']}b")

        # 3. GET metadata
        r = await client.get(f"/api/uploads/{file_id}")
        print(f"3) GET metadata: {r.status_code}")
        print(f"   {r.json()}")

        # 4. GET texto extraído
        r = await client.get(f"/api/uploads/{file_id}/text")
        print(f"4) GET text: {r.status_code}")
        data = r.json()
        print(f"   pages: {data['pages']}, full_text len: {len(data['full_text'])}")
        print(f"   preview: {data['full_text'][:200]}...")

        # 5. GET una página específica
        r = await client.get(f"/api/uploads/{file_id}/text?page=1")
        print(f"5) GET text page=1: {r.status_code}")
        print(f"   text: {r.json()['text'][:120]}...")

        # 6. GET el PDF de vuelta
        r = await client.get(f"/api/uploads/{file_id}/file")
        print(f"6) GET file: {r.status_code} ({len(r.content)} bytes)")

        # 7. DELETE
        r = await client.delete(f"/api/uploads/{file_id}")
        print(f"7) DELETE: {r.status_code}")

        # 8. GET tras delete debe ser 404
        r = await client.get(f"/api/uploads/{file_id}")
        print(f"8) GET tras delete: {r.status_code} (esperado 404)")


if __name__ == "__main__":
    asyncio.run(main())
