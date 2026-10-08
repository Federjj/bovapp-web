# Pruebas del backend

**Proyecto:** BovApp, sistema de gestión de flota de buses con asistente de voz
**Autor:** Fabricio Obando Gamboa
**Versión del documento:** 1.0, septiembre de 2026

---

Pruebas automatizadas del backend con pytest: 1 837 pruebas al 7 de octubre de 2026, 1 435 unitarias y 402 de integración de la API. Ninguna necesita PostgreSQL, Redis, Docker, archivo `.env`, claves de API ni conexión a internet; las de integración pueden correr además contra PostgreSQL real (ver más abajo), y 3 de ellas solo corren en ese modo (con SQLite salen como omitidas). El detalle de qué cubre cada archivo, el último resultado y los defectos detectados está en [Pruebas y aseguramiento de la calidad](../../documentacion/13-pruebas-y-calidad.md).

## Estructura

```text
tests/
├── conftest.py                          Salvaguarda común (ver abajo)
├── unit/                                Sin base de datos ni red
│   ├── test_seguridad.py                bcrypt, JWT, CSRF y cookies (services/security.py)
│   ├── test_zona_horaria.py             Hora de Lima y date_context (services/timezone.py)
│   ├── test_configuracion.py            Settings y get_settings (config.py)
│   ├── test_http_utils.py               Cabecera Content-Disposition (api/http_utils.py)
│   ├── test_tts_texto.py                Números, fechas y markdown para la voz (services/tts.py)
│   ├── test_sueldo_semana.py            Semana de pago y compute_week (services/payroll.py)
│   ├── test_reparto_y_categorias.py     Reparto, categorías y validaciones en dry_run (services/tool_executor.py)
│   ├── test_avisos_vencimiento.py       Avisos de vencimiento (services/notifications_scheduler.py)
│   ├── test_vencimiento_fechas.py       Extracción de fechas de vencimiento (services/document_expiry_extractor.py)
│   ├── test_facturas_helpers.py         XML de SUNAT, OCR y registro de facturas (services/invoices.py, api/invoices.py)
│   ├── test_reclassify.py               Mover archivos entre Facturas y Documentos (services/reclassify.py)
│   ├── test_reclasificacion_nombres.py  Casos adicionales de nombres con barras (services/reclassify.py)
│   ├── test_agente_helpers.py           Ayudantes del modo rápido de voz (services/agent.py)
│   ├── test_contrato_herramientas.py    Esquemas frente a ejecutores de Sia y contrato con Android
│   ├── test_prompts.py                  Armado de los prompts y ausencia de voseo (services/prompts.py)
│   ├── test_llm_clients.py              Cliente HTTP de los modelos con httpx.MockTransport (services/llm_clients.py)
│   ├── test_quick_completeness.py       Montos dichos frente a montos registrados (services/quick_completeness.py)
│   ├── test_quick_mode_recovery.py      Cierre del turno de voz con un modelo guionado (services/agent.py)
│   ├── test_preliminares_letras.py      Montos en letras de las preliminares (services/preliminares/letras.py)
│   ├── test_preliminares_calculo.py     IGV, detracción, neto y cuotas de las preliminares (services/preliminares/calculo.py)
│   ├── test_preliminares_descripcion.py Semanas ISO y descripción del servicio (services/preliminares/descripcion.py)
│   ├── test_preliminares_pdf.py         PDF en formato factura_sunat, elección del formato, texto_pdf y línea de comandos (services/preliminares/render_pdf.py, render_comun.py, cli.py)
│   ├── test_preliminares_pdf_sunat.py   PDF en formato preliminar_sunat (el de por defecto): estilo del portal ajustado a A4 (márgenes, escala según el contenido, columnas medidas), cuotas, páginas y textos largos (services/preliminares/render_preliminar_sunat.py)
│   ├── test_preliminares_bovapp.py      Rango por semanas, monto a mano, plazo y argumentos de Sia, sin base de datos (services/preliminares_bovapp.py)
│   └── test_largos_perfil_negocio.py    Largos de Mi empresa (columna y PDF), CCI, carácter nulo, 422 en español, errores de la base que dan 422 y cabeza de las migraciones (api/business.py, api/validacion.py, main.py)
└── integration/                         App FastAPI real contra SQLite en memoria (o PostgreSQL)
    ├── conftest.py                      Motor SQLite, get_db sustituido, usuarios y sesiones
    ├── ayudas_api_integracion.py        SesionWeb (CSRF) y atajos: crear bus, tarifa, día, gasto, ingreso
    ├── test_api_autenticacion.py        Login web y móvil, renovación, cierre de sesión, CSRF, alta de usuarios
    ├── test_api_aislamiento.py          Un usuario no ve ni toca los datos de otro
    ├── test_api_buses_tarifas_calendario.py  Buses, tarifas por rango, días trabajados y totales del calendario
    ├── test_api_gastos_ingresos.py      Gastos (propios, extracurriculares y compartidos), ingresos, calendario y dashboard
    ├── test_api_sueldo.py               Liquidación semanal del chofer
    ├── test_api_reclasificacion.py      Mover archivos entre Documentos y Facturas (ida y vuelta, duplicados)
    ├── test_notificaciones_servicio.py  Reconciliación de avisos de vencimiento
    ├── test_api_preliminares.py         Preliminares de factura: API, calendario, aislamiento, herramienta de Sia y re-descarga
    ├── test_api_preliminares_vista_previa.py  Vista previa del PDF de las preliminares, a mano y desde el calendario
    ├── test_api_mi_empresa.py           PUT /api/business/profile: largos, CCI, RUC, DNI, carácter nulo, 422 en español y la defensa ante textos largos o con nulo
    └── test_migracion_cuenta_bancaria.py  Migración e8c2f4a6b971: el downgrade no trunca cuentas largas
```

## Cómo ejecutar

Desde la carpeta `Backend`, en Git Bash (en PowerShell se escribe `.venv\Scripts\python`):

```bash
python -m venv .venv                              # una sola vez
.venv/Scripts/python -m pip install -e ".[dev]"   # una sola vez: incluye pytest, aiosqlite y tzdata

.venv/Scripts/python -m pytest                    # todo
.venv/Scripts/python -m pytest tests/unit         # solo unitarias
.venv/Scripts/python -m pytest tests/integration  # solo integración
.venv/Scripts/python -m pytest tests/unit/test_tts_texto.py -v
.venv/Scripts/python -m pytest -k aislamiento     # filtrar por nombre
.venv/Scripts/python -m pytest -rx                # listar los defectos conocidos (xfail) con su motivo
```

Resultado esperado: todas las pruebas aprobadas salvo las marcadas `xfail`, que reproducen defectos conocidos del código de producción. Agregar `-p no:cacheprovider` evita crear la carpeta `.pytest_cache`.

## Integración contra PostgreSQL real

Las pruebas de integración usan SQLite en memoria por defecto. Para correrlas contra PostgreSQL (el mismo motor de producción), se crea una base **dedicada a pruebas**, se le aplican las migraciones y se pasa su URL en `BOVAPP_TEST_DATABASE_URL`. Antes de cada prueba se vacían TODAS sus tablas, así que nunca debe apuntar a una base con datos reales.

Con el `docker compose` del proyecto levantado (Postgres expuesto en el puerto 5434):

```bash
# una sola vez: usuario y base de pruebas dentro del contenedor
docker exec bovapp_postgres psql -U bovapp -d postgres -c "CREATE ROLE bovapp_pruebas LOGIN PASSWORD 'prueba-local';" -c "CREATE DATABASE bovapp_pruebas OWNER bovapp_pruebas;"

# migraciones sobre esa base (las variables pesan más que el .env)
POSTGRES_HOST=localhost POSTGRES_PORT=5434 POSTGRES_USER=bovapp_pruebas POSTGRES_PASSWORD=prueba-local POSTGRES_DB=bovapp_pruebas .venv/Scripts/python -m alembic upgrade head

# pruebas de integración contra PostgreSQL
BOVAPP_TEST_DATABASE_URL="postgresql+asyncpg://bovapp_pruebas:prueba-local@localhost:5434/bovapp_pruebas" .venv/Scripts/python -m pytest tests/integration
```

Resultado del 5 de octubre de 2026 (PostgreSQL 16): las 19 migraciones se aplican desde cero sin errores y la suite de integración da el mismo resultado que con SQLite (todas aprobadas salvo los `xfail` de defectos conocidos).

Resultado del 7 de octubre de 2026 (PostgreSQL 16, base desechable): las 20 migraciones se aplican desde cero, la de preliminares (`b6d4f2a8c913`) también se revierte y se vuelve a aplicar, y la suite de integración da 310 aprobadas y 15 `xfail`.

Resultado del 7 de octubre de 2026, con el arreglo de "Mi empresa" (PostgreSQL 16, contenedor temporal aparte): las 21 migraciones se aplican; el `downgrade` de `e8c2f4a6b971` se detiene con un mensaje claro si alguna cuenta bancaria pasa de 40 caracteres y, sin ellas, vuelve a `varchar(40)` y se puede subir otra vez; la suite de integración da 373 aprobadas y 15 `xfail`, sin omitidas (corren también las 2 pruebas que solo existen para PostgreSQL). Con las correcciones finales (otra base desechable), `test_api_mi_empresa.py`, `test_migracion_cuenta_bancaria.py`, `test_api_preliminares.py` y `test_api_buses_tarifas_calendario.py` dan 195 aprobadas y 7 `xfail`, sin omitidas (incluida la nueva prueba del carácter nulo, que solo corre contra PostgreSQL).

## Salvaguarda de `conftest.py`

Antes de que se importe `bovapp`, [conftest.py](conftest.py):

- fija claves falsas de OpenAI, DeepSeek y ElevenLabs, que pesan más que las del `.env`;
- usa almacenamiento local en una carpeta temporal, nunca Cloudflare R2;
- usa un secreto JWT propio y cookies sin `Secure`, y no crea administrador inicial;
- bloquea con la fixture `sin_red` toda conexión que no sea a `127.0.0.1`, `::1` o `localhost`.

No se debe modificar para que una prueba pase. Si un camino de código llamaría a un servicio externo, la prueba reemplaza el cliente con `monkeypatch`.

## Reglas para agregar pruebas

- **Nombre de archivo único** en toda la carpeta `tests/`: no hay `__init__.py` y pytest importa cada archivo por su nombre base.
- **Deterministas.** Fechas fijas; "hoy" se congela con `monkeypatch` (por ejemplo, sobre `today_lima`); sin esperas reales.
- **Comportamiento, no implementación.** Se verifican entradas, salidas, filas en la base y cabeceras; no se vuelve a calcular lo mismo que la función.
- **Defectos.** Si una prueba revela un defecto, no se debilita: se marca con `@pytest.mark.xfail(strict=True, reason="BUG: ...")` y se documenta en [Pruebas y aseguramiento de la calidad](../../documentacion/13-pruebas-y-calidad.md). Al corregir el defecto, la prueba pasa a `XPASS`, la suite falla y hay que quitar la marca.
- **Integración.** Se usan las fixtures de `integration/conftest.py` (`usuario_a`, `usuario_b`, `crear_usuario`, `iniciar_sesion`, `db`, `sesion_tolerante`) y los atajos de `ayudas_api_integracion.py`. SQLite no reproduce todo PostgreSQL: no hay migraciones, ni límite de longitud en `String`, ni `ENUM` nativos, ni bloqueos (ver la sección 5.3 del documento de pruebas).
- **Idioma.** Nombres de pruebas y docstrings en español neutro; cada archivo empieza con un docstring que explica qué cubre.
