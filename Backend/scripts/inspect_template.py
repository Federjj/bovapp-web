"""Inspecciona el template 2026 nuevo en detalle: celdas, merges, fórmulas, macros."""
import sys
from pathlib import Path

from openpyxl import load_workbook

PATH = Path(r"D:\Documents\Repos\BovApp\reportes\2026 REPORTE DIARIO P2R 732.xlsm")


def trunc(s: object, n: int = 28) -> str:
    s = "" if s is None else str(s)
    s = s.replace("\n", " ").strip()
    return (s[: n - 1] + "…") if len(s) > n else s


def inspect_sheet(ws_name: str, wb, with_formulas: bool = True) -> None:
    ws = wb[ws_name]
    print(f"\n=== Hoja {ws_name!r} ({ws.max_row} filas x {ws.max_column} cols) ===")

    merged_ranges = [str(r) for r in ws.merged_cells.ranges]
    print(f"Merges: {len(merged_ranges)}: {merged_ranges[:15]}{'…' if len(merged_ranges) > 15 else ''}")

    for r_idx in range(1, min(ws.max_row + 1, 40)):
        row_cells = []
        any_val = False
        for c_idx in range(1, min(ws.max_column + 1, 16)):
            cell = ws.cell(row=r_idx, column=c_idx)
            v = cell.value
            if v is not None:
                any_val = True
            # Mostrar fórmulas tal cual (empezarán con =)
            row_cells.append(trunc(v, 14))
        if any_val:
            cells = " | ".join(row_cells)
            print(f"  R{r_idx:02d}: {cells}")


def main() -> None:
    wb = load_workbook(PATH, keep_vba=True, data_only=False)
    print(f"Hojas: {wb.sheetnames}")
    print(f"vba_archive: {wb.vba_archive is not None}")

    # Inspeccionar 1 sola hoja completa (la primera)
    if wb.sheetnames:
        inspect_sheet(wb.sheetnames[0], wb, with_formulas=True)

    # Si hay varias hojas, mostrar también la última para comparar
    if len(wb.sheetnames) > 1:
        print(f"\n[última hoja para comparar]")
        inspect_sheet(wb.sheetnames[-1], wb)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
