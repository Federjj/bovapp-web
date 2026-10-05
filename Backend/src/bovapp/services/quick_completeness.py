"""Verificación de completitud del asistente por VOZ (quick_mode).

Bug real (2026-09-27): "Apúntame 500 soles de combustible para el P2R y 62 soles
de peajes" → el modelo de voz (gpt-5-mini, reasoning "minimal") emitió UNA sola
`register_expense` (S/ 500) y el corto-circuito del agente confirmó en la ronda
0. El S/ 62 se perdió en silencio: no hubo card, ni error, ni aviso.

Este módulo detecta los montos que el usuario DIJO y los compara con los que
se registraron, para que el agente pueda hacer UNA ronda de recuperación o, si
igual falta algo, avisarlo en vez de perderlo callado.

Es PURO (solo stdlib) para poder testearlo sin base de datos.

Filosofía: CONSERVADOR.
  - Un falso negativo (no detectar un monto) = mismo comportamiento de siempre.
  - Un falso positivo = una ronda extra al LLM (con tool_choice="auto" y una
    instrucción que le dice que NO registre correcciones, repeticiones, precios
    por unidad ni totales) y, como mucho, una card extra VISIBLE que el usuario
    puede borrar. Nunca se guarda nada sin que toque "Listo".
Por eso solo contamos números con contexto de DINERO FUERTE:
  - "S/ 62" (prefijo de soles),
  - "62 soles" / "62 lucas",
  - "62 de peajes" / "62 en combustible" (número + rubro conocido),
y descartamos patrones conocidos que no son un gasto nuevo (fechas, placas,
alias como P2R, cantidades, precios por unidad, totales, céntimos, "%").
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from itertools import combinations
from typing import Any, Iterable

# ─────────────────────────── Normalización ───────────────────────────

# Mapeo 1:1 (misma longitud) para quitar tildes sin desalinear índices.
_ACCENTS = str.maketrans("áéíóúüÁÉÍÓÚÜ", "aeiouuAEIOUU")


def _normalize(text: str) -> str:
    s = (text or "").translate(_ACCENTS).lower()
    # "S/62", "S/.62", "s / 62" → "s/ 62" (espacio para que el número no quede
    # pegado a la barra y lo descarte el lookbehind).
    s = re.sub(r"\bs\s*/\s*\.?\s*(?=\d)", "s/ ", s)
    return s


# Rubros de gasto/ingreso que, pegados a un número con "de/en/para", indican
# que ese número ES un monto ("62 de peajes"). Sin tildes, en singular; el
# plural se resuelve en `_is_rubro`. Deliberadamente NO incluye meses (fechas:
# "5 de agosto") ni palabras de cantidad/unidad.
_RUBROS = frozenset({
    # combustible
    "combustible", "petroleo", "diesel", "gasolina", "grifo", "gas", "glp",
    # vía / estacionamiento
    "peaje", "cochera", "estacionamiento", "parqueo", "garaje",
    # mantenimiento y repuestos
    "lavado", "llanta", "neumatico", "repuesto", "perno", "filtro", "aceite",
    "lubricante", "bateria", "freno", "pastilla", "foco", "luz", "faro",
    "mantenimiento", "reparacion", "taller", "mecanico", "soldadura", "pintura",
    "engrase", "alineamiento", "balanceo", "vulcanizado", "campana", "embrague",
    "manguera", "correa", "radiador", "motor", "caja", "suspension",
    # documentos / trámites
    "soat", "seguro", "revision", "tecnica", "papeleta", "multa", "tramite",
    "licencia", "permiso", "impuesto", "tributo", "placa",
    # personal
    "sueldo", "adelanto", "pago", "chofer", "cobrador", "ayudante", "jornal",
    "viatico", "bono", "contador", "honorario",
    # comida / pasajes / varios
    "comida", "almuerzo", "desayuno", "cena", "menu", "pasaje", "hospedaje",
    "hotel", "alquiler", "cuota", "recarga", "internet", "telefono", "agua",
    # ingresos
    "ruta", "viaje", "flete", "encomienda", "carrera", "servicio", "contrato",
    "ingreso", "alquiler",
})


def _is_rubro(word: str) -> bool:
    w = word.strip().lower()
    if w in _RUBROS:
        return True
    if w.endswith("es") and w[:-2] in _RUBROS:
        return True
    if w.endswith("s") and w[:-1] in _RUBROS:
        return True
    return False


# ──────────────────────────── Números ────────────────────────────

_NUM = r"\d+(?:[.,]\d+)*"
# Un monto: "2 mil 500", "3 mil", "mil 500" o un número suelto. El número NO
# puede estar pegado a letras, "/", "-", "." ni "," (descarta P2R, P2R-732,
# 27/09, placas, decimales ya consumidos).
_AMOUNT_RE = re.compile(
    rf"(?<![\w/\-.,])"
    rf"(?:(?P<ma>{_NUM})\s+mil(?:\s+(?P<mb>{_NUM}))?"
    rf"|mil\s+(?P<mc>{_NUM})"
    rf"|(?P<n>{_NUM}))"
    rf"(?![\w/\-]|[.,]\d)"
)


def _parse_number(raw: str) -> Decimal | None:
    s = raw.strip()
    if not s:
        return None
    # "1.500" / "1,500" / "1.250.000" → separadores de miles (grupos de 3).
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", s):
        s = re.sub(r"[.,]", "", s)
    # "45.50" / "45,5" → decimal.
    elif re.fullmatch(r"\d+[.,]\d{1,2}", s):
        s = s.replace(",", ".")
    elif not re.fullmatch(r"\d+", s):
        return None
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def _match_value(m: re.Match[str]) -> Decimal | None:
    if m.group("ma") is not None:
        a = _parse_number(m.group("ma"))
        b = _parse_number(m.group("mb")) if m.group("mb") else Decimal(0)
        if a is None or b is None:
            return None
        return a * 1000 + b
    if m.group("mc") is not None:
        c = _parse_number(m.group("mc"))
        return None if c is None else Decimal(1000) + c
    return _parse_number(m.group("n"))


# ─────────────────────────── Contextos ───────────────────────────

_MONEY_WORD_RE = re.compile(r"\s*(?:nuevos\s+)?(?:soles|sol|lucas|luquitas)\b")
_RUBRO_RE = re.compile(
    r"\s*(?:de|en|para|del|por\s+concepto\s+de)\s+"
    r"(?:(?:la|el|los|las|un|una|unos|unas|su|sus)\s+)?"
    r"(?P<noun>[a-zñ]+)"
)
# Después del monto: precio POR UNIDAD ("15 soles el galón", "300 cada una").
_UNIT_PRICE_AFTER_RE = re.compile(
    r"\s*(?:(?:el|la|por|x)\s+(?:galon|litro|kilo|unidad|pieza|metro|hora|noche|dia|balon|caja)"
    r"|cada\s+(?:uno|una|galon|litro|unidad|dia|noche)|c/u\b)"
)
# Antes del monto: "el galón estaba a 15 soles", "el litro a 4".
_UNIT_PRICE_BEFORE_RE = re.compile(
    r"\b(?:galon|galones|litro|litros|kilo|kilos|unidad|unidades)\b[^\d]{0,24}\ba\s*$"
)
_TOTAL_AFTER_RE = re.compile(r"\s*(?:en\s+)?total\b")
_TOTAL_BEFORE_RE = re.compile(r"\b(?:en\s+)?total(?:\s+de)?\s*(?:s/\s*)?$")
_CENTS_AFTER_RE = re.compile(r"\s*(?:centimos?|centavos?)\b")
_PERCENT_AFTER_RE = re.compile(r"\s*(?:%|por\s*ciento)")
_CON_BEFORE_RE = re.compile(r"\bcon\s*$")
# "12 soles 50 de peaje" = S/ 12.50 (forma muy peruana de decir los céntimos):
# un número chico justo después de la palabra "soles" y SIN dinero propio.
_MONEY_WORD_BEFORE_RE = re.compile(r"\b(?:soles|sol|lucas|luquitas)\s*$")

# Autocorrecciones / dudas → NO verificamos (comportamiento de siempre). Es
# seguro que la lista sea amplia: un falso "sí hay corrección" solo apaga la
# verificación, nunca inventa nada.
_SELF_CORRECTION_RE = re.compile(
    r"\bno\s*,|\bno\s+(?:eran|era|es|son|fue|fueron|serian|seria)\b"
    r"|\bperdon|\bperdona\b|\bmejor\s+dicho\b|\bdigo\b|\bo\s+sea\b"
    r"|\bah\s+no\b|\ben\s+vez\s+de\b|\ben\s+lugar\s+de\b|\bcorrij"
    r"|\bme\s+equivoque\b|\bborra\b|\belimina\b|\bquita\b"
    # Correcciones peruanas comunes: "más bien 60", "me confundí", "mejor pon
    # 60", "cámbialo a 60", "error, era 60".
    r"|\bmas\s+bien\b|\bme\s+confund|\bmejor\s+(?:pon|anota|apunta|es|son|era|fue)\b"
    r"|\bcambia(?:lo|la)?\s+a\b|\berror\b"
)
_ATTACHMENT_MARKERS = ("[adjunto", "[factura", "file_id", "invoice_id")


@dataclass(frozen=True, slots=True)
class MoneyMention:
    value: Decimal
    snippet: str          # fragmento normalizado alrededor del monto (para el aviso)
    itemized: bool        # tiene rubro ("62 de peajes") vs. solo dinero ("62 soles")
    start: int


def should_skip_check(text: str) -> bool:
    """True si NO conviene verificar completitud en este comando."""
    norm = _normalize(text)
    if any(m in norm for m in _ATTACHMENT_MARKERS):
        return True
    return bool(_SELF_CORRECTION_RE.search(norm))


def extract_money_mentions(text: str) -> list[MoneyMention]:
    """Montos que el usuario dijo con contexto de dinero FUERTE, en orden."""
    norm = _normalize(text)
    found: list[MoneyMention] = []
    for m in _AMOUNT_RE.finditer(norm):
        value = _match_value(m)
        if value is None or value <= 0:
            continue
        start, end = m.span()
        before = norm[max(0, start - 40):start]
        after = norm[end:end + 60]

        prefix_money = before.rstrip().endswith("s/")
        money_word = _MONEY_WORD_RE.match(after)
        after_money = after[money_word.end():] if money_word else after
        rubro = _RUBRO_RE.match(after_money)
        itemized = bool(rubro and _is_rubro(rubro.group("noun")))
        strong = itemized or prefix_money or bool(money_word)
        if not strong:
            continue

        # Exclusiones: no son un gasto/ingreso nuevo.
        if _UNIT_PRICE_AFTER_RE.match(after_money) or _UNIT_PRICE_BEFORE_RE.search(before):
            continue
        if _TOTAL_AFTER_RE.match(after_money) or _TOTAL_BEFORE_RE.search(before):
            continue
        if _CENTS_AFTER_RE.match(after) or _PERCENT_AFTER_RE.match(after):
            continue
        if _CON_BEFORE_RE.search(before) and value <= 99:
            continue  # "62 con 50" → el 50 son céntimos
        if (
            value <= 99
            and not money_word
            and not prefix_money
            and _MONEY_WORD_BEFORE_RE.search(before)
        ):
            # "12 soles 50 de peaje" → el 50 son los céntimos de S/ 12.50. Si
            # el número trae su propio "soles" ("100 soles 30 soles de peaje"),
            # sí son dos montos y no entra acá.
            continue

        snippet_end = end + (money_word.end() if money_word else 0)
        if rubro and itemized:
            snippet_end = end + (money_word.end() if money_word else 0) + rubro.end()
        snippet = norm[max(0, start - (3 if prefix_money else 0)):snippet_end].strip()
        found.append(MoneyMention(value=value, snippet=snippet, itemized=itemized, start=start))

    return _collapse_restatements(found)


def _collapse_restatements(mentions: list[MoneyMention]) -> list[MoneyMention]:
    """Quita repeticiones disfluentes: "50 soles, sí, 50 soles de combustible"
    o "30 soles, 30 soles" → cuenta UNA vez. Solo colapsa cuando la primera
    mención es "solo dinero" (sin rubro) y la siguiente tiene el MISMO valor y
    está cerca. "10 de cochera y 10 de cochera" (ambas con rubro) se respeta:
    son dos ítems."""
    out: list[MoneyMention] = []
    for i, cur in enumerate(mentions):
        nxt = mentions[i + 1] if i + 1 < len(mentions) else None
        if (
            nxt is not None
            and not cur.itemized
            and nxt.value == cur.value
            and nxt.start - cur.start <= 45
        ):
            continue
        out.append(cur)
    return out


# ─────────────────────────── Cobertura ───────────────────────────

def _dec(x: Any) -> Decimal | None:
    if x is None:
        return None
    try:
        return Decimal(str(x))
    except (InvalidOperation, ValueError):
        return None


def covered_values(records: Iterable[tuple[str, dict[str, Any]]]) -> list[tuple[Decimal, bool]]:
    """Montos que YA quedaron cubiertos por previews OK: (valor, es_parte).

    - register_expense / register_extra_income → `monto` (y, en gastos
      compartidos, cada `monto_parte` como parte).
    - change_tarifa → `nueva_tarifa`.
    - mark_day NO cuenta: su `monto` es la tarifa del día, no algo que el
      usuario haya dicho, y podría tapar un gasto perdido del mismo valor.
    """
    out: list[tuple[Decimal, bool]] = []
    for name, res in records:
        if not isinstance(res, dict) or "error" in res or not res.get("preview"):
            continue
        if name in ("register_expense", "register_extra_income"):
            v = _dec(res.get("monto"))
            if v is not None:
                out.append((v, False))
            for part in res.get("buses") or []:
                p = _dec(part.get("monto_parte")) if isinstance(part, dict) else None
                if p is not None:
                    out.append((p, True))
        elif name == "change_tarifa":
            v = _dec(res.get("nueva_tarifa"))
            if v is not None:
                out.append((v, False))
    return out


def drop_fare_mentions(
    mentions: list[MoneyMention], records: Iterable[tuple[str, dict[str, Any]]]
) -> list[MoneyMention]:
    """La tarifa de un día marcado como TRABAJADO cubre UNA mención de "solo
    dinero" del mismo valor ("el P2R trabajó hoy a 350 soles" + mark_day con
    tarifa 350). Sin esto, ese 350 se veía como un monto sin registrar y la
    ronda de recuperación podía crear un "ingreso extra" duplicado.

    Solo cubre menciones SIN rubro: "530 de combustible" nunca se da por
    cubierto por una tarifa de 530 (sigue siendo un gasto que falta).
    """
    out = list(mentions)
    for name, res in records:
        if name != "mark_day" or not isinstance(res, dict):
            continue
        if "error" in res or not res.get("preview") or not res.get("trabajado"):
            continue
        fare = _dec(res.get("monto"))
        if fare is None:
            continue
        idx = next(
            (i for i, m in enumerate(out) if not m.itemized and _covers(m.value, fare)),
            None,
        )
        if idx is not None:
            out.pop(idx)
    return out


def _covers(mention: Decimal, covered: Decimal) -> bool:
    if abs(mention - covered) < Decimal("0.01"):
        return True
    # "62" dicho vs. S/ 62.50 registrado ("62 con 50").
    return mention == mention.to_integral_value() and mention <= covered < mention + 1


def missing_mentions(
    mentions: list[MoneyMention], covered: list[tuple[Decimal, bool]]
) -> list[MoneyMention]:
    """Diferencia de MULTICONJUNTOS: cada monto registrado cubre UNA mención.
    "10 de cochera y 10 de cochera" necesita DOS registros de 10. Primero se
    usan los montos totales; las partes de un gasto compartido, después."""
    pool = sorted(range(len(covered)), key=lambda i: covered[i][1])  # totales primero
    used: set[int] = set()
    missing: list[MoneyMention] = []
    for m in mentions:
        hit = next(
            (i for i in pool if i not in used and _covers(m.value, covered[i][0])),
            None,
        )
        if hit is None:
            missing.append(m)
        else:
            used.add(hit)
    if not missing:
        return missing
    unused = [covered[i][0] for i in pool if i not in used and not covered[i][1]]
    return _drop_arithmetic_matches(missing, mentions, unused)


def _drop_arithmetic_matches(
    missing: list[MoneyMention],
    mentions: list[MoneyMention],
    unused: list[Decimal],
) -> list[MoneyMention]:
    """Quita faltantes que en realidad YA están registrados vía aritmética,
    para no avisar de más ni crear duplicados en la ronda de recuperación:

    - TOTAL anunciado: "gasté 100 soles: 60 de combustible y 40 de peaje" →
      el 100 (sin rubro) es la suma de los otros montos dichos.
    - Montos fusionados: "200 de combustible y 10 de peaje" registrados
      como UN gasto de S/ 210 → los faltantes suman un registro sin usar.
    - Precio x cantidad: "2 llantas de 600 soles" registrado como S/ 1,200 →
      el 600 es un divisor exacto (x2..x20) de un registro que no cubrió nada.
    """
    out = list(missing)

    # 1) Total anunciado (solo menciones "solo dinero", sin rubro).
    for m in list(out):
        if m.itemized:
            continue
        others = [o.value for o in mentions if o is not m]
        if len(others) >= 2 and sum(others, Decimal("0")) == m.value:
            out.remove(m)

    # 2) Varios faltantes fusionados en un solo registro. Va ANTES del precio
    #    x cantidad: "60 de combustible y 30 de peaje" registrados como UN
    #    gasto de S/ 90 → si primero se probara 90 = 30 x 3, el 60 quedaría
    #    "faltando" y la recuperación lo duplicaría.
    free = list(unused)
    if 2 <= len(out) <= 8:
        for u in list(free):
            subset = _subset_summing_to(out, u)
            if subset:
                for m in subset:
                    out.remove(m)
                free.remove(u)
                if len(out) < 2:
                    break

    # 3) Precio unitario x cantidad.
    for m in list(out):
        hit = next(
            (
                u for u in free
                if u > m.value and u % m.value == 0 and 2 <= u / m.value <= 20
            ),
            None,
        )
        if hit is not None:
            out.remove(m)
            free.remove(hit)
    return out


def _subset_summing_to(
    items: list[MoneyMention], target: Decimal
) -> list[MoneyMention] | None:
    """Subconjunto (de 2+ elementos) cuyos montos suman `target`, o None."""
    for size in range(len(items), 1, -1):
        for combo in combinations(items, size):
            if sum((c.value for c in combo), Decimal("0")) == target:
                return list(combo)
    return None


def consume_mention(
    pending: list[MoneyMention], name: str, result: dict[str, Any]
) -> int | None:
    """Índice de la mención pendiente que cubre ESTE resultado (o None)."""
    vals = covered_values([(name, result)])
    for idx, m in enumerate(pending):
        if any(_covers(m.value, v) for v, _ in vals):
            return idx
    return None


def format_soles(value: Decimal) -> str:
    """S/ 62 · S/ 62.50 · S/ 1,500 (para el texto hablado/escrito)."""
    if value == value.to_integral_value():
        return f"S/ {int(value):,}"
    return f"S/ {value:,.2f}"
