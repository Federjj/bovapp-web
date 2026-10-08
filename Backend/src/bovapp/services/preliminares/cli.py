"""Línea de comandos del generador de preliminares.

    python -m bovapp.services.preliminares entrada.json -o salida.pdf
    python -m bovapp.services.preliminares entrada.json --formato factura_sunat
    python -m bovapp.services.preliminares entrada.json --solo-calculo
    python -m bovapp.services.preliminares - --solo-calculo < entrada.json

- Lee la entrada en JSON (formato en README.md; ejemplo en
  ejemplo_entrada.json). Con `-` la lee de la entrada estándar.
- `--formato`: reemplaza el `formato` del JSON ("preliminar_sunat", el de
  la preliminar del portal SUNAT SOL, o "factura_sunat", el de la
  representación impresa de la factura).
- `--solo-calculo`: imprime el cálculo en JSON (montos, letras, detracción,
  neto y cuotas) y no genera PDF.
- Sin `-o`, el PDF se guarda junto al JSON con el nombre `<entrada>.pdf`.
- Siempre imprime el cálculo en la salida estándar, para que quien lo llame
  (una persona o una IA) pueda revisar los montos sin abrir el PDF.

Códigos de salida: 0 bien; 1 entrada inválida, que no cuadra o que no entra
en el formato; 2 error de uso. Los errores se explican en español.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from .calculo import ErrorCalculo, calcular
from .errores import errores_legibles
from .modelo import FORMATOS_PDF, PreliminarEntrada
from .render_pdf import ErrorDiagramacion, comprobar_diagramacion, renderizar_pdf


def _leer_entrada(ruta: str) -> PreliminarEntrada:
    texto = sys.stdin.read() if ruta == "-" else Path(ruta).read_text(encoding="utf-8")
    return PreliminarEntrada.model_validate(json.loads(texto))


def _salida_utf8() -> None:
    """En Windows la consola puede no ser UTF-8: evita errores con tildes y "Ñ"."""
    for flujo in (sys.stdout, sys.stderr):
        with contextlib.suppress(AttributeError, ValueError, OSError):
            flujo.reconfigure(encoding="utf-8")  # type: ignore[union-attr]


def main(argv: list[str] | None = None) -> int:
    _salida_utf8()
    parser = argparse.ArgumentParser(
        prog="python -m bovapp.services.preliminares",
        description="Genera la PRELIMINAR de una factura (PDF) a partir de un JSON.",
    )
    parser.add_argument("entrada", help="Archivo JSON de entrada ('-' para leer de stdin).")
    parser.add_argument("-o", "--salida", help="Ruta del PDF a generar.")
    parser.add_argument(
        "--formato", choices=FORMATOS_PDF,
        help="Formato del PDF (reemplaza el del JSON; por defecto, preliminar_sunat).",
    )
    parser.add_argument(
        "--solo-calculo", action="store_true",
        help="Solo imprime el cálculo en JSON; no genera el PDF.",
    )
    args = parser.parse_args(argv)

    try:
        entrada = _leer_entrada(args.entrada)
        if args.formato:
            entrada = PreliminarEntrada.model_validate(
                {**entrada.model_dump(), "formato": args.formato}
            )
    except FileNotFoundError:
        print(f"No existe el archivo: {args.entrada}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"El JSON no es válido: {exc}", file=sys.stderr)
        return 1
    except ValidationError as exc:
        print("La entrada no es válida:", file=sys.stderr)
        for linea in errores_legibles(exc):
            print(f"  - {linea}", file=sys.stderr)
        return 1

    try:
        calculo = calcular(entrada)
    except ErrorCalculo as exc:
        print(f"La entrada no cuadra: {exc}", file=sys.stderr)
        return 1
    try:
        paginas = comprobar_diagramacion(entrada, calculo)
    except ErrorDiagramacion as exc:
        print(f"No se puede dibujar: {exc}", file=sys.stderr)
        return 1

    resultado = {
        "formato": entrada.formato,
        "calculo": calculo.model_dump(mode="json"),
        "paginas": paginas,
    }
    if not args.solo_calculo:
        if args.salida:
            destino = Path(args.salida)
        elif args.entrada == "-":
            destino = Path("preliminar.pdf")
        else:
            destino = Path(args.entrada).with_suffix(".pdf")
        destino.write_bytes(renderizar_pdf(entrada, calculo))
        resultado["pdf"] = str(destino)

    for aviso in calculo.avisos:
        print(f"Aviso: {aviso}", file=sys.stderr)
    sys.stdout.write(json.dumps(resultado, ensure_ascii=False, indent=2) + "\n")
    return 0
