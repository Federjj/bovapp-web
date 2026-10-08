"""JSON schemas de las tools que DeepSeek puede llamar.

Formato OpenAI function calling (también soportado por DeepSeek). Las descripciones
están escritas pensando en que un LLM las lea y decida cuál usar.

La implementación de cada tool (la función Python que la ejecuta) vive en
`services/tool_executor.py` y se construye en mini-fase 1b.
"""

EXPENSE_CATEGORIES = [
    "llantas",
    "combustible",
    "sueldo",
    "adelanto_sueldo",
    "mantenimiento",
    "repuestos",
    "soat_seguro",
    "peaje",
    "otro",
]


TOOLS: list[dict] = [
    # ─────────── Lectura ───────────
    {
        "type": "function",
        "function": {
            "name": "list_buses",
            "description": (
                "Lista todos los buses de la flota con su id (numérico, único, "
                "ej. 5 o 12 — NO es el count), alias (forma corta como 'k1r', "
                "'p2r') y placa completa. Llama a esto al inicio de una "
                "conversación o cuando el usuario menciona un bus para resolver el id. "
                "OJO: el campo `count` del response es solo cuántos buses tiene; "
                "el id de cada bus está dentro de cada elemento del array `buses`."
            ),
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_calendar",
            "description": (
                "Devuelve el resumen del calendario mensual de un bus específico: "
                "días trabajados / no trabajados / sin registro, gastos del mes, "
                "ingresos extra del mes, ganancia bruta/líquida, notas del mes, "
                "y un array `days` con la tarifa REAL aplicada por cada día. "
                "Usa esto cuando el usuario pregunte por un mes específico de un bus. "
                "Identifica el bus con `bus_id` (entero REAL del response de list_buses) "
                "O con `bus_alias` (string como 'k1r' — más seguro si dudas del id).\n\n"
                "IMPORTANTE — tarifa por día vs tarifa del mes:\n"
                "• `tarifa_mes_vigente` = la tarifa oficial del mes fijada por el "
                "user (aplica al mes entero como base).\n"
                "• `days[i].tarifa_valor` = la tarifa que REALMENTE se aplicó ese "
                "día, incluyendo overrides (ej. media jornada, día especial).\n"
                "• Si el user pregunta por la tarifa de UN DÍA específico (ej. "
                "'¿cuál fue la tarifa de hoy?', '¿cuánto cobré el 12?'), busca "
                "el día en `days` y responde con `days[i].tarifa_valor`. "
                "NO uses `tarifa_mes_vigente` para preguntas de días específicos "
                "porque puede ser distinta si ese día tuvo override."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "bus_id": {
                        "type": "integer",
                        "description": (
                            "ID numérico real del bus tomado del response de list_buses "
                            "(NO el `count`). Si dudas, usa `bus_alias` en su lugar."
                        ),
                    },
                    "bus_alias": {
                        "type": "string",
                        "description": (
                            "Alias corto del bus tipo 'k1r', 'p2r', 'g5s'. "
                            "Úsalo si no estás 100% seguro del bus_id."
                        ),
                    },
                    "year": {"type": "integer", "minimum": 2000, "maximum": 2100},
                    "month": {"type": "integer", "minimum": 1, "maximum": 12},
                },
                "required": ["year", "month"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_dashboard",
            "description": (
                "Devuelve totales agregados de los buses para un rango de fechas: "
                "ganancia bruta, gastos, ganancia líquida, días trabajados, ranking "
                "(qué bus rinde más/menos), breakdown de gastos por categoría. "
                "Usa esto para preguntas comparativas tipo '¿cuánto gané este mes?' "
                "o '¿qué bus es más rentable?'."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "desde": {"type": "string", "format": "date", "description": "YYYY-MM-DD"},
                    "hasta": {"type": "string", "format": "date", "description": "YYYY-MM-DD"},
                    "bus_ids": {
                        "type": "array",
                        "items": {"type": "integer"},
                        "description": "Filtro opcional. Si omites, incluye todos los buses.",
                    },
                },
                "required": ["desde", "hasta"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_projection",
            "description": (
                "Devuelve la proyección de ingresos/gastos para los próximos N meses, "
                "basada en el promedio de los últimos `lookback` meses. Usa esto cuando "
                "el usuario pregunte '¿cuánto voy a ganar el próximo mes?' o similares."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "months_ahead": {"type": "integer", "minimum": 1, "maximum": 24, "default": 3},
                    "lookback": {"type": "integer", "minimum": 1, "maximum": 24, "default": 6},
                    "bus_ids": {"type": "array", "items": {"type": "integer"}},
                },
                "required": [],
            },
        },
    },
    # ─────────── Escritura: gastos / ingresos / días ───────────
    {
        "type": "function",
        "function": {
            "name": "register_expense",
            "description": (
                "Registra un gasto. Categoría detectada automáticamente o sugerida por "
                "ti según la descripción ('llantas 400' → categoría=llantas, monto=400). "
                "Usa `scope` para decidir a quién pertenece:\n"
                "  - `un_bus`: gasto de UN bus específico (pasa bus_id o bus_alias).\n"
                "  - `varios_buses`: factura compartida entre algunos buses (pasa "
                "`bus_shares` con los buses; si no pasas `monto_parte` en cada item, "
                "se reparte equitativo).\n"
                "  - `todos_los_buses`: compartida entre TODA la flota (puedes omitir "
                "`bus_shares` y se reparte equitativo entre todos los buses).\n"
                "  - `extracurricular`: gasto del negocio SIN bus (administrativo, "
                "trámites, contador). No suma a la rentabilidad de ningún bus.\n"
                "Si no pasas `scope`, se infiere: hay bus → un_bus, hay bus_shares → "
                "varios_buses, no hay nada → extracurricular."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "scope": {
                        "type": "string",
                        "enum": ["un_bus", "varios_buses", "todos_los_buses", "extracurricular"],
                        "description": "Alcance del gasto. Opcional; se infiere si no se pasa.",
                    },
                    "bus_id": {
                        "type": ["integer", "null"],
                        "description": "Solo para scope=un_bus.",
                    },
                    "bus_alias": {"type": "string", "description": "Alternativa al bus_id (solo un_bus)."},
                    "bus_shares": {
                        "type": "array",
                        "description": (
                            "Para gastos compartidos (varios_buses / todos_los_buses). "
                            "Cada item es {bus_id o bus_alias, monto_parte opcional}. "
                            "Si los items NO traen monto_parte (o lo omites en todos), "
                            "se reparte equitativo entre los buses listados."
                        ),
                        "items": {
                            "type": "object",
                            "properties": {
                                "bus_id": {"type": "integer"},
                                "bus_alias": {"type": "string"},
                                "monto_parte": {"type": "number", "exclusiveMinimum": 0},
                            },
                        },
                    },
                    "fecha": {"type": "string", "format": "date"},
                    "descripcion": {"type": "string"},
                    "monto": {
                        "type": "number",
                        "exclusiveMinimum": 0,
                        "description": "Monto TOTAL de la factura/gasto (no la parte de un bus).",
                    },
                    "categoria": {"type": "string", "enum": EXPENSE_CATEGORIES},
                },
                "required": ["fecha", "descripcion", "monto", "categoria"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "register_extra_income",
            "description": (
                "Registra un ingreso extra de un bus (NO la tarifa regular del día). "
                "Ej: 'ruta extra a Zona Norte S/ 90' o cualquier ingreso adicional. Bus es "
                "obligatorio: si el usuario no lo dice, pregúntale antes de llamar. "
                "Identifica el bus con `bus_id` (entero real) o `bus_alias` (string)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "bus_id": {"type": "integer"},
                    "bus_alias": {"type": "string", "description": "Alternativa al bus_id."},
                    "fecha": {"type": "string", "format": "date"},
                    "descripcion": {"type": "string"},
                    "monto": {"type": "number", "exclusiveMinimum": 0},
                },
                "required": ["fecha", "descripcion", "monto"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "mark_day",
            "description": (
                "Marca un día como trabajado o no trabajado para un bus. Si el día ya "
                "tiene registro, lo actualiza. Si no, lo crea con la tarifa vigente. "
                "Identifica el bus con `bus_id` (entero real) o `bus_alias` (string)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "bus_id": {"type": "integer"},
                    "bus_alias": {"type": "string"},
                    "fecha": {"type": "string", "format": "date"},
                    "trabajado": {"type": "boolean"},
                },
                "required": ["fecha", "trabajado"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_day_note",
            "description": (
                "Agrega o reemplaza la nota libre de un día específico del bus "
                "(ej: 'día libre del operador', 'falla mecánica'). Requiere que el día "
                "ya tenga registro (mark_day primero si no existe). "
                "Identifica el bus con `bus_id` o `bus_alias`."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "bus_id": {"type": "integer"},
                    "bus_alias": {"type": "string"},
                    "fecha": {"type": "string", "format": "date"},
                    "notas": {"type": ["string", "null"], "description": "null para borrar"},
                },
                "required": ["fecha", "notas"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_month_note",
            "description": (
                "Setea la nota general del mes para un bus (texto libre que aparece en "
                "el panel Notas del Mes y al final del informe Excel). "
                "Identifica el bus con `bus_id` o `bus_alias`."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "bus_id": {"type": "integer"},
                    "bus_alias": {"type": "string"},
                    "year": {"type": "integer", "minimum": 2000, "maximum": 2100},
                    "month": {"type": "integer", "minimum": 1, "maximum": 12},
                    "contenido": {"type": "string"},
                },
                "required": ["year", "month", "contenido"],
            },
        },
    },
    # ─────────── Tarifa ───────────
    {
        "type": "function",
        "function": {
            "name": "change_tarifa",
            "description": (
                "Cambia la tarifa de un bus en un rango. Soporta los 3 escenarios:\n"
                "- 'solo hoy': desde=hoy, hasta=hoy\n"
                "- 'este mes': desde=primer día, hasta=último día del mes\n"
                "- 'desde hoy indefinido': desde=hoy, hasta=null\n"
                "Reasigna automáticamente la tarifa de los días ya marcados en el rango. "
                "Identifica el bus con `bus_id` o `bus_alias`."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "bus_id": {"type": "integer"},
                    "bus_alias": {"type": "string"},
                    "fecha_inicio": {"type": "string", "format": "date"},
                    "fecha_fin": {
                        "type": ["string", "null"],
                        "format": "date",
                        "description": "null = indefinido (sin tope superior)",
                    },
                    "nuevo_valor": {"type": "number", "exclusiveMinimum": 0},
                },
                "required": ["fecha_inicio", "fecha_fin", "nuevo_valor"],
            },
        },
    },
    # ─────────── Borrado ───────────
    {
        "type": "function",
        "function": {
            "name": "delete_expense",
            "description": (
                "Borra un gasto por id. Úsalo para correcciones tipo 'no, el gasto de "
                "400 era 600' (borrar + crear de nuevo) o 'borra el último gasto de "
                "llantas'. Si dudas, primero consulta query_calendar para encontrar el id."
            ),
            "parameters": {
                "type": "object",
                "properties": {"expense_id": {"type": "integer"}},
                "required": ["expense_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_extra_income",
            "description": "Borra un ingreso extra por id.",
            "parameters": {
                "type": "object",
                "properties": {"extra_income_id": {"type": "integer"}},
                "required": ["extra_income_id"],
            },
        },
    },
    # ─────────── Elección de formato de reporte (slides / doc formal / ambos) ───────────
    {
        "type": "function",
        "function": {
            "name": "ask_report_format",
            "description": (
                "Le pregunta AL USUARIO qué formato quiere para un reporte (Slides / "
                "Documento formal con membrete / Ambos) mostrando una tarjeta con 3 "
                "botones en el chat. Llámala SOLO cuando el pedido es ambiguo:\n"
                "  - Ambiguo (LLAMA): 'hazme un reporte', 'ármame un informe', "
                "'quiero un reporte de mayo', 'hazme un reporte de la flota'\n"
                "  - NO ambiguo, formato claro → NO llames esta tool, ve directo:\n"
                "    · 'presentación', 'pptx', 'slides', 'carrusel' → "
                "`generate_slide_preview` directo\n"
                "    · 'informe formal', 'documento con membrete', 'reporte para SUNAT/"
                "banco', 'carta', 'contrato', 'cotización' → "
                "`generate_business_document` directo\n"
                "Después de llamar esta tool, cierra el turno con UN texto MUY BREVE "
                "(ej. '¿Cómo lo quieres?' / 'Dime cómo lo prefieres.'). La tarjeta "
                "que aparece debajo es la pregunta visual."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "topic": {
                        "type": "string",
                        "description": (
                            "Descripción breve del reporte (ej. 'reporte de mayo del k1r', "
                            "'reporte de la flota del mes en curso'). Se muestra como "
                            "título de la tarjeta."
                        ),
                    },
                },
                "required": ["topic"],
            },
        },
    },
    # ─────────── Generación de documentos de negocio (DOCX + PDF) ───────────
    {
        "type": "function",
        "function": {
            "name": "generate_business_document",
            "description": (
                "Genera un DOCUMENTO DE NEGOCIO (contrato, cotización, carta, "
                "aviso, recibo, acuerdo, etc.) en formato DOCX editable y/o PDF. "
                "Usa esta tool — NO `generate_slide_preview` — cuando el usuario "
                "pida cualquier documento de TEXTO formal (no presentación con "
                "gráficos). "
                "Tú escribes TODO el contenido del documento en Markdown "
                "estructurado, con `# Título`, `## Sección`, `**negrita**`, "
                "listas, tablas, párrafos. El backend lo convierte a DOCX + PDF "
                "y aplica la hoja membretada del usuario si la tiene cargada. "
                "REGLAS: "
                "1) Antes de llamar esta tool, llama `get_business_profile` para "
                "tener los datos del usuario. "
                "2) Si falta un dato crítico (RUC, razón social, representante), "
                "escríbelo en el contenido como `[FALTANTE: nombre del dato]` — "
                "NO inventes valores. "
                "3) Si el user te pasó un PDF de referencia, úsalo solo como "
                "INSPIRACIÓN/MODELO, pero ADÁPTALO a la legislación peruana y a "
                "los datos del user. NO copies literal del PDF si está en otro "
                "idioma o jurisdicción. "
                "4) El frontend muestra automáticamente las tarjetas de descarga; "
                "tu respuesta de texto solo necesita decir algo como 'Listo, te "
                "lo dejé abajo'."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "content_markdown": {
                        "type": "string",
                        "description": (
                            "Contenido COMPLETO del documento en Markdown. Incluye "
                            "encabezados (# h1, ## h2, ### h3), párrafos, listas, "
                            "tablas si aplican. NO incluyas el membretado del user "
                            "(razón social, RUC, dirección, logo) — eso se agrega "
                            "automáticamente desde su BusinessProfile."
                        ),
                    },
                    "base_name": {
                        "type": "string",
                        "description": (
                            "Nombre base del archivo descargado, sin extensión. "
                            "Ej: 'contrato_arrendamiento_k1r_2026', 'cotizacion_servicios_juan'."
                        ),
                    },
                    "doc_type": {
                        "type": "string",
                        "description": (
                            "Tipo del documento (solo para metadata, no afecta "
                            "el render). Ej: 'contrato', 'cotización', 'carta'."
                        ),
                    },
                    "formats": {
                        "type": "array",
                        "items": {"type": "string", "enum": ["docx", "pdf"]},
                        "description": (
                            "Qué formatos generar. Por default ['docx', 'pdf']. "
                            "Si el user pidió solo uno, pásale solo ese."
                        ),
                    },
                },
                "required": ["content_markdown", "base_name"],
            },
        },
    },
    # ─────────── Preliminares de factura (pre-factura para el cliente) ───────────
    {
        "type": "function",
        "function": {
            "name": "generar_preliminar_factura",
            "description": (
                "Genera la PRELIMINAR de una factura (pre-factura con el formato de la "
                "preliminar del portal SUNAT SOL, la que el cliente ya recibe) para que el "
                "cliente la revise y apruebe antes de emitir la factura electrónica. NO "
                "emite ninguna factura en SUNAT. El monto sale del calendario: "
                "'principales' = suma de la tarifa de cada día trabajado en el rango; "
                "'internos' = suma de los ingresos extra del rango (devuelve cada uno en "
                "`ingresos_incluidos`); el usuario puede fijar otro monto con `monto`. "
                "El backend calcula TODO (IGV 18 %, total, detracción del 10 % según el "
                "cliente, neto, cuota, vencimiento y monto en letras) y arma la "
                "descripción estándar con las semanas y las placas: tú NO calculas "
                "montos ni escribes la descripción salvo que el usuario la dicte. "
                "Devuelve los montos y el PDF en `downloads` (la tarjeta para abrirlo "
                "aparece sola). Solo acepta los parámetros de abajo: uno desconocido es "
                "un error. Si devuelve `error`, explícaselo al usuario con tus palabras "
                "y pídele solo lo que falta; `instruccion` es solo para ti (no se la "
                "leas al usuario)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "cliente": {
                        "type": "string",
                        "description": (
                            "Cliente guardado: su RUC (11 dígitos) o parte de su razón "
                            "social (ej. 'agricola del valle'). Si el usuario no lo dice, omítelo: "
                            "con un solo cliente guardado se usa ese."
                        ),
                    },
                    "tipo": {
                        "type": "string",
                        "enum": ["principales", "internos"],
                        "description": (
                            "'principales' = viajes principales (días trabajados x tarifa); "
                            "'internos' = viajes internos (ingresos extra)."
                        ),
                    },
                    "desde": {
                        "type": "string",
                        "format": "date",
                        "description": (
                            "Inicio del rango (AAAA-MM-DD), tal cual. Con `semanas`, solo si "
                            "el usuario fija esa fecha (p. ej. un domingo que el cliente "
                            "cobra con la semana siguiente: 'semana 52 desde el domingo 21')."
                        ),
                    },
                    "hasta": {
                        "type": "string",
                        "format": "date",
                        "description": (
                            "Fin del rango (AAAA-MM-DD), tal cual. Con `semanas`, solo si el "
                            "usuario fija esa fecha."
                        ),
                    },
                    "semanas": {
                        "type": "array",
                        "items": {"type": "integer", "minimum": 1, "maximum": 53},
                        "description": (
                            "Números de semana ISO tal como los dijo el usuario ('semana 29 "
                            "y 30' -> [29, 30]); la descripción usa esos números. El "
                            "backend calcula el rango: del primer al último día trabajado "
                            "de los buses en esas semanas (lunes a domingo; lunes a sábado "
                            "si no hay ninguno). Deben ser seguidas (máximo 6) y pueden "
                            "cruzar el año ([53, 1] o [52, 1]). No los conviertas tú a "
                            "fechas."
                        ),
                    },
                    "anio": {
                        "type": "integer",
                        "description": (
                            "Año de la PRIMERA semana (en [53, 1] es el año de la 53). "
                            "Omítelo si el usuario no lo dice: se toma la semana más "
                            "reciente con ese número."
                        ),
                    },
                    "buses": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": (
                            "Opcional: alias o placas de los buses a incluir (ej. ['k1r', "
                            "'p2r']). Por defecto, todos los que trabajaron en el rango. "
                            "Las placas se imprimen en el orden de la flota."
                        ),
                    },
                    "monto": {
                        "type": "number",
                        "exclusiveMinimum": 0,
                        "description": (
                            "Opcional, SOLO si el usuario dicta el monto a cobrar: valor de "
                            "venta SIN IGV en soles, como número con punto decimal (ej. 8640 "
                            "o 8640.50; nunca '8.640'). Reemplaza al del calendario; la "
                            "respuesta trae `monto_calendario` y un aviso con la diferencia."
                        ),
                    },
                    "excluir_ingresos": {
                        "type": "array",
                        "items": {"type": "integer"},
                        "description": (
                            "Solo 'internos': ids de `ingresos_incluidos` que el usuario "
                            "dice que NO son de este cliente (ej. un viaje privado)."
                        ),
                    },
                    "fecha_emision": {
                        "type": "string",
                        "format": "date",
                        "description": "Opcional (AAAA-MM-DD). Por defecto, hoy.",
                    },
                    "forma_pago": {
                        "type": "string",
                        "enum": ["credito", "contado"],
                        "description": "Opcional. Por defecto 'credito' (una cuota por el neto).",
                    },
                    "dias_credito": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 365,
                        "description": (
                            "Opcional, solo si el usuario dice un plazo en días ('a 10 "
                            "días'): la cuota vence a esos días de la emisión. Por defecto, "
                            "el plazo del cliente (normalmente el mismo día del mes "
                            "siguiente; o su plazo de viajes internos si lo tiene)."
                        ),
                    },
                    "fecha_vencimiento": {
                        "type": "string",
                        "format": "date",
                        "description": (
                            "Opcional (AAAA-MM-DD), solo si el usuario dice la fecha exacta "
                            "en que vence ('que venza el 9 de octubre'). Debe ser posterior "
                            "a la emisión. No la combines con `dias_credito`."
                        ),
                    },
                    "vence_mes_siguiente": {
                        "type": "boolean",
                        "description": (
                            "Opcional: true solo si el usuario pide que venza el mismo día "
                            "del mes siguiente a la emisión ('que venza el mes que viene', "
                            "'a un mes') y el cliente tiene otro plazo guardado (p. ej. +10 "
                            "días). No lo combines con `dias_credito` ni con "
                            "`fecha_vencimiento`."
                        ),
                    },
                    "formato": {
                        "type": "string",
                        "enum": ["preliminar_sunat", "factura_sunat"],
                        "description": (
                            "Opcional. Por defecto 'preliminar_sunat' (la preliminar del "
                            "portal SUNAT, la que el cliente ya recibe). 'factura_sunat' solo "
                            "si el usuario la pide 'como la factura' (representación impresa "
                            "de la factura, marcada como preliminar)."
                        ),
                    },
                    "detraccion": {
                        "type": "string",
                        "enum": ["auto", "si", "no"],
                        "description": (
                            "Opcional, solo si el usuario lo pide. Por defecto, la del "
                            "cliente ('auto' = solo si el total supera S/ 700; 'si' = "
                            "siempre; 'no' = nunca)."
                        ),
                    },
                    "observacion": {
                        "type": "string",
                        "description": "Opcional: texto de 'Observación' que dicta el usuario.",
                    },
                    "descripcion": {
                        "type": "string",
                        "description": (
                            "Opcional: SOLO si el usuario dicta una descripción distinta a "
                            "la estándar."
                        ),
                    },
                    "solo_calculo": {
                        "type": "boolean",
                        "description": (
                            "true = solo calcula y devuelve los montos (y los ingresos "
                            "incluidos) sin generar el PDF ni usar un número. Úsalo si el "
                            "usuario solo quiere saber cuánto sale o revisar antes."
                        ),
                    },
                    "cliente_ruc": {
                        "type": "string",
                        "description": (
                            "RUC (11 dígitos) de un cliente que no está guardado. Para "
                            "crearlo pasa también `cliente_razon_social` y "
                            "`cliente_direccion`."
                        ),
                    },
                    "cliente_razon_social": {
                        "type": "string",
                        "description": "Solo para crear un cliente nuevo: razón social.",
                    },
                    "cliente_direccion": {
                        "type": "string",
                        "description": "Solo para crear un cliente nuevo: dirección completa.",
                    },
                    "cuenta_detracciones": {
                        "type": "string",
                        "description": (
                            "Solo si la herramienta pidió la cuenta de detracciones del Banco "
                            "de la Nación y el usuario te la dictó (11 dígitos; no es el "
                            "CCI): se guarda en los datos del emisor."
                        ),
                    },
                },
                "required": ["tipo"],
            },
        },
    },
    # ─────────── Generación de reportes (preview inline → descarga) ───────────
    {
        "type": "function",
        "function": {
            "name": "generate_slide_preview",
            "description": (
                "Genera un PREVIEW INLINE de la presentación/reporte. El frontend "
                "muestra automáticamente un carrusel con los slides renderizados y "
                "botones para descargar como PDF o PPTX editable. "
                "ES EL ÚNICO FLUJO PARA GENERAR DOCUMENTOS — no existe otra tool. "
                "El preview ES la confirmación visual: el usuario ve los slides y "
                "decide en la UI si descarga o pide cambios. "
                "NO pidas confirmación textual antes de llamarla, NO preguntes "
                "'¿te parece bien?' — genérala directo apenas tengas los datos. "
                "Cada slide se especifica con `template` (id del manifest, ej. "
                "'flota/01_portada') y `data` con las variables del template."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "base_name": {
                        "type": "string",
                        "description": (
                            "Nombre base sugerido para el archivo si el usuario "
                            "lo descarga (sin extensión). Ej: 'reporte_k1r_mayo_2026'."
                        ),
                    },
                    "slides": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 30,
                        "description": "Lista de slides a renderizar, en orden.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "template": {
                                    "type": "string",
                                    "description": (
                                        "ID del template del manifest, ej. "
                                        "'flota/01_portada', 'por_bus/03_analisis_mensual'."
                                    ),
                                },
                                "data": {
                                    "type": "object",
                                    "description": (
                                        "Variables que el template espera. Ver "
                                        "el shape exacto en el manifest. Montos "
                                        "como NÚMEROS crudos (no strings con coma)."
                                    ),
                                },
                            },
                            "required": ["template", "data"],
                        },
                    },
                },
                "required": ["slides"],
            },
        },
    },
    # ─────────── Datos del usuario / empresa ───────────
    {
        "type": "function",
        "function": {
            "name": "get_business_profile",
            "description": (
                "Devuelve los datos del NEGOCIO del usuario (razón social, RUC, "
                "dirección con ciudad+provincia, teléfono, email, representante "
                "legal con todos sus nombres y apellidos por separado + DNI + cargo, "
                "cuenta bancaria y CCI, régimen tributario, giro del negocio, y si "
                "tiene logo / hoja membretada disponibles). "
                "ÚSALA OBLIGATORIAMENTE antes de generar contratos, facturas, "
                "cotizaciones o cualquier documento que necesite datos del usuario. "
                "Si un campo es null significa que el usuario no lo cargó todavía — "
                "en ese caso PÍDELE que lo complete (o aclara en el contrato que ese "
                "dato falta) en vez de inventar."
            ),
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "analyze_uploaded_pdf",
            "description": (
                "Lee el contenido de un archivo que el usuario adjuntó al chat. "
                "A pesar del nombre histórico ('pdf'), esta tool soporta TODOS los "
                "formatos: PDF, DOCX (Word), PPTX (PowerPoint), XLSX/XLSM (Excel), "
                "XML y también IMÁGENES (JPG/PNG/WebP/HEIC). "
                "El `file_id` viene en el contexto de la INSTRUCCIÓN cuando el usuario "
                "sube un archivo (ej: '[adjunto:abc123...]' o '[adjunto_pdf:abc...]'). "
                "El resultado incluye `file_type` y `pages_text` con el contenido "
                "dividido según la estructura del archivo:\n"
                "  - PDF: una entry por página\n"
                "  - DOCX: una entry global con todo el documento\n"
                "  - PPTX: una entry por slide\n"
                "  - XLSX: una entry por hoja (formato grilla CSV-like)\n"
                "  - XML: una entry con el árbol formateado\n"
                "  - IMAGE: el contenido se analiza con GPT-4o Vision y se devuelve "
                "una descripción visual en `full_text` (transcribe texto, lee gráficos, "
                "describe escenas). Para imágenes puedes pasar `query` con una pregunta "
                "específica (ej. 'extrae el RUC y monto', 'qué dice la firma', etc.).\n"
                "  - PDF ESCANEADO: si el PDF no tiene texto extraíble (es solo imagen, "
                "típico de actas/contratos firmados), la tool AUTOMÁTICAMENTE rasteriza "
                "las páginas y las pasa a GPT-4o Vision, devolviendo descripciones en "
                "`full_text` con separadores '=== Página N ==='. El response trae el flag "
                "`used_vision: true`. NO le digas al usuario que no puedes leer un PDF "
                "escaneado — la tool lo maneja sola. Solo si la descripción de Vision "
                "viene vacía o irrelevante, ahí sí avísale.\n"
                "  - DOCX/PPTX/XLSX con IMÁGENES EMBEBIDAS: si el archivo tiene "
                "logos/screenshots/fotos/charts dentro, la tool también las pasa a Vision "
                "(deduplicadas por hash, tope 5 por archivo) y anexa la descripción al "
                "texto del slide/hoja con el marcador '[Imagen embebida en slide N / hoja N / "
                "documento]'. Sia ve el texto normal + las descripciones de imágenes en el "
                "mismo `pages_text`/`full_text`. Si el usuario pregunta 'qué dice el sello' "
                "o 'qué muestra el gráfico del slide 3', usa esta info.\n"
                "Usa esta tool cuando el usuario te pida adaptar/leer/extraer info "
                "de un archivo adjunto."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "file_id": {
                        "type": "string",
                        "description": (
                            "ID del archivo subido (32 chars hex). Viene en la instrucción."
                        ),
                    },
                    "page": {
                        "type": ["integer", "null"],
                        "description": (
                            "Opcional (1-indexed). Para PDFs devuelve solo esa página, "
                            "para PPTX solo ese slide, para XLSX solo esa hoja. No "
                            "aplica a imágenes ni DOCX/XML."
                        ),
                    },
                    "query": {
                        "type": "string",
                        "description": (
                            "Solo para imágenes: prompt específico de Vision (ej. "
                            "'extrae el RUC y el monto', 'qué color tiene el bus'). "
                            "Si lo omites, devolveremos una descripción genérica."
                        ),
                    },
                },
                "required": ["file_id"],
            },
        },
    },
    # ─────────── Facturas (OCR — Fase 6) ───────────
    {
        "type": "function",
        "function": {
            "name": "process_invoice",
            "description": (
                "Lee los datos de una FACTURA/COMPROBANTE que el usuario adjuntó "
                "al chat (foto, PDF o XML). El OCR ya corrió al subirla, así que "
                "esta tool solo DEVUELVE los datos extraídos: emisor, RUC, serie, "
                "número, fecha, monto, moneda, descripción, items, si es gasto o "
                "ingreso, la categoría sugerida y notas del OCR. "
                "El `invoice_id` viene en la instrucción cuando el usuario adjunta "
                "una factura (ej: '[factura:42]'). "
                "FLUJO OBLIGATORIO después de llamarla: NO registres nada todavía. "
                "Muéstrale al usuario un resumen de lo extraído y pregúntale qué "
                "hacer con 3 opciones: (1) Registrar como gasto, (2) Solo guardar "
                "la factura sin registrar, (3) algo personalizado. "
                "Fíjate en los flags `needs_date` (si falta la fecha, pídela con "
                "opciones 'Introducir fecha' / 'Guardar sin fecha') y `needs_bus`. "
                "Si `already_registered_as_expense_id` o `_income_id` no es null, "
                "la factura YA fue registrada — avísale al usuario, no dupliques."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "invoice_id": {
                        "type": "integer",
                        "description": (
                            "ID de la factura subida. Viene en la instrucción como "
                            "'[factura:N]'."
                        ),
                    },
                },
                "required": ["invoice_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "register_invoice_expense",
            "description": (
                "Registra una factura como GASTO: crea el Expense en la BD y lo "
                "vincula a la factura. Llámala SOLO cuando el usuario eligió "
                "explícitamente 'Registrar como gasto' (después de process_invoice). "
                "Los campos que no pases se toman de la factura.\n"
                "Soporta los mismos `scope` que `register_expense`:\n"
                "  - `un_bus` (default si pasas bus_id/alias y no scope)\n"
                "  - `varios_buses` con `bus_shares`\n"
                "  - `todos_los_buses` (bus_shares opcional, default equitativo)\n"
                "  - `extracurricular` (sin bus)\n"
                "Si la factura no tenía fecha y el usuario eligió 'Guardar sin fecha', "
                "no pases `fecha` — se usa la fecha de subida."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "invoice_id": {"type": "integer"},
                    "scope": {
                        "type": "string",
                        "enum": ["un_bus", "varios_buses", "todos_los_buses", "extracurricular"],
                    },
                    "bus_id": {
                        "type": ["integer", "null"],
                        "description": "Solo para scope=un_bus.",
                    },
                    "bus_alias": {"type": "string", "description": "Alternativa al bus_id (solo un_bus)."},
                    "bus_shares": {
                        "type": "array",
                        "description": (
                            "Para gastos compartidos. Igual que en register_expense: "
                            "lista de {bus_id o bus_alias, monto_parte opcional}."
                        ),
                        "items": {
                            "type": "object",
                            "properties": {
                                "bus_id": {"type": "integer"},
                                "bus_alias": {"type": "string"},
                                "monto_parte": {"type": "number", "exclusiveMinimum": 0},
                            },
                        },
                    },
                    "fecha": {
                        "type": "string",
                        "format": "date",
                        "description": "Opcional. Si se omite, usa la fecha de la factura o la de subida.",
                    },
                    "descripcion": {"type": "string", "description": "Opcional override."},
                    "monto": {
                        "type": "number",
                        "exclusiveMinimum": 0,
                        "description": "Opcional. Si se omite, usa el monto detectado.",
                    },
                    "categoria": {
                        "type": "string",
                        "enum": EXPENSE_CATEGORIES,
                        "description": "Opcional. Si se omite, usa la sugerencia del OCR.",
                    },
                },
                "required": ["invoice_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "register_invoice_income",
            "description": (
                "Registra una factura como INGRESO (venta): crea el ExtraIncome y "
                "lo vincula a la factura. Llámala SOLO cuando el usuario confirmó "
                "registrar como ingreso. A diferencia del gasto, el bus es "
                "OBLIGATORIO: si no lo sabes, pregúntale con botones antes de llamar."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "invoice_id": {"type": "integer"},
                    "bus_id": {"type": "integer"},
                    "bus_alias": {"type": "string", "description": "Alternativa al bus_id."},
                    "fecha": {
                        "type": "string",
                        "format": "date",
                        "description": "Opcional. Si se omite, usa la fecha de la factura o la de subida.",
                    },
                    "descripcion": {"type": "string", "description": "Opcional override."},
                    "monto": {
                        "type": "number",
                        "exclusiveMinimum": 0,
                        "description": "Opcional. Si se omite, usa el monto detectado.",
                    },
                },
                "required": ["invoice_id"],
            },
        },
    },
    # ─────────── Biblioteca de Documentos (Fase 10.3) ───────────
    {
        "type": "function",
        "function": {
            "name": "list_documents",
            "description": (
                "Lista documentos persistentes del usuario (SOAT, revisiones técnicas, "
                "contratos, licencias, etc. — el módulo Documentos, NO el chat). "
                "Soporta filtros por: nombre/descripción (búsqueda libre), extensión "
                "de archivo, bus(es) asociado(s), alcance (un_bus / varios_buses / "
                "todos_los_buses / general), y vencimiento. "
                "OJO: NO incluye el texto completo del documento — solo metadata. "
                "Para LEER lo que dice un documento usa `read_document(id)`. "
                "Para vencimientos próximos prefiere `find_expiring_documents` que "
                "ya formatea los días restantes."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "q": {
                        "type": "string",
                        "description": (
                            "Búsqueda libre en nombre o descripción del documento. "
                            "Ej. 'soat', 'revisión técnica', 'póliza'."
                        ),
                    },
                    "extension": {
                        "type": "string",
                        "description": (
                            "Extensión del archivo SIN punto. Ej. 'pdf', 'jpg', 'docx'."
                        ),
                    },
                    "bus_ids": {
                        "type": "array",
                        "items": {"type": "integer"},
                        "description": (
                            "IDs de buses (NO aliases). Trae documentos asociados a "
                            "CUALQUIERA de estos buses (incluyendo los scope=todos_los_buses)."
                        ),
                    },
                    "bus_alias": {
                        "type": "string",
                        "description": (
                            "Alternativa a bus_ids: alias de UN bus (ej. 'k1r'). "
                            "Más seguro si dudas del id."
                        ),
                    },
                    "scope": {
                        "type": "string",
                        "enum": ["un_bus", "varios_buses", "todos_los_buses", "general"],
                        "description": "Filtro por alcance del documento.",
                    },
                    "vencidos": {
                        "type": "boolean",
                        "description": (
                            "Si true: solo documentos cuya fecha_vencimiento ya pasó."
                        ),
                    },
                    "vence_antes": {
                        "type": "string",
                        "format": "date",
                        "description": "YYYY-MM-DD. Trae docs que vencen ANTES de esta fecha.",
                    },
                    "vence_despues": {
                        "type": "string",
                        "format": "date",
                        "description": "YYYY-MM-DD. Trae docs que vencen DESPUÉS de esta fecha.",
                    },
                    "limit": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 100,
                        "description": "Máximo de docs a devolver. Default 50.",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_document",
            "description": (
                "Devuelve el CONTENIDO TEXTUAL completo (texto extraído al subir) "
                "de un documento de la biblioteca, para responder preguntas sobre "
                "qué dice adentro. Útil para contratos, PDFs, Word, Excel. "
                "Para imágenes (.jpg/.png/...) no hay texto extraído — devuelve null."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "document_id": {
                        "type": "integer",
                        "description": (
                            "ID numérico del documento (tomado de list_documents). "
                            "NO inventes — siempre vino de un response previo."
                        ),
                    },
                    "max_chars": {
                        "type": "integer",
                        "minimum": 500,
                        "maximum": 50000,
                        "description": (
                            "Tope de caracteres a devolver (para textos enormes). "
                            "Default 20000. Si truncamos, te avisamos en `truncated`."
                        ),
                    },
                },
                "required": ["document_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_document_expiry",
            "description": (
                "Guarda (o actualiza) la fecha de vencimiento de un documento en "
                "el campo oficial. Úsalo cuando encontraste la fecha leyendo el "
                "CONTENIDO del documento (con read_document) — por ejemplo en una "
                "póliza SOAT o una RT — para CACHEARLA y que la próxima vez no "
                "tengamos que re-leer todo el texto. También sirve si el usuario "
                "te dicta la fecha por chat ('el SOAT vence el 15 de octubre'). "
                "Pasa `null` en fecha_vencimiento para BORRARLA."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "document_id": {
                        "type": "integer",
                        "description": (
                            "ID numérico del documento (tomado de list_documents). "
                            "NO inventes."
                        ),
                    },
                    "fecha_vencimiento": {
                        "type": ["string", "null"],
                        "format": "date",
                        "description": (
                            "YYYY-MM-DD. Pasa null para borrar la fecha registrada."
                        ),
                    },
                },
                "required": ["document_id", "fecha_vencimiento"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "find_expiring_documents",
            "description": (
                "Atajo para encontrar documentos próximos a vencer. Devuelve los "
                "documentos que vencen entre HOY y `days_ahead` días en el futuro, "
                "ordenados por fecha de vencimiento. También incluye los YA VENCIDOS "
                "si pasas `include_expired=true`. "
                "Úsalo para preguntas como '¿qué SOAT vence este mes?' o "
                "'¿qué documentos del k1r están por vencer?'."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "days_ahead": {
                        "type": "integer",
                        "minimum": 0,
                        "maximum": 365,
                        "description": "Ventana en días desde hoy. Default 45 (la de los avisos).",
                    },
                    "bus_id": {
                        "type": "integer",
                        "description": "Opcional: filtrar por un bus específico.",
                    },
                    "bus_alias": {
                        "type": "string",
                        "description": "Alternativa al bus_id (ej. 'k1r').",
                    },
                    "include_expired": {
                        "type": "boolean",
                        "description": (
                            "Si true, también incluye documentos ya vencidos. Default false."
                        ),
                    },
                },
                "required": [],
            },
        },
    },
]
