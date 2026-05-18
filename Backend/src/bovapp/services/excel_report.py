"""Generador del informe anual en formato Excel (.xlsm) usando el template del dueño.

Carga `Backend/templates/reporte_template.xlsm`, lo clona por bus, e inyecta los
datos manteniendo intactas las fórmulas y macros existentes.

Cambios respecto al template original:
- B1 se cambia al año pedido (todo el calendario se recalcula por fórmulas).
- F1 se cambia con la placa del bus.
- N7 se actualiza con la tarifa principal del mes.
- Las celdas de CONTENIDO (filas pares: B4:H4, B6:H6, ... B14:C14) se pintan
  verde / rojo según trabajó / no trabajó, usando copia exacta de los fills de
  N8 (verde de referencia) y M6 (rojo de referencia) — así `ContarCeldasConColor`
  cuenta bien.
- Esas mismas celdas reciben las notas del día + ingresos extra + gastos.
- Las tablas FACTURAS (K15:L28) e INGRESOS EXTRA (N15:O28) se llenan.
- Las fórmulas existentes (M5, M6, N8, N9, N10, N11, L29, O29) NO se tocan.
"""
import calendar as cal
import io
import re
import zipfile
from collections import defaultdict
from copy import copy
from datetime import date
from decimal import Decimal
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font
from openpyxl.worksheet.worksheet import Worksheet
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.models import Bus, DailyRecord, Expense, ExtraIncome, MonthlyNote, Tarifa

TEMPLATE_PATH = (
    Path(__file__).resolve().parent.parent.parent.parent / "templates" / "reporte_template.xlsm"
)

# Filas con números de día / con contenido (debajo). Cada par.
DATE_ROWS = (3, 5, 7, 9, 11, 13)
# La fila de contenido siempre es date_row + 1: (4, 6, 8, 10, 12, 14)

# Tabla FACTURAS y tabla INGRESOS EXTRA (ya están en el template)
FACTURAS_START_ROW = 15
FACTURAS_END_ROW = 28  # K28:L28 es la última fila de datos (R29 es Total)
EXTRAS_START_ROW = 15
EXTRAS_END_ROW = 28  # mismas filas que FACTURAS, en cols N-O

# Cell de color de referencia para verde (días trabajados) y rojo (no trabajados)
GREEN_REF_CELL = "N8"
RED_REF_CELL = "M6"

CONTENT_FONT = Font(name="Calibri", size=9, color="0F1A1D")
CONTENT_ALIGN = Alignment(horizontal="left", vertical="top", wrap_text=True)

MONTH_NAMES = {
    1: "Enero", 2: "Febrero", 3: "Marzo", 4: "Abril",
    5: "Mayo", 6: "Junio", 7: "Julio", 8: "Agosto",
    9: "Setiembre", 10: "Octubre", 11: "Noviembre", 12: "Diciembre",
}


def _tarifa_vigente(tarifas: list[Tarifa], dia: date) -> Tarifa | None:
    for t in tarifas:
        if t.fecha_inicio <= dia and (t.fecha_fin is None or t.fecha_fin >= dia):
            return t
    return None


def _money(value: Decimal | float | int) -> float:
    return float(value)


def _format_amount(value: Decimal | float) -> str:
    return f"S/ {_money(value):,.0f}"


async def generate_year_report(
    db: AsyncSession, bus_id: int, year: int
) -> tuple[bytes, str]:
    """Genera el .xlsm anual de un bus y devuelve (bytes, filename)."""
    bus = await db.get(Bus, bus_id)
    if bus is None:
        raise ValueError(f"Bus {bus_id} no encontrado")

    desde = date(year, 1, 1)
    hasta = date(year, 12, 31)

    records = list((await db.execute(
        select(DailyRecord)
        .where(DailyRecord.bus_id == bus_id)
        .where(DailyRecord.fecha >= desde)
        .where(DailyRecord.fecha <= hasta)
    )).scalars().all())
    records_by_date = {r.fecha: r for r in records}

    tarifas = list((await db.execute(
        select(Tarifa)
        .where(Tarifa.bus_id == bus_id)
        .where(Tarifa.fecha_inicio <= hasta)
        .where(or_(Tarifa.fecha_fin.is_(None), Tarifa.fecha_fin >= desde))
        .order_by(Tarifa.fecha_inicio.desc())
    )).scalars().all())

    expenses = list((await db.execute(
        select(Expense)
        .where(Expense.bus_id == bus_id)
        .where(Expense.fecha >= desde)
        .where(Expense.fecha <= hasta)
        .order_by(Expense.fecha, Expense.id)
    )).scalars().all())
    expenses_by_date: dict[date, list[Expense]] = defaultdict(list)
    for e in expenses:
        expenses_by_date[e.fecha].append(e)

    extras = list((await db.execute(
        select(ExtraIncome)
        .where(ExtraIncome.bus_id == bus_id)
        .where(ExtraIncome.fecha >= desde)
        .where(ExtraIncome.fecha <= hasta)
        .order_by(ExtraIncome.fecha, ExtraIncome.id)
    )).scalars().all())
    extras_by_date: dict[date, list[ExtraIncome]] = defaultdict(list)
    for ei in extras:
        extras_by_date[ei.fecha].append(ei)

    notes = list((await db.execute(
        select(MonthlyNote)
        .where(MonthlyNote.bus_id == bus_id)
        .where(MonthlyNote.year == year)
    )).scalars().all())
    notes_by_month = {n.month: n.contenido for n in notes}

    # Carga el template manteniendo VBA + fórmulas
    wb = load_workbook(TEMPLATE_PATH, keep_vba=True, data_only=False)

    # Snapshot de los fills de referencia (verde N8 / rojo M6) desde la primera hoja
    first_ws = wb[wb.sheetnames[0]]
    green_fill = copy(first_ws[GREEN_REF_CELL].fill)
    red_fill = copy(first_ws[RED_REF_CELL].fill)

    for month in range(1, 13):
        sheet_name = MONTH_NAMES[month]
        if sheet_name not in wb.sheetnames:
            continue
        ws = wb[sheet_name]
        _fill_month(
            ws=ws,
            bus=bus,
            year=year,
            month=month,
            records_by_date=records_by_date,
            tarifas=tarifas,
            expenses_by_date=expenses_by_date,
            extras_by_date=extras_by_date,
            monthly_note=notes_by_month.get(month),
            green_fill=green_fill,
            red_fill=red_fill,
        )

    buf = io.BytesIO()
    wb.save(buf)
    # Openpyxl no preserva drawings (botones de macros). Los reinyectamos
    # copiando del template original.
    patched = _inject_drawings_from_template(buf.getvalue(), TEMPLATE_PATH)
    filename = f"{year} REPORTE {bus.placa}.xlsm"
    return patched, filename


def _fill_month(
    ws: Worksheet,
    bus: Bus,
    year: int,
    month: int,
    records_by_date: dict[date, DailyRecord],
    tarifas: list[Tarifa],
    expenses_by_date: dict[date, list[Expense]],
    extras_by_date: dict[date, list[ExtraIncome]],
    monthly_note: str | None,
    green_fill,
    red_fill,
) -> None:
    last_day = cal.monthrange(year, month)[1]

    # 1) Año en B1 (las fechas se autoajustan por fórmula)
    ws["B1"] = year
    # 2) Placa en F1
    ws["F1"] = bus.placa
    # 3) Tarifa principal en N7 (la vigente al día 1 del mes)
    primer_dia = date(year, month, 1)
    tarifa_principal = _tarifa_vigente(tarifas, primer_dia)
    if tarifa_principal is not None:
        ws["N7"] = _money(tarifa_principal.valor)

    # 4) Para cada celda de fecha en el calendario, identificar el día y pintar
    #    la celda de CONTENIDO (fila +1) verde/rojo + escribir notas/extras/gastos
    for date_row in DATE_ROWS:
        content_row = date_row + 1
        for col in range(2, 9):  # B..H
            date_cell = ws.cell(row=date_row, column=col)
            v = date_cell.value
            # v puede ser datetime o un ArrayFormula (en col B suele ser formula)
            day_value = None
            if hasattr(v, "year") and hasattr(v, "month"):
                if v.year == year and v.month == month:
                    day_value = v.day
            if day_value is None:
                continue  # no es del propio mes

            fecha = date(year, month, day_value)
            record = records_by_date.get(fecha)

            content_cell = ws.cell(row=content_row, column=col)

            # Color según estado
            if record is None:
                # sin registro → no pintar (mantiene el default del template)
                pass
            elif record.trabajado:
                content_cell.fill = copy(green_fill)
            else:
                content_cell.fill = copy(red_fill)

            # Texto: notas + ingresos extra + gastos del día
            lines: list[str] = []
            if record and record.notas:
                lines.append(record.notas.strip())
            for ei in extras_by_date.get(fecha, []):
                lines.append(f"+ {_format_amount(ei.monto)} {ei.descripcion}")
            for e in expenses_by_date.get(fecha, []):
                lines.append(f"- {_format_amount(e.monto)} {e.descripcion}")

            content_cell.value = "\n".join(lines) if lines else None
            content_cell.font = CONTENT_FONT
            content_cell.alignment = CONTENT_ALIGN

    # 5) Llenar tabla FACTURAS (K15:L28) — 14 filas máx
    all_expenses = [
        e for d in range(1, last_day + 1) for e in expenses_by_date.get(date(year, month, d), [])
    ]
    facturas_capacity = FACTURAS_END_ROW - FACTURAS_START_ROW + 1
    for i in range(facturas_capacity):
        r = FACTURAS_START_ROW + i
        desc_cell = ws.cell(row=r, column=11)  # K
        monto_cell = ws.cell(row=r, column=12)  # L
        if i < len(all_expenses):
            e = all_expenses[i]
            desc_cell.value = f"{e.fecha.strftime('%d/%m')} · {e.descripcion}"
            monto_cell.value = _money(e.monto)
        else:
            desc_cell.value = None
            monto_cell.value = None
    if len(all_expenses) > facturas_capacity:
        overflow = len(all_expenses) - facturas_capacity
        ws.cell(
            row=FACTURAS_END_ROW,
            column=11,
            value=f"(+{overflow} más, ver app)",
        ).font = Font(name="Calibri", size=9, italic=True, color="A03333")

    # 6) Llenar tabla INGRESOS EXTRA (N15:O28) — 14 filas máx
    all_extras = [
        ei for d in range(1, last_day + 1) for ei in extras_by_date.get(date(year, month, d), [])
    ]
    extras_capacity = EXTRAS_END_ROW - EXTRAS_START_ROW + 1
    for i in range(extras_capacity):
        r = EXTRAS_START_ROW + i
        desc_cell = ws.cell(row=r, column=14)  # N
        monto_cell = ws.cell(row=r, column=15)  # O
        if i < len(all_extras):
            ei = all_extras[i]
            desc_cell.value = f"{ei.fecha.strftime('%d/%m')} · {ei.descripcion}"
            monto_cell.value = _money(ei.monto)
        else:
            desc_cell.value = None
            monto_cell.value = None
    if len(all_extras) > extras_capacity:
        overflow = len(all_extras) - extras_capacity
        ws.cell(
            row=EXTRAS_END_ROW,
            column=14,
            value=f"(+{overflow} más, ver app)",
        ).font = Font(name="Calibri", size=9, italic=True, color="A03333")

    # 7) Nota del mes (si la hay) — el label "NOTAS:" está en D13 (o cercano).
    # El contenido del usuario va DEBAJO del label, en una fila siguiente. Como
    # ese rango está mergeado en el template, hay que escribir en el anchor del
    # merge, no en una MergedCell (que es read-only).
    if monthly_note:
        for r in range(11, 16):
            for c in range(1, 9):
                v = ws.cell(row=r, column=c).value
                if isinstance(v, str) and v.strip().lower().startswith("notas"):
                    _write_to_cell_safe(ws, r + 1, c, monthly_note)
                    return


def _write_to_cell_safe(ws: Worksheet, row: int, col: int, value: str) -> None:
    """Asigna un valor a una celda. Si la celda destino está dentro de un rango
    mergeado, escribe en el anchor (primera celda del merge) — `MergedCell.value`
    es read-only y openpyxl lanza AttributeError si intentás escribir directo.
    """
    target = ws.cell(row=row, column=col)
    coord = target.coordinate
    for merged_range in list(ws.merged_cells.ranges):
        if coord in merged_range:
            anchor = ws.cell(row=merged_range.min_row, column=merged_range.min_col)
            anchor.value = value
            return
    target.value = value


# ====================== Patch del ZIP para preservar drawings ======================

_RELS_NS = 'xmlns="http://schemas.openxmlformats.org/package/2006/relationships"'
_DRAWING_REL_TYPE = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/drawing"
)
_DRAWING_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.drawing+xml"


def _inject_drawings_from_template(generated_bytes: bytes, template_path: Path) -> bytes:
    """Toma el .xlsm generado por openpyxl (que pierde los drawings con los botones
    de macros) y reinyecta los drawings + media + relaciones desde el template original.

    No toca las macros (`vbaProject.bin`) — esas openpyxl ya las preservó con
    `keep_vba=True`.
    """
    with zipfile.ZipFile(template_path, "r") as tpl_zip:
        tpl_names = set(tpl_zip.namelist())

        # Mapeo: sheet_index → drawing filename (ej. 1 → 'drawing1.xml')
        sheet_to_drawing: dict[int, str] = {}
        for name in tpl_names:
            m = re.match(r"xl/worksheets/_rels/sheet(\d+)\.xml\.rels$", name)
            if not m:
                continue
            sheet_idx = int(m.group(1))
            rels_xml = tpl_zip.read(name).decode("utf-8")
            mm = re.search(
                r'Type="[^"]*relationships/drawing"\s+Target="\.\./drawings/(drawing\d+\.xml)"',
                rels_xml,
            )
            if mm:
                sheet_to_drawing[sheet_idx] = mm.group(1)

        # Archivos a copiar tal cual desde el template (lo que openpyxl no genera)
        files_to_copy = sorted(
            n for n in tpl_names
            if (
                n.startswith("xl/drawings/")
                or n.startswith("xl/media/")
                or n.startswith("xl/printerSettings/")
                or n.startswith("customXml/")
            )
        )
        copy_bytes = {n: tpl_zip.read(n) for n in files_to_copy}

        original_content_types = tpl_zip.read("[Content_Types].xml").decode("utf-8")

    # Reabrir el archivo generado y crear nuevo zip con los archivos patcheados
    src_buf = io.BytesIO(generated_bytes)
    dest_buf = io.BytesIO()

    with zipfile.ZipFile(src_buf, "r") as src_zip:
        with zipfile.ZipFile(dest_buf, "w", zipfile.ZIP_DEFLATED) as dest_zip:
            src_names = set(src_zip.namelist())

            for name in src_zip.namelist():
                data = src_zip.read(name)

                # Patchear sheet*.xml.rels: agregar rel del drawing
                m = re.match(r"xl/worksheets/_rels/sheet(\d+)\.xml\.rels$", name)
                if m:
                    sheet_idx = int(m.group(1))
                    drawing_name = sheet_to_drawing.get(sheet_idx)
                    if drawing_name:
                        data, drawing_rid = _add_drawing_rel(data, drawing_name)
                        # también patchear el sheet.xml correspondiente
                        sheet_name = f"xl/worksheets/sheet{sheet_idx}.xml"
                        if sheet_name in src_names:
                            sheet_data = src_zip.read(sheet_name)
                            sheet_data = _add_drawing_ref(sheet_data, drawing_rid)
                            dest_zip.writestr(sheet_name, sheet_data)

                # Patchear [Content_Types].xml
                if name == "[Content_Types].xml":
                    data = _merge_content_types(data, original_content_types)

                # Saltear si ya escribimos el sheet.xml arriba
                if re.match(r"xl/worksheets/sheet\d+\.xml$", name):
                    # ya escrito en el bloque de rels (si tenía drawing)
                    sheet_idx_match = re.match(r"xl/worksheets/sheet(\d+)\.xml$", name)
                    if sheet_idx_match and int(sheet_idx_match.group(1)) in sheet_to_drawing:
                        continue
                dest_zip.writestr(name, data)

            # Agregar archivos del template que faltan en el generado
            for n, content in copy_bytes.items():
                if n not in src_names:
                    dest_zip.writestr(n, content)

    return dest_buf.getvalue()


def _add_drawing_rel(rels_xml: bytes, drawing_filename: str) -> bytes:
    """Inserta una Relationship al drawing dentro de los Relationships existentes."""
    text = rels_xml.decode("utf-8")
    # Buscar máximo rId actual y +1
    existing_ids = [int(x) for x in re.findall(r'Id="rId(\d+)"', text)]
    next_id = (max(existing_ids) if existing_ids else 0) + 1
    new_rel = (
        f'<Relationship Type="{_DRAWING_REL_TYPE}" '
        f'Target="../drawings/{drawing_filename}" '
        f'Id="rId{next_id}"/>'
    )
    text = text.replace("</Relationships>", new_rel + "</Relationships>")
    return text.encode("utf-8")


def _add_drawing_ref(sheet_xml: bytes, drawing_rid: str) -> bytes:
    """Inserta <drawing r:id="rIdNN"/> en sheet.xml usando el rId que viene
    de la rels (que reemplazamos por la del template)."""
    text = sheet_xml.decode("utf-8")
    if "<drawing " in text or "<drawing/>" in text:
        return sheet_xml

    drawing_element = (
        f'<drawing xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        f'r:id="{drawing_rid}"/>'
    )

    # Insertar antes de tableParts si existe, sino antes de </worksheet>
    if "<tableParts" in text:
        text = text.replace("<tableParts", drawing_element + "<tableParts", 1)
    elif "</worksheet>" in text:
        text = text.replace("</worksheet>", drawing_element + "</worksheet>", 1)
    else:
        return sheet_xml
    return text.encode("utf-8")


def _add_drawing_rel(rels_xml: bytes, drawing_filename: str) -> tuple[bytes, str]:
    """Inserta una Relationship al drawing dentro de los Relationships existentes.
    Devuelve (nuevo_xml, rId_asignado).
    """
    text = rels_xml.decode("utf-8")
    existing_ids = [int(x) for x in re.findall(r'Id="rId(\d+)"', text)]
    next_id = (max(existing_ids) if existing_ids else 0) + 1
    rid = f"rId{next_id}"
    new_rel = (
        f'<Relationship Type="{_DRAWING_REL_TYPE}" '
        f'Target="../drawings/{drawing_filename}" '
        f'Id="{rid}"/>'
    )
    text = text.replace("</Relationships>", new_rel + "</Relationships>")
    return text.encode("utf-8"), rid


def _merge_content_types(generated_ct: bytes, template_ct: str) -> bytes:
    """Asegura que [Content_Types].xml tenga overrides para todos los archivos
    que copiamos del template (drawings, printerSettings, customXml).
    """
    text = generated_ct.decode("utf-8")
    # Captura overrides de drawings, printerSettings, customXml, vmlDrawing
    pattern = (
        r'<Override[^>]*PartName="'
        r'(?:/xl/drawings/|/xl/printerSettings/|/customXml/)'
        r'[^"]+"[^>]*/>'
    )
    needed = re.findall(pattern, template_ct)
    if not needed:
        return generated_ct
    for ov in needed:
        m = re.search(r'PartName="([^"]+)"', ov)
        if m and m.group(1) in text:
            continue
        text = text.replace("</Types>", ov + "</Types>")
    return text.encode("utf-8")
