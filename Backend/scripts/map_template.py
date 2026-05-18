"""Mapea el template: por cada mes, identifica celdas de fecha + tabla FACTURAS.

Imprime info útil para implementar el generador.
"""
import sys
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

TEMPLATE = Path(r"D:\Documents\Repos\BovApp\Backend\templates\reporte_template.xlsm")
YEAR = 2026


def main() -> None:
    wb = load_workbook(TEMPLATE, keep_vba=True, data_only=False)

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        print(f"\n========================================")
        print(f"=== {sheet_name} ===")
        print(f"========================================")

        # Encontrar todas las celdas con fechas del año del template
        date_cells = []
        for row in ws.iter_rows(min_row=1, max_row=30, min_col=2, max_col=8):
            for cell in row:
                v = cell.value
                if isinstance(v, datetime) and v.year == YEAR:
                    date_cells.append((cell.row, cell.column, v.date()))

        # Solo dias del mes actual
        month_num = list(wb.sheetnames).index(sheet_name) + 1
        own_dates = [d for d in date_cells if d[2].month == month_num]
        print(f"Días del propio mes: {len(own_dates)}")
        if own_dates:
            print(f"  Primer: R{own_dates[0][0]}, col {get_column_letter(own_dates[0][1])} -> {own_dates[0][2]}")
            print(f"  Último: R{own_dates[-1][0]}, col {get_column_letter(own_dates[-1][1])} -> {own_dates[-1][2]}")

        # Tabla FACTURAS: buscar celda con "FACTURAS"
        facturas_start = None
        for row in ws.iter_rows(min_row=1, max_row=ws.max_row, min_col=9, max_col=12):
            for cell in row:
                if cell.value == "FACTURAS":
                    facturas_start = (cell.row, cell.column)
                    break
            if facturas_start:
                break
        if facturas_start:
            print(f"  FACTURAS header: R{facturas_start[0]} col {get_column_letter(facturas_start[1])}")
            # Buscar el "Total" debajo
            for r in range(facturas_start[0] + 1, facturas_start[0] + 40):
                if ws.cell(row=r, column=facturas_start[1]).value == "Total":
                    print(f"  FACTURAS Total: R{r}")
                    break

        # Buscar "Precio de día"
        for row in ws.iter_rows(min_row=1, max_row=15, min_col=9, max_col=15):
            for cell in row:
                if cell.value and "Precio" in str(cell.value):
                    print(f"  'Precio' label: R{cell.row} col {get_column_letter(cell.column)}")
                    # buscar valor numérico al lado
                    for c2 in range(cell.column + 1, cell.column + 6):
                        v = ws.cell(row=cell.row, column=c2).value
                        if isinstance(v, (int, float)):
                            print(f"  Precio value: R{cell.row} col {get_column_letter(c2)} = {v}")
                            break
                    break

        # Año y placa
        for r in range(1, 4):
            for c in range(1, 9):
                v = ws.cell(row=r, column=c).value
                if v == 2026:
                    print(f"  Año: R{r} col {get_column_letter(c)} = {v}")
                if isinstance(v, str) and "P2R" in v:
                    print(f"  Placa: R{r} col {get_column_letter(c)} = {v!r}")

        # Notas: buscar "NOTAS" o "Notas:"
        for row in ws.iter_rows(min_row=1, max_row=20, min_col=1, max_col=10):
            for cell in row:
                if cell.value and isinstance(cell.value, str) and "otas" in cell.value:
                    print(f"  Notas label: R{cell.row} col {get_column_letter(cell.column)} = {cell.value!r}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
