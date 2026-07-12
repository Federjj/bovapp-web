"""Generador del informe anual en formato Excel (.xlsm) usando el template del dueño.

Carga `Backend/templates/reporte_template.xlsm`, lo clona por bus, e inyecta los
datos manteniendo intactas las fórmulas y macros existentes.

Cambios respecto al template original:
- B1 se cambia al año pedido (todo el calendario se recalcula por fórmulas).
- F1 se cambia con la placa del bus.
- N7 se actualiza con la tarifa MÁS COMÚN entre los días trabajados del mes
  (cuando hay varias tarifas, gana la usada más veces). Cuando el mes tiene
  tarifa uniforme, N7 sigue siendo esa única tarifa (sin cambio de comportamiento).
- Las celdas de CONTENIDO (filas pares: B4:H4, B6:H6, ... B14:C14) se pintan
  verde / rojo según trabajó / no trabajó, usando copia exacta de los fills de
  N8 (verde de referencia) y M6 (rojo de referencia) — así `ContarCeldasConColor`
  cuenta bien.
- Esas mismas celdas reciben las notas del día + ingresos extra + gastos.
- Las tablas FACTURAS (K15:L28) e INGRESOS EXTRA (N15:O28) se llenan, y al
  final reciben filas de AJUSTE para días con tarifa distinta a N7 — así
  el bruto auto-calculado N11 = (M5×N7) + N9 − L115 queda exacto sin tocar
  ninguna fórmula del template. Ej: si N7 = 500 y un día cobró 510, una
  fila "Ajuste tarifa (S/ 510 vs base S/ 500) +10" se inyecta en EXTRAS
  para que N9 absorba la diferencia.
- Las fórmulas existentes (M5, M6, N8, N9, N10, N11, L29, O29) NO se tocan.
"""
import calendar as cal
import io
import re
import zipfile
from collections import defaultdict
from copy import copy
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font
from openpyxl.worksheet.worksheet import Worksheet
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.models import (
    Bus,
    DailyRecord,
    Expense,
    ExpenseBus,
    ExtraIncome,
    MonthlyNote,
    MonthlyRate,
    Tarifa,
)


@dataclass(slots=True)
class _ExpenseRow:
    """Gasto unificado para el reporte: para gastos UN_BUS el monto es el entero,
    para gastos compartidos es la PARTE de este bus (monto_parte). Así el reporte
    refleja correctamente lo que le toca al bus."""

    fecha: date
    descripcion: str
    monto: Decimal

TEMPLATE_PATH = (
    Path(__file__).resolve().parent.parent.parent.parent / "templates" / "reporte_template.xlsm"
)

# Filas con números de día / con contenido (debajo). Cada par.
DATE_ROWS = (3, 5, 7, 9, 11, 13)
# La fila de contenido siempre es date_row + 1: (4, 6, 8, 10, 12, 14)

# Calendario tipo grilla 6x7 — columnas B..H (cols 2..8).
# Col B = Lunes (confirmado en el template, row 2 dice "LUNES" en B).
# Por eso usamos `date.weekday()` (Lunes=0, ..., Domingo=6) para calcular el
# offset del día 1 del mes en la primera fila.
CAL_FIRST_COL = 2   # B
CAL_LAST_COL = 8    # H
CAL_NCOLS = CAL_LAST_COL - CAL_FIRST_COL + 1  # 7

# Tabla FACTURAS y tabla INGRESOS EXTRA.
# El template fue expandido manualmente: insertamos 86 filas entre la 28 y la 29
# originales, así las dos tablas (K-L y N-O, que comparten filas) ahora aguantan
# hasta 100 entradas. La fórmula de total quedó en L115 / O115 con SUM(L15:L114).
FACTURAS_START_ROW = 15
FACTURAS_END_ROW = 114  # 100 filas: 15..114 (total en la fila 115)
EXTRAS_START_ROW = 15
EXTRAS_END_ROW = 114  # mismas filas que FACTURAS, en cols N-O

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


def _fmt_int(value: Decimal) -> str:
    """Formato corto para mostrar tarifas en las descripciones de ajuste:
    `510` (sin decimales) si es entero, sino `510.50`. Sin prefijo S/. """
    if value == value.to_integral_value():
        return f"{int(value):,}"
    return f"{value:,.2f}"


def _compute_month_tarifa_ajustes(
    year: int,
    month: int,
    records_by_date: dict[date, DailyRecord],
    tarifas: list[Tarifa],
    monthly_rate: Decimal | None = None,
) -> tuple[Decimal | None, list["_ExpenseRow"], list["_ExpenseRow"]]:
    """Para cada mes:
      - La 'tarifa base' del mes = `monthly_rate` si existe (valor
        explícito fijado por el user desde el banner del calendario),
        SINO la vigente al último día del mes como fallback. Esa va a
        N7 — es lo que el dueño ESPERA ver.
      - Para los días trabajados con tarifa distinta a esa base, genera
        filas de **AJUSTE**:
          * tarifa_dia > N7 → suma en EXTRAS.
          * tarifa_dia < N7 (ej. media jornada, override manual) → suma
            en GASTOS.
        Estas filas se inyectan al final de sus tablas respectivas. La
        suma de la tabla se actualiza automáticamente vía la fórmula del
        template, así N11 = (M5×N7) + N9 − L115 queda matemáticamente
        exacto sin tocar ninguna fórmula.

    Historia:
      1. Al principio: 'tarifa más frecuente' entre días trabajados.
         Rompía el mental model del user al cambiar la tarifa mid-mes.
      2. Segundo intento: 'vigente al fin del mes'. Mejor pero seguía
         siendo una heurística — si el user bajaba la tarifa al día 17,
         el N7 salía con la nueva más baja aunque él pensara "la tarifa
         del mes es la que tenía antes".
      3. Ahora: `monthly_rate` es un valor EXPLÍCITO fijado por el user
         desde el banner de tarifa del mes en el calendario. Si existe,
         gana. Si no (mes viejo sin backfill), cae al fallback.

    Returns:
        (n7_valor, extras_ajustes, gastos_ajustes)
    """
    last_day = cal.monthrange(year, month)[1]
    end_of_month = date(year, month, last_day)

    # 1) Base = MonthlyRate explícita del user, con fallback al vigente
    #    al fin del mes si no hay ninguna configurada.
    n7_valor: Decimal | None = monthly_rate
    if n7_valor is None:
        t_end = _tarifa_vigente(tarifas, end_of_month)
        if t_end is not None:
            n7_valor = t_end.valor
        else:
            for d in range(1, last_day + 1):
                t = _tarifa_vigente(tarifas, date(year, month, d))
                if t is not None:
                    n7_valor = t.valor
                    break

    if n7_valor is None:
        return (None, [], [])

    # 2) Recopilar tarifa por día trabajado — para detectar los días con
    #    valor distinto a la base y generar ajustes.
    day_tarifas: list[tuple[date, Decimal]] = []
    for d in range(1, last_day + 1):
        fecha = date(year, month, d)
        record = records_by_date.get(fecha)
        if record is None or not record.trabajado:
            continue
        valor: Decimal | None = None
        if record.tarifa_aplicada_id is not None:
            t = next(
                (tar for tar in tarifas if tar.id == record.tarifa_aplicada_id),
                None,
            )
            if t is not None:
                valor = t.valor
        if valor is None:
            t = _tarifa_vigente(tarifas, fecha)
            if t is not None:
                valor = t.valor
        if valor is not None:
            day_tarifas.append((fecha, valor))

    # 3) Ajustes: cada día con tarifa != base genera una fila.
    extras_ajustes: list[_ExpenseRow] = []
    gastos_ajustes: list[_ExpenseRow] = []
    for fecha, valor in day_tarifas:
        diff = valor - n7_valor
        if diff > 0:
            extras_ajustes.append(
                _ExpenseRow(
                    fecha=fecha,
                    descripcion=(
                        f"Ajuste tarifa "
                        f"(S/ {_fmt_int(valor)} vs base S/ {_fmt_int(n7_valor)})"
                    ),
                    monto=diff,
                )
            )
        elif diff < 0:
            gastos_ajustes.append(
                _ExpenseRow(
                    fecha=fecha,
                    descripcion=(
                        f"Ajuste tarifa "
                        f"(S/ {_fmt_int(valor)} vs base S/ {_fmt_int(n7_valor)})"
                    ),
                    monto=-diff,  # como gasto: monto positivo
                )
            )

    return n7_valor, extras_ajustes, gastos_ajustes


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

    # Tarifas oficiales del mes fijadas por el user. Ganan sobre el
    # fallback derivado de `tarifas`. Mapeamos por month → valor.
    monthly_rates_rows = list((await db.execute(
        select(MonthlyRate)
        .where(MonthlyRate.bus_id == bus_id)
        .where(MonthlyRate.year == year)
    )).scalars().all())
    monthly_rates_by_month: dict[int, Decimal] = {
        mr.month: mr.valor for mr in monthly_rates_rows
    }

    # Gastos UN_BUS de este bus (monto entero).
    un_bus_expenses = list((await db.execute(
        select(Expense)
        .where(Expense.bus_id == bus_id)
        .where(Expense.fecha >= desde)
        .where(Expense.fecha <= hasta)
        .order_by(Expense.fecha, Expense.id)
    )).scalars().all())

    # Gastos COMPARTIDOS que tocan a este bus (usamos la PARTE del bus, no el
    # monto total — así el reporte por bus refleja lo que efectivamente "le toca").
    shared_rows = (await db.execute(
        select(Expense, ExpenseBus.monto_parte)
        .join(ExpenseBus, ExpenseBus.expense_id == Expense.id)
        .where(ExpenseBus.bus_id == bus_id)
        .where(Expense.fecha >= desde)
        .where(Expense.fecha <= hasta)
        .order_by(Expense.fecha, Expense.id)
    )).all()

    expense_rows: list[_ExpenseRow] = [
        _ExpenseRow(e.fecha, e.descripcion, e.monto) for e in un_bus_expenses
    ]
    for e, parte in shared_rows:
        expense_rows.append(_ExpenseRow(e.fecha, e.descripcion, parte))
    expense_rows.sort(key=lambda r: r.fecha)

    expenses_by_date: dict[date, list[_ExpenseRow]] = defaultdict(list)
    for r in expense_rows:
        expenses_by_date[r.fecha].append(r)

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
            monthly_rate=monthly_rates_by_month.get(month),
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
    monthly_rate: Decimal | None,
    expenses_by_date: dict[date, list[_ExpenseRow]],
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
    # 3) Tarifa principal en N7 = la MÁS USADA entre los días trabajados del
    #    mes. Mantiene clean el "Precio de día de trabajo" cuando hay tarifa
    #    uniforme (caso 99%) y elige la modal cuando hay variación.
    #
    #    Los días con tarifa distinta a N7 generan filas de AJUSTE que se
    #    inyectan al FINAL de las tablas FACTURAS (si tarifa < N7) o
    #    INGRESOS EXTRA (si tarifa > N7). Como las fórmulas N9/L115 del
    #    template son SUM sobre el rango entero de cada tabla, el bruto
    #    auto-calculado N11 = (M5×N7) + N9 − L115 queda matemáticamente
    #    exacto sin tocar ni una fórmula del template.
    n7_valor, extras_ajustes, gastos_ajustes = _compute_month_tarifa_ajustes(
        year=year,
        month=month,
        records_by_date=records_by_date,
        tarifas=tarifas,
        monthly_rate=monthly_rate,
    )
    if n7_valor is not None:
        ws["N7"] = _money(n7_valor)

    # 4) Para cada celda de fecha en el calendario, identificar el día y pintar
    #    la celda de CONTENIDO (fila +1) verde/rojo + escribir notas/extras/gastos.
    #
    #    IMPORTANTE: NO leemos `date_cell.value` para saber qué día es. Las celdas
    #    tienen fórmulas (`=DATE(B1,1,1)` etc.) pero openpyxl solo tiene los valores
    #    CACHEADOS de la última vez que Excel calculó (típicamente el año con el
    #    que se guardó el template). Cuando cambiamos B1 a otro año, esos cacheados
    #    siguen mostrando el año original → para años distintos del cacheado, NINGUNA
    #    celda matcheaba la condición `v.year == year` y la hoja salía vacía.
    #
    #    El template usa una grilla Lunes-Domingo (col B = LUNES). Calculamos el
    #    día de cada celda directamente con aritmética del calendario, así funciona
    #    para CUALQUIER año independientemente del valor cacheado.
    weekday_of_first = date(year, month, 1).weekday()  # 0=Lunes ... 6=Domingo
    for grid_row_idx, date_row in enumerate(DATE_ROWS):
        content_row = date_row + 1
        for grid_col_idx in range(CAL_NCOLS):  # 0..6 = B..H
            col = CAL_FIRST_COL + grid_col_idx
            grid_pos = grid_row_idx * CAL_NCOLS + grid_col_idx  # 0..41
            day_value = grid_pos - weekday_of_first + 1
            if day_value < 1 or day_value > last_day:
                continue  # celda fuera del mes (spillover de mes anterior/siguiente)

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

    # 5) Llenar tabla FACTURAS (K15:L28) — 14 filas máx.
    #    Después de los gastos reales del mes, agregamos los ajustes de
    #    tarifa NEGATIVA (días que cobraron menos que N7) — así la SUM
    #    L115 = bruto sobrestimado − ajustes = bruto real.
    all_expenses = [
        e for d in range(1, last_day + 1) for e in expenses_by_date.get(date(year, month, d), [])
    ]
    all_expenses.extend(gastos_ajustes)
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

    # 6) Llenar tabla INGRESOS EXTRA (N15:O28) — 14 filas máx.
    #    Después de los ingresos extra reales, agregamos los ajustes de
    #    tarifa POSITIVA (días que cobraron más que N7) — así la SUM
    #    N9 = extras_reales + ajustes_positivos cuadra con el bruto real.
    all_extras = [
        ei for d in range(1, last_day + 1) for ei in extras_by_date.get(date(year, month, d), [])
    ]
    all_extras.extend(extras_ajustes)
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
    es read-only y openpyxl lanza AttributeError si intentas escribir directo.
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
#
# Problema que resuelve este patcher:
#   openpyxl preserva las relationships sheet→drawing y el <drawing r:id="..."/>
#   en cada sheet.xml, PERO al regenerar xl/drawings/drawing*.xml PIERDE los
#   shapes `<xdr:sp>` con macros asignadas (los botones rojo y verde con
#   macros [0]!Rojo y [0]!Verde). Solo conserva las imágenes (<xdr:pic>) con
#   sus macros — por eso el botón refrescar sobrevive pero los rojo/verde no.
#
#   Además, openpyxl duplica `xl/media/image1.png` 24 veces (una por drawing
#   referenciado) — desperdicio de espacio pero no rompe nada.
#
# Estrategia:
#   1. SOBRESCRIBIR los xl/drawings/drawing*.xml + sus rels con los del
#      template (que sí tienen los shapes rojo/verde con sus macros).
#   2. Mantener las rels que el template usa para el media (todos apuntan a
#      xl/media/image1.png).
#   3. Copiar xl/media/image1.png del template (es la única imagen real).
#      Dejamos las image2..image24 que generó openpyxl como "huérfanas" —
#      Excel las ignora si nadie las referencia, no rompen el archivo.
#   4. Asegurar el [Content_Types].xml tenga overrides para drawings y media.
#   5. NO modificar sheet.xml ni sheet.xml.rels — openpyxl ya los dejó bien
#      (la rel al drawing existe y <drawing> está en su lugar).

_DRAWING_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.drawing+xml"


def _inject_drawings_from_template(generated_bytes: bytes, template_path: Path) -> bytes:
    """Reemplaza los drawings + media del archivo generado por las versiones
    completas del template (con los shapes de macros Rojo/Verde intactos).
    """
    with zipfile.ZipFile(template_path, "r") as tpl_zip:
        tpl_names = set(tpl_zip.namelist())
        # Files del template que sobrescriben los del generado:
        #   - xl/drawings/drawing*.xml          (preservan shapes con macros)
        #   - xl/drawings/_rels/*.xml.rels       (apuntan a la imagen correcta)
        #   - xl/media/image*.png                (el ícono del refresh)
        # Files que solo copiamos si NO existen en el generado:
        #   - xl/printerSettings/*.bin
        #   - customXml/*
        files_to_overwrite = sorted(
            n for n in tpl_names
            if n.startswith("xl/drawings/") or n.startswith("xl/media/")
        )
        files_to_add_if_missing = sorted(
            n for n in tpl_names
            if n.startswith("xl/printerSettings/") or n.startswith("customXml/")
        )
        overwrite_bytes = {n: tpl_zip.read(n) for n in files_to_overwrite}
        add_bytes = {n: tpl_zip.read(n) for n in files_to_add_if_missing}
        original_content_types = tpl_zip.read("[Content_Types].xml").decode("utf-8")

    src_buf = io.BytesIO(generated_bytes)
    dest_buf = io.BytesIO()

    with zipfile.ZipFile(src_buf, "r") as src_zip:
        src_names = set(src_zip.namelist())

        with zipfile.ZipFile(dest_buf, "w", zipfile.ZIP_DEFLATED) as dest_zip:
            for name in src_zip.namelist():
                # Skip de archivos que vamos a sobrescribir desde el template
                if name in overwrite_bytes:
                    continue
                # Skip de las imágenes huérfanas que openpyxl duplicó (image2..imageN)
                # — el template solo tiene image1.png, las demás no se referencian.
                if re.match(r"xl/media/image\d+\.png$", name) and name != "xl/media/image1.png":
                    continue

                data = src_zip.read(name)
                if name == "[Content_Types].xml":
                    data = _merge_content_types(data, original_content_types)
                dest_zip.writestr(name, data)

            # Escribir las versiones del template (drawings + media)
            for n, content in overwrite_bytes.items():
                dest_zip.writestr(n, content)

            # Agregar archivos del template que faltan en el generado
            for n, content in add_bytes.items():
                if n not in src_names:
                    dest_zip.writestr(n, content)

    return dest_buf.getvalue()


def _merge_content_types(generated_ct: bytes, template_ct: str) -> bytes:
    """Asegura que [Content_Types].xml tenga overrides para drawings, media,
    printerSettings y customXml que copiamos del template."""
    text = generated_ct.decode("utf-8")
    pattern = (
        r'<Override[^>]*PartName="'
        r'(?:/xl/drawings/|/xl/media/|/xl/printerSettings/|/customXml/)'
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
