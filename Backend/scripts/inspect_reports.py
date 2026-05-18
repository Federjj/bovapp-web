"""Inspecciona los archivos de reporte existentes para entender su estructura.

Solo lectura — no modifica nada. Imprime hojas, dimensiones y contenido relevante.
"""
import sys
from pathlib import Path

from openpyxl import load_workbook
from pyxlsb import open_workbook as open_xlsb

REPORTS_DIR = Path(r"D:\Documents\Repos\BovApp\reportes")

XLSM_FILES = [
    "2025 REPORTE DIARIO P2R 732.xlsm",
    "2025 REPORTE DIARIO G5S 685.xlsm",
]
XLSB_FILES = [
    "2025 REPORTE DIARIO K1R-417.xlsb",
]


def trunc(s: object, n: int = 30) -> str:
    s = "" if s is None else str(s)
    s = s.replace("\n", " ").strip()
    return (s[: n - 1] + "…") if len(s) > n else s


def inspect_xlsm(path: Path) -> None:
    print(f"\n{'=' * 80}")
    print(f"XLSM: {path.name}")
    print(f"{'=' * 80}")
    wb = load_workbook(path, data_only=True, read_only=True)
    print(f"Hojas: {wb.sheetnames}")
    for name in wb.sheetnames:
        ws = wb[name]
        print(f"\n--- Hoja: {name!r} ({ws.max_row} filas x {ws.max_column} cols) ---")
        # Imprimir hasta las primeras 40 filas, hasta 12 cols
        for r_idx, row in enumerate(ws.iter_rows(max_row=40, max_col=14, values_only=True), 1):
            if all(v is None for v in row):
                continue
            cells = " | ".join(trunc(v, 14) for v in row)
            print(f"  R{r_idx:02d}: {cells}")
    wb.close()


def inspect_xlsb(path: Path) -> None:
    print(f"\n{'=' * 80}")
    print(f"XLSB: {path.name}")
    print(f"{'=' * 80}")
    with open_xlsb(str(path)) as wb:
        names = wb.sheets
        print(f"Hojas: {names}")
        for name in names:
            with wb.get_sheet(name) as sheet:
                print(f"\n--- Hoja: {name!r} ---")
                for r_idx, row in enumerate(sheet.rows()):
                    if r_idx >= 40:
                        break
                    values = [cell.v for cell in row][:14]
                    if all(v is None for v in values):
                        continue
                    cells = " | ".join(trunc(v, 14) for v in values)
                    print(f"  R{r_idx + 1:02d}: {cells}")


def main() -> None:
    for f in XLSM_FILES:
        inspect_xlsm(REPORTS_DIR / f)
    for f in XLSB_FILES:
        inspect_xlsb(REPORTS_DIR / f)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
