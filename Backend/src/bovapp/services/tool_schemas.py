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
                "Lista todos los buses de la flota con su id, alias (forma corta como "
                "'k1r', 'p2r') y placa completa. Llama a esto al inicio de una "
                "conversación o cuando el usuario menciona un bus para resolver el id."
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
                "ingresos extra del mes, ganancia bruta/líquida, notas del mes. "
                "Usa esto cuando el usuario pregunte por un mes específico de un bus."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "bus_id": {"type": "integer", "description": "ID del bus"},
                    "year": {"type": "integer", "minimum": 2000, "maximum": 2100},
                    "month": {"type": "integer", "minimum": 1, "maximum": 12},
                },
                "required": ["bus_id", "year", "month"],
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
                        "description": "Filtro opcional. Si omitís, incluye todos los buses.",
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
                "bus_id puede ser null si es gasto general del negocio (no atribuible a "
                "un bus en particular)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "bus_id": {
                        "type": ["integer", "null"],
                        "description": "null si es gasto general",
                    },
                    "fecha": {"type": "string", "format": "date"},
                    "descripcion": {"type": "string"},
                    "monto": {"type": "number", "exclusiveMinimum": 0},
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
                "obligatorio: si el usuario no lo dice, preguntale antes de llamar."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "bus_id": {"type": "integer"},
                    "fecha": {"type": "string", "format": "date"},
                    "descripcion": {"type": "string"},
                    "monto": {"type": "number", "exclusiveMinimum": 0},
                },
                "required": ["bus_id", "fecha", "descripcion", "monto"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "mark_day",
            "description": (
                "Marca un día como trabajado o no trabajado para un bus. Si el día ya "
                "tiene registro, lo actualiza. Si no, lo crea con la tarifa vigente."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "bus_id": {"type": "integer"},
                    "fecha": {"type": "string", "format": "date"},
                    "trabajado": {"type": "boolean"},
                },
                "required": ["bus_id", "fecha", "trabajado"],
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
                "ya tenga registro (mark_day primero si no existe)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "bus_id": {"type": "integer"},
                    "fecha": {"type": "string", "format": "date"},
                    "notas": {"type": ["string", "null"], "description": "null para borrar"},
                },
                "required": ["bus_id", "fecha", "notas"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_month_note",
            "description": (
                "Setea la nota general del mes para un bus (texto libre que aparece en "
                "el panel Notas del Mes y al final del informe Excel)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "bus_id": {"type": "integer"},
                    "year": {"type": "integer", "minimum": 2000, "maximum": 2100},
                    "month": {"type": "integer", "minimum": 1, "maximum": 12},
                    "contenido": {"type": "string"},
                },
                "required": ["bus_id", "year", "month", "contenido"],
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
                "Reasigna automáticamente la tarifa de los días ya marcados en el rango."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "bus_id": {"type": "integer"},
                    "fecha_inicio": {"type": "string", "format": "date"},
                    "fecha_fin": {
                        "type": ["string", "null"],
                        "format": "date",
                        "description": "null = indefinido (sin tope superior)",
                    },
                    "nuevo_valor": {"type": "number", "exclusiveMinimum": 0},
                },
                "required": ["bus_id", "fecha_inicio", "fecha_fin", "nuevo_valor"],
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
]
