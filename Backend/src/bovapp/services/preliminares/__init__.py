"""Generador de preliminares de factura (núcleo puro, sin BD ni FastAPI).

Uso desde Python:

    from bovapp.services.preliminares import PreliminarEntrada, calcular, renderizar_pdf

    entrada = PreliminarEntrada.model_validate(datos_json)
    calculo = calcular(entrada)          # montos, IGV, detracción, neto, cuotas, letras
    pdf = renderizar_pdf(entrada, calculo)

El formato del PDF lo elige `entrada.formato`: "preliminar_sunat" (por
defecto, la pantalla de la preliminar del portal SUNAT SOL) o "factura_sunat"
(la representación impresa de la factura, marcada como preliminar).

Uso desde la terminal (útil para una IA local, sin servidor):

    python -m bovapp.services.preliminares entrada.json -o salida.pdf
    python -m bovapp.services.preliminares entrada.json --solo-calculo

Este paquete solo importa la librería estándar, pydantic y PyMuPDF, y entre sus
módulos usa importaciones relativas: se puede copiar tal cual a otro sistema
(siresu). La integración con BovApp (perfil del emisor, clientes guardados,
calendario, historial y la herramienta de Sia) vive aparte, en
`bovapp.services.preliminares_bovapp`.
"""
from .calculo import (
    MAX_IMPORTE,
    ErrorCalculo,
    calcular,
    detraccion_aplica,
    mismo_dia_mes_siguiente,
    vencimiento_por_defecto,
)
from .descripcion import (
    MAX_SEMANAS,
    anio_del_rango,
    anio_por_defecto,
    descripcion_servicio,
    lunes_a_domingo,
    ordenar_semanas,
    rango_de_semanas,
    semanas_del_servicio,
    semanas_iso,
    semanas_sin_tocar,
    texto_semanas,
)
from .errores import errores_legibles
from .letras import entero_en_letras, monto_en_letras
from .modelo import (
    FORMATO_DEFECTO,
    FORMATOS_PDF,
    Cliente,
    CuotaEntrada,
    Detraccion,
    Emisor,
    FormatoPdf,
    Item,
    PreliminarCalculado,
    PreliminarEntrada,
    normalizar_cuenta_detracciones,
)
from .render_pdf import (
    TEXTO_PIE,
    TITULO_DOCUMENTO,
    ErrorDiagramacion,
    comprobar_diagramacion,
    renderizar_pdf,
    texto_pdf,
)

__all__ = [
    "FORMATOS_PDF",
    "FORMATO_DEFECTO",
    "MAX_IMPORTE",
    "MAX_SEMANAS",
    "Cliente",
    "CuotaEntrada",
    "Detraccion",
    "Emisor",
    "ErrorCalculo",
    "ErrorDiagramacion",
    "FormatoPdf",
    "Item",
    "PreliminarCalculado",
    "PreliminarEntrada",
    "TEXTO_PIE",
    "TITULO_DOCUMENTO",
    "anio_del_rango",
    "anio_por_defecto",
    "calcular",
    "comprobar_diagramacion",
    "descripcion_servicio",
    "detraccion_aplica",
    "entero_en_letras",
    "errores_legibles",
    "lunes_a_domingo",
    "mismo_dia_mes_siguiente",
    "monto_en_letras",
    "normalizar_cuenta_detracciones",
    "ordenar_semanas",
    "rango_de_semanas",
    "renderizar_pdf",
    "semanas_del_servicio",
    "semanas_iso",
    "semanas_sin_tocar",
    "texto_pdf",
    "texto_semanas",
    "vencimiento_por_defecto",
]
