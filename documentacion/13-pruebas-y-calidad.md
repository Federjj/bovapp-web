# Pruebas y aseguramiento de la calidad

**Proyecto:** BovApp, sistema de gestión de flota de buses con asistente de voz
**Autor:** Fabricio Obando Gamboa
**Versión del documento:** 1.0, septiembre de 2026

---

## 1. Propósito y alcance

Este documento describe cómo se verifica la calidad de BovApp: qué pruebas automatizadas existen en el backend, en la aplicación web y en la app Android, qué cubre cada una, cómo se preparan y ejecutan en Windows, qué resultado dio la última ejecución, qué defectos reales detectaron, qué herramientas de análisis estático están configuradas y qué vacíos de cobertura quedan. Termina con una lista priorizada de recomendaciones.

Está dirigido a dos lectores: el jurado de tesis, que necesita una visión honesta del nivel de aseguramiento de la calidad alcanzado, y un desarrollador nuevo, que necesita saber qué puede ejecutar, cómo están organizadas las pruebas y dónde conviene agregar otras.

### 1.1 Base del análisis

- El contenido corresponde al área de trabajo del repositorio al 28 de septiembre de 2026. El último commit de la rama `main` es `2bd46bf` (13 de septiembre de 2026).
- Las pruebas descritas aquí existen en el área de trabajo, pero todavía no están confirmadas en git: [Backend/tests](../Backend/tests/), [Frontend/tests](../Frontend/tests/), [Frontend/vitest.config.ts](../Frontend/vitest.config.ts) y los cambios de [Frontend/package.json](../Frontend/package.json) que agregan Vitest. Lo mismo ocurre con los módulos [quick_completeness.py](../Backend/src/bovapp/services/quick_completeness.py) y [reclassify.py](../Backend/src/bovapp/services/reclassify.py).
- La app Android se encuentra en la carpeta `Bovapp/`, que está excluida del repositorio por `.gitignore`. Sus pruebas y los enlaces a esa carpeta solo existen en la copia local del proyecto.
- Las cifras de las secciones 2 y 10 provienen de ejecutar las tres suites completas el 28 de septiembre de 2026 en la máquina de desarrollo (Windows 10). No se midió cobertura con herramientas: el proyecto no tiene configurado ningún medidor.
- Las pruebas cuentan cada caso parametrizado como una prueba independiente, igual que lo informan pytest, Vitest y Gradle.
- El 7 de octubre de 2026 se agregó el generador de preliminares de factura con 457 pruebas del backend (353 unitarias en 6 archivos y 104 de integración en 2 archivos), descritas en la sección 4.4 y en [Preliminares de factura](16-preliminares-de-factura.md). Ese día se volvió a ejecutar la suite completa del backend (sección 10); las tablas de las secciones 2, 4.1 y 5.2 conservan las cifras del 28 de septiembre y las novedades se indican junto a ellas. Las suites de la web y de Android no se volvieron a ejecutar.
- También el 7 de octubre de 2026, con el arreglo del error 500 de "Mi empresa" (una cuenta bancaria de 54 caracteres no entraba en `varchar(40)`), se agregaron 110 pruebas del backend (58 unitarias en `test_largos_perfil_negocio.py` y 52 de integración en `test_api_mi_empresa.py` y `test_migracion_cuenta_bancaria.py`; 2 de ellas solo corren contra PostgreSQL) y 13 de la web (`perfilNegocio.test.ts`). Con las correcciones finales de ese arreglo (el CCI viejo que bloqueaba el guardado, los errores junto a cada campo, el carácter nulo que seguía dando 500, los topes del PDF en "Mi empresa" y el CCI "---" que se borraba sin avisar) se sumaron 42 pruebas del backend (28 unitarias y 14 de integración; una más solo corre contra PostgreSQL) y 10 de la web (7 en `perfilNegocio.test.ts` y 3 en `preliminares.test.ts`). Se describen en las secciones 4.5, 5.2 y 7.2; las suites del backend y de la web se volvieron a ejecutar (sección 10).

Documentos relacionados: la organización interna del backend está en [Documentación técnica del backend](06-backend.md); el funcionamiento del asistente que prueban las suites de voz está en [Asistente Sia](08-asistente-sia.md); las reglas de negocio que verifican las pruebas de integración, en [Modelo de datos](05-modelo-de-datos.md).

---

## 2. Resumen del estado actual

| Componente | Pruebas automatizadas | Última ejecución | Análisis estático | Puerta automática antes de producción |
|---|---|---|---|---|
| Backend (FastAPI, Python) | 1 203 pruebas pytest en 25 archivos: 971 unitarias (18 archivos) y 232 de integración de la API (7 archivos) | 1 142 aprobadas, 61 marcadas como defecto conocido (`xfail` estricto), 0 fallidas; unos 47 s. La integración también se validó contra PostgreSQL 16 (sección 10) | Ruff configurado; no se ejecuta en ningún flujo automático | Construcción de la imagen Docker y `alembic upgrade head` al arrancar el contenedor |
| Frontend web (React, TypeScript) | 243 pruebas Vitest en 10 archivos | 241 aprobadas y 2 `it.fails` que documentan defectos; 0 fallidas; unos 7 s | TypeScript en modo estricto (`tsc -b`) | `npm run build` falla ante cualquier error de tipos |
| App Android (Kotlin, Compose) | 243 pruebas JVM en 14 clases (13 con contenido real y 1 plantilla) y 1 prueba instrumentada de plantilla | 240 aprobadas, 3 ignoradas con `@Ignore("BUG: ...")`, 0 fallidas | Compilador de Kotlin; estilo `kotlin.code.style=official` | Ninguna: compilación y distribución manuales |
| Integración continua | No existe (no hay `.github/`, `.gitlab-ci.yml` ni `.pre-commit-config.yaml`) | No aplica | No aplica | No aplica |

En total hay **1 597 pruebas automatizadas**. De ellas, 1 531 pasan y 66 están marcadas a propósito porque reproducen **28 defectos reales** del código de producción que todavía no se corrigen (sección 11). Una regla común a las tres plataformas es que una prueba que descubre un defecto no se debilita: se deja con la aserción correcta y marcada como defecto conocido, para que la corrección la haga pasar.

Al 7 de octubre de 2026 el backend reúne 1 685 pruebas pytest en 33 archivos (1 349 unitarias en 24 archivos y 336 de integración en 9): las 457 de las preliminares de factura y 25 casos más en archivos existentes (7 en `test_agente_helpers.py`, 2 en `test_contrato_herramientas.py`, que se parametriza con la lista de herramientas, y 16 en `test_prompts.py`, que verifican que el modo voz no recibe las reglas ni la herramienta de las preliminares). En su ejecución de ese día, 1 624 aprobaron, 61 siguen marcadas como defecto conocido y ninguna falló. Con las pruebas del arreglo de "Mi empresa" y sus correcciones finales, el backend llega a 1 837 pruebas en 36 archivos (1 435 unitarias en 25 archivos y 402 de integración en 11): 1 773 aprobadas, 61 marcadas, 3 omitidas con SQLite (las que solo corren contra PostgreSQL) y 0 fallidas.

Las pruebas se concentran en:

- las reglas de negocio con dinero (reparto de gastos compartidos, tarifas, calendario, dashboard, sueldo del chofer);
- la seguridad de la API (sesión, CSRF y aislamiento entre usuarios);
- el asistente Sia sin llamar a ningún modelo (contrato de herramientas, prompts, cliente HTTP de los modelos, cierre del turno de voz);
- el contrato entre plataformas (DTO de Android, cliente HTTP de la web y catálogos compartidos).

Siguen sin pruebas la interfaz de usuario (componentes React, pantallas Compose y ViewModels), los WebSocket, la generación de documentos e informes (salvo el PDF de las preliminares de factura) y las migraciones de base de datos, salvo la de la cuenta bancaria (sección 14).

---

## 3. Backend: organización y salvaguardas

### 3.1 Configuración

La configuración está en [pyproject.toml](../Backend/pyproject.toml):

```toml
[project.optional-dependencies]
dev = [
    "ruff>=0.8.0",
    "pytest>=8.3.0",
    "pytest-asyncio>=0.24.0",
    "httpx>=0.28.0",
    # Pruebas de integración de la API con SQLite en memoria (sin Postgres).
    "aiosqlite>=0.20.0",
    # Base de zonas horarias para Windows (en Linux/Docker viene del sistema).
    "tzdata>=2024.1",
]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
```

- `asyncio_mode = "auto"` permite escribir pruebas y fixtures `async def` sin marcarlas con `@pytest.mark.asyncio`.
- `testpaths = ["tests"]` limita la recolección a `Backend/tests/`. Por eso los scripts de `Backend/scripts/` cuyo nombre empieza con `test_` no se ejecutan como parte de la suite (sección 6).
- `aiosqlite` es el controlador de la base SQLite en memoria de las pruebas de integración. `tzdata` aporta la base de zonas horarias que Python no trae en Windows y que necesita `ZoneInfo("America/Lima")` de [timezone.py](../Backend/src/bovapp/services/timezone.py).
- Las pruebas importan el paquete `bovapp`, por lo que requieren el paquete instalado en modo editable (`pip install -e ".[dev]"`).

### 3.2 Estructura de la carpeta

```text
Backend/tests/
├── conftest.py                     Salvaguarda común: entorno de prueba y red bloqueada
├── unit/                           971 pruebas sin base de datos ni red
│   ├── test_<módulo>.py            Un archivo por módulo o por regla de negocio
│   └── ...
└── integration/                    232 pruebas contra la app FastAPI real y SQLite en memoria (o PostgreSQL)
    ├── conftest.py                 Motor SQLite, app con get_db sustituido, usuarios y sesiones
    ├── ayudas_api_integracion.py   Sesión web con CSRF y atajos (crear bus, tarifa, día, gasto)
    └── test_api_<área>.py
```

No hay archivos `__init__.py`. pytest importa cada archivo de pruebas por su nombre base (modo `prepend`), así que **los nombres de archivo deben ser únicos en todo `Backend/tests/`**: dos `test_x.py` en carpetas distintas provocan un error de recolección. El módulo de ayudas no empieza con `test_`, de modo que pytest no lo recolecta, y el `conftest.py` de integración lo importa directamente.

### 3.3 Salvaguarda de `tests/conftest.py`

[Backend/tests/conftest.py](../Backend/tests/conftest.py) se ejecuta antes de que cualquier prueba importe `bovapp` y protege al desarrollador de tres riesgos: usar sus claves reales, escribir en el almacenamiento real y salir a internet.

| Protección | Cómo se logra | Qué evita |
|---|---|---|
| Claves de API ficticias | Fija `OPENAI_API_KEY`, `DEEPSEEK_API_KEY` y `ELEVENLABS_API_KEY` con valores falsos en `os.environ`. En pydantic-settings las variables de entorno pesan más que el archivo `.env`. | Que una prueba use las claves del `.env` del desarrollador y genere costos en OpenAI, DeepSeek o ElevenLabs. |
| Almacenamiento temporal | `STORAGE_BACKEND=local` y `STORAGE_LOCAL_BASE` apuntando a una carpeta creada con `tempfile.mkdtemp(prefix="bovapp-tests-")`; las credenciales de R2 quedan vacías. | Escribir en Cloudflare R2 o en la carpeta `Backend/data/`. |
| Autenticación de prueba | `AUTH_JWT_SECRET` propio de pruebas, cookies sin `Secure` ni dominio y sin administrador inicial (`BOOTSTRAP_ADMIN_*` vacíos). | Que el cliente HTTP de pruebas (`http://test`) no reenvíe las cookies, o que se cree un administrador con datos reales. |
| Red bloqueada | La fixture `sin_red` (automática, de alcance de sesión) reemplaza `socket.socket.connect` y `connect_ex`: solo se permiten conexiones a `127.0.0.1`, `::1` y `localhost`. | Cualquier conexión a un servicio externo: la prueba falla con "Red deshabilitada en las pruebas" en vez de salir a internet. |
| Base de datos de configuración inofensiva | `POSTGRES_HOST=127.0.0.1` y una contraseña falsa. | Que un camino de código que no esté aislado apunte a una base remota. |

La fixture `carpeta_almacenamiento` expone la carpeta temporal para las pruebas que necesitan escribir archivos reales (por ejemplo, el documento y la factura del usuario A en las pruebas de aislamiento). Este archivo no debe modificarse para "hacer pasar" una prueba: si un camino de código necesita un servicio externo, la prueba sustituye el cliente con `monkeypatch` o ese camino no se prueba.

### 3.4 Convenciones de las pruebas

- **Comportamiento real.** Cada prueba verifica entradas, salidas y efectos (filas en la base, cabeceras HTTP, textos que ve u oye el usuario), no la implementación. Se evitan las pruebas tautológicas que vuelven a calcular lo mismo que la función.
- **Determinismo.** "Hoy" se congela con `monkeypatch` (`today_lima`, `_now_utc` o una subclase de `datetime`), las fechas son fijas y no hay esperas reales: el backoff del cliente de modelos usa un `sleep` falso.
- **Sin servicios externos.** Los modelos se reemplazan por clientes falsos (`FakeClient`, `httpx.MockTransport` o funciones en memoria); el OCR y la lectura de archivos, por funciones que devuelven datos fijos.
- **Defectos conocidos.** Una prueba que revela un defecto se marca con `@pytest.mark.xfail(strict=True, reason="BUG: ...")` y conserva la aserción correcta. Como el modo es estricto, cuando alguien corrija el defecto la prueba pasará a `XPASS` y la suite fallará hasta que se quite la marca. Así la marca no puede quedar olvidada.
- **Idioma.** Nombres de pruebas y docstrings en español neutro; cada archivo empieza con un docstring que explica qué cubre.

---

## 4. Backend: pruebas unitarias

### 4.1 Inventario

Todas están en [Backend/tests/unit](../Backend/tests/unit/). No usan base de datos: cuando el código recibe una sesión de SQLAlchemy, se le pasa una sesión falsa en memoria que devuelve datos fijos y, en varios casos, falla si alguien intenta escribir.

| Archivo | Pruebas | Con defecto (`xfail`) | Módulo bajo prueba | Qué cubre |
|---|---|---|---|---|
| [test_seguridad.py](../Backend/tests/unit/test_seguridad.py) | 59 | 5 | [security.py](../Backend/src/bovapp/services/security.py) | Hash bcrypt (sal distinta, tildes, límite de 72 bytes, hashes corruptos); JWT de acceso y de renovación (8 horas; 7 o 30 días según "mantener sesión"), expiración, firma alterada, otro secreto, HS512, `alg: none`, tipo cruzado y `sub` inválido; CSRF de doble envío; parámetros de las cookies y la cabecera `Set-Cookie` real de Starlette. |
| [test_zona_horaria.py](../Backend/tests/unit/test_zona_horaria.py) | 40 | 0 | [timezone.py](../Backend/src/bovapp/services/timezone.py) | `now_lima` y `today_lima` con el reloj congelado (a las 20:00 del 28 en Lima ya es 29 en UTC), cambios de mes y de año, ausencia de horario de verano; `date_context` con "setiembre", "miércoles", "sábado", años bisiestos (2024, 2000 y 2100) y el "ayer" del 1 de enero y del 1 de marzo. |
| [test_http_utils.py](../Backend/tests/unit/test_http_utils.py) | 27 | 3 | [http_utils.py](../Backend/src/bovapp/api/http_utils.py) | `content_disposition`: nombres ASCII, `inline` frente a `attachment`, tildes y eñes en NFC y NFD, comillas y barras invertidas, nombres vacíos, cabecera siempre ASCII y aceptada por una respuesta de Starlette. |
| [test_tts_texto.py](../Backend/tests/unit/test_tts_texto.py) | 89 | 26 | [tts.py](../Backend/src/bovapp/services/tts.py) (solo funciones puras) | `numbers_to_spoken`: montos, céntimos, miles y millones, formatos de "S/", fechas `dd/mm`, `dd/mm/aaaa` y `aaaa-mm-dd`, porcentajes y una frase típica de Sia con código de bus. `humanize_for_voice`: limpieza de markdown. No llama a ElevenLabs. |
| [test_configuracion.py](../Backend/tests/unit/test_configuracion.py) | 45 | 0 | [config.py](../Backend/src/bovapp/config.py) | Valores por defecto, parseo de booleanos, enteros y lista CORS, errores de validación, URLs derivadas y prioridad argumento > entorno > `.env` con un `.env` temporal. Nunca lee el `.env` real. |
| [test_sueldo_semana.py](../Backend/tests/unit/test_sueldo_semana.py) | 19 | 0 | [payroll.py](../Backend/src/bovapp/services/payroll.py) | Semana de pago de lunes a sábado (el domingo pertenece a la semana que acaba de cerrar), cruces de mes y de año; `compute_week` con valores por defecto 90 y 15, un S/ 0 configurado que se respeta, adelantos que se restan y saldo negativo; revisión de las consultas (solo ese bus, ese usuario, días trabajados y la categoría `adelanto_sueldo`). |
| [test_reparto_y_categorias.py](../Backend/tests/unit/test_reparto_y_categorias.py) | 105 | 0 | [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py) | Reparto equitativo en céntimos exactos, normalización de categorías (mayúsculas, tildes, plurales y sinónimos), fechas y alcances; rechazo de montos menores o iguales a 0 y de repartos inválidos en `dry_run`; que `dry_run` nunca escribe; que `execute_tool` pasa `dry_run` a las herramientas de escritura del flujo de voz. |
| [test_avisos_vencimiento.py](../Backend/tests/unit/test_avisos_vencimiento.py) | 79 | 1 | [notifications_scheduler.py](../Backend/src/bovapp/services/notifications_scheduler.py) | Tipo y severidad del aviso según los días restantes (vencido, ventana de 45 días, sin aviso), textos "hoy", "mañana", "en N días", "hace N días" y la etiqueta del bus, de los buses o de toda la flota. |
| [test_vencimiento_fechas.py](../Backend/tests/unit/test_vencimiento_fechas.py) | 65 | 0 | [document_expiry_extractor.py](../Backend/src/bovapp/services/document_expiry_extractor.py) | Validación de fechas ISO (entre el año 2000 y hoy más 50 años), JSON tolerante, extracción con un modelo falso, regla de confianza (solo "high" y "medium" guardan la fecha), `UPDATE` condicional que respeta una fecha puesta por el usuario y respaldo con OCR para PDF escaneados. |
| [test_facturas_helpers.py](../Backend/tests/unit/test_facturas_helpers.py) | 111 | 8 | [services/invoices.py](../Backend/src/bovapp/services/invoices.py) y [api/invoices.py](../Backend/src/bovapp/api/invoices.py) | Tipo de archivo por MIME o extensión; lectura de XML UBL 2.1 de SUNAT (serie, número, emisor, total, líneas, BOM, latin-1, XML roto); limpieza de la salida del modelo de visión (RUC, fechas peruanas, montos con "S/"); categoría sugerida; registro de una factura como gasto o como ingreso con sus validaciones. |
| [test_reclassify.py](../Backend/tests/unit/test_reclassify.py) | 18 | 0 | [reclassify.py](../Backend/src/bovapp/services/reclassify.py) | Nombre del documento que nace de una factura, nombre de archivo de la factura que nace de un documento y archivos que acepta Facturas. |
| [test_reclasificacion_nombres.py](../Backend/tests/unit/test_reclasificacion_nombres.py) | 29 | 0 | [reclassify.py](../Backend/src/bovapp/services/reclassify.py) | Casos adicionales: barras `/` y `\` en los nombres ("RT 15/03/2026"), viaje de ida y vuelta Documento, Factura y Documento, rutas con carpetas y nombres vacíos. |
| [test_agente_helpers.py](../Backend/tests/unit/test_agente_helpers.py) | 86 (93 al 7 de octubre) | 0 | [agent.py](../Backend/src/bovapp/services/agent.py) | Ayudantes del modo rápido de voz: rescate de preguntas por un monto, aviso de montos faltantes, formato de soles sin ".0", frase de confirmación de cada herramienta, fecha hablada, deduplicación de re-emisiones entre rondas y cuándo se puede cerrar una ronda sin volver a llamar al modelo. |
| [test_contrato_herramientas.py](../Backend/tests/unit/test_contrato_herramientas.py) | 72 (74 al 7 de octubre) | 0 | [tool_schemas.py](../Backend/src/bovapp/services/tool_schemas.py), [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py) y [agent.py](../Backend/src/bovapp/services/agent.py) | Cada herramienta declarada tiene ejecutor y viceversa; esquemas bien formados; categorías y alcances iguales a los enums del modelo; subconjunto de voz contenido en el total; `execute_tool` y el usuario por defecto; y que las herramientas con `dry_run` son exactamente las que confirma la app Android (lee `MUTATING_TOOLS` de `VoiceRecorderViewModel.kt`). |
| [test_prompts.py](../Backend/tests/unit/test_prompts.py) | 43 (59 al 7 de octubre) | 1 | [prompts.py](../Backend/src/bovapp/services/prompts.py) | Los cuatro prompts se arman sin marcadores sin reemplazar; fechas, "ayer" y límites del mes; reglas clave del modo voz y que no se filtran al chat web; nombre del usuario; que las herramientas que el prompt ordena llamar existen; ausencia de voseo con un detector que respeta los falsos positivos. |
| [test_llm_clients.py](../Backend/tests/unit/test_llm_clients.py) | 39 | 2 | [llm_clients.py](../Backend/src/bovapp/services/llm_clients.py) | Armado de la petición (`temperature` frente a `reasoning_effort`, `max_tokens` frente a `max_completion_tokens`), reintentos con backoff ante 429, 5xx y errores de red, códigos que no se reintentan, timeout reintentado una sola vez, sin clave no hay petición, errores en español y configuración de los clientes de OpenAI y DeepSeek. Usa `httpx.MockTransport`. |
| [test_quick_completeness.py](../Backend/tests/unit/test_quick_completeness.py) | 32 | 0 | [quick_completeness.py](../Backend/src/bovapp/services/quick_completeness.py) | Verificador de montos dichos frente a montos registrados en la voz (sección 4.2). |
| [test_quick_mode_recovery.py](../Backend/tests/unit/test_quick_mode_recovery.py) | 13 | 0 | `run_agent` de [agent.py](../Backend/src/bovapp/services/agent.py) en modo rápido | Cierre del turno de voz y ronda de recuperación con un modelo guionado (sección 4.3). |
| **Total** | **971** | **46** | | |

### 4.2 `test_quick_completeness.py`: verificador de completitud de la voz

Esta suite nace de un defecto real del 27 de septiembre de 2026: la frase "Apúntame 500 soles de combustible para el P2R y 62 soles de peajes" registraba solo el gasto de S/ 500 y el de S/ 62 se perdía sin aviso. El módulo [quick_completeness.py](../Backend/src/bovapp/services/quick_completeness.py) extrae los montos que el usuario dijo y los compara con los que el modelo registró; el mecanismo completo se explica en [Asistente Sia, secciones 8.8 y 8.9](08-asistente-sia.md).

| Grupo | Pruebas | Casos cubiertos |
|---|---|---|
| Extracción de montos (`extract_money_mentions`) | 13 | Los dos montos del defecto original; montos con rubro sin la palabra "soles" ("62 de peajes"); alias y placas que no cuentan (`P2R-732`, "P 2 R"); fechas y horas; la tarifa solo cuenta si dice "soles"; cantidades, cuotas y porcentajes excluidos; formatos `S/ 45.50`, `S/500`, `S/.80`, `1,500`, "2 mil", "3 mil 500", "mil 500"; precios por unidad; totales anunciados; céntimos; repeticiones disfluentes. |
| Omisión de la verificación (`should_skip_check`) | 3 | Autocorrecciones ("no, eran...", "perdón"), órdenes de borrado, adjuntos (`[factura: 42]`) y un comando normal que no debe omitirse. |
| Cobertura como multiconjunto | 10 | Falta el segundo gasto; montos repetidos cuentan dos veces; tolerancia de céntimos; partes de un gasto compartido; `mark_day` y `change_tarifa`; una previsualización con error no cubre nada; formato `S/ 62`, `S/ 62.50`, `S/ 1,500`. |
| Falsos positivos por aritmética y autocorrecciones locales | 6 | Total igual a la suma de las partes, precio por cantidad ("2 llantas de 600"), montos fusionados, expresiones peruanas de autocorrección ("más bien", "me confundí", "mejor pon"). |

### 4.3 `test_quick_mode_recovery.py`: cierre del turno de voz en `run_agent`

Prueba el comportamiento del agente en modo rápido (el que usa la app Android) cuando la verificación de completitud detecta montos faltantes y ejecuta una ronda de recuperación. Aísla `run_agent` de todo lo externo:

```mermaid
flowchart LR
    P["Prueba pytest async"] --> R["agent.run_agent con quick_mode=True"]
    R --> C["FakeClient: respuestas guionadas del modelo"]
    R --> E["execute_tool simulado: registra nombre y dry_run"]
    R --> F["_fleet_context simulado: sin flota"]
    R --> S["agent_prompt simulado: prompt fijo"]
    R --> Q["quick_completeness: código real"]
    R --> K["cierre y recuperación del agente: código real"]
```

Sus 13 pruebas verifican que la ronda extra recupera el S/ 62 y que no hay llamada extra cuando no falta nada; que se descartan las re-emisiones; que una recuperación que solo responde texto, que agota el tiempo o que falla con `LLMError` conserva la tarjeta y agrega el aviso "mencionaste S/ 62 y no lo anoté aparte"; que dos gastos idénticos dichos en la misma frase se registran ambos; que una previsualización con error no llega al cliente; y que una autocorrección o la tarifa de un día trabajado no disparan avisos falsos.

La prueba `test_recuperacion_nunca_ejecuta_deletes` protege una propiedad de seguridad del diseño: en voz, las herramientas `delete_*` y `set_*_note` no admiten `dry_run` y se ejecutarían de verdad. El código refuerza la misma propiedad con una aserción que se evalúa al importar [agent.py](../Backend/src/bovapp/services/agent.py), y `test_contrato_herramientas.py` comprueba además que `_RECOVERABLE_TOOLS` está contenido en las herramientas con `dry_run`:

```python
_RECOVERABLE_TOOLS = frozenset({"register_expense", "register_extra_income", "change_tarifa"})
assert _RECOVERABLE_TOOLS <= _DRY_RUN_AWARE_TOOLS
```

### 4.4 Pruebas de las preliminares de factura (7 de octubre de 2026)

Estos archivos se agregaron con el generador de preliminares de factura, después del inventario de la sección 4.1. Ninguna de sus pruebas está marcada como defecto conocido. Todas usan datos ficticios (los PDF reales del negocio contienen datos tributarios y bancarios) y reproducen los dos ejemplos reales con montos equivalentes.

| Archivo | Pruebas | Módulo bajo prueba | Qué cubre |
|---|---|---|---|
| [test_preliminares_letras.py](../Backend/tests/unit/test_preliminares_letras.py) | 78 | [letras.py](../Backend/src/bovapp/services/preliminares/letras.py) | Monto en letras: unidades, decenas, centenas, miles, millones, apócopes, tildes, céntimos y redondeo. |
| [test_preliminares_calculo.py](../Backend/tests/unit/test_preliminares_calculo.py) | 78 | [calculo.py](../Backend/src/bovapp/services/preliminares/calculo.py) y [modelo.py](../Backend/src/bovapp/services/preliminares/modelo.py) | IGV, detracción y su umbral, neto, contado, vencimiento el mismo día del mes siguiente (finales de mes y años bisiestos), `dias_credito`, `fecha_vencimiento`, cuotas (con 2 decimales como máximo, para que sumen el neto al céntimo), porcentaje de detracción con 2 decimales como máximo (el impreso es el del cálculo), el campo `formato`, tope del importe, cuenta de detracciones y validación estricta con mensajes en español. |
| [test_preliminares_descripcion.py](../Backend/tests/unit/test_preliminares_descripcion.py) | 68 | [descripcion.py](../Backend/src/bovapp/services/preliminares/descripcion.py) | Plantilla de la descripción, número de semana sin domingos o con las semanas del pedido, semanas seguidas que pueden cruzar el año y rangos escritos a mano junto con las semanas. |
| [test_preliminares_pdf.py](../Backend/tests/unit/test_preliminares_pdf.py) | 38 | [render_pdf.py](../Backend/src/bovapp/services/preliminares/render_pdf.py) y [cli.py](../Backend/src/bovapp/services/preliminares/cli.py) | Formato `factura_sunat` (abriendo el PDF con PyMuPDF), elección del formato, `texto_pdf` (cada emoji es un solo "?") y línea de comandos. |
| [test_preliminares_pdf_sunat.py](../Backend/tests/unit/test_preliminares_pdf_sunat.py) | 62 | [render_preliminar_sunat.py](../Backend/src/bovapp/services/preliminares/render_preliminar_sunat.py) | Formato `preliminar_sunat` ajustado a A4, con propiedades en lugar de coordenadas fijas: márgenes de 1 cm, la preliminar habitual en una hoja sin hueco grande abajo, letra y altos de sección iguales a los del portal por `ESCALA`, columnas medidas a la letra nueva sin choques; fuentes incrustadas, textos y marcas que no deben aparecer; variantes; con más contenido que lo habitual (tres ítems, una descripción de 12 renglones, una observación de 500 caracteres, 19 o 36 cuotas) la letra se achica en vez de pasar a otra hoja, nunca por debajo de la impresión original; textos al máximo con 24 o 36 cuotas en dos hojas; números largos de Cantidad y Valor Unitario sin partir; 200 ítems en varias páginas; un receptor que llena la primera hoja; textos larguísimos que no se salen de su caja (cada palabra se revisa con `get_text("rawdict")`, con las medidas de la escala de cada página) y que `ancho` mide igual que PyMuPDF. |
| [test_preliminares_bovapp.py](../Backend/tests/unit/test_preliminares_bovapp.py) | 29 | [preliminares_bovapp.py](../Backend/src/bovapp/services/preliminares_bovapp.py) | Reglas de la integración sin base de datos: resolución del rango (y el año que no es el de las fechas), monto escrito a mano, plazo por defecto y argumentos de la herramienta de Sia (un monto ambiguo como "9.780" se rechaza). |
| **Total** | **353** | | |

La integración de la API se prueba en [test_api_preliminares.py](../Backend/tests/integration/test_api_preliminares.py) (sección 5.2). El detalle de lo que cubre cada archivo está en [Preliminares de factura](16-preliminares-de-factura.md), sección 10.

### 4.5 Pruebas de los largos de "Mi empresa" (7 de octubre de 2026)

Origen: en producción, `PUT /api/business/profile` respondía 500 (`StringDataRightTruncationError`) al guardar una cuenta bancaria "<banco> <número>" de 54 caracteres, porque la columna era `varchar(40)` y la API no validaba el largo. Ninguna prueba está marcada como defecto y todas usan datos ficticios.

| Archivo | Pruebas | Módulo bajo prueba | Qué cubre |
|---|---|---|---|
| [test_largos_perfil_negocio.py](../Backend/tests/unit/test_largos_perfil_negocio.py) | 86 | [api/business.py](../Backend/src/bovapp/api/business.py), [api/validacion.py](../Backend/src/bovapp/api/validacion.py), [main.py](../Backend/src/bovapp/main.py), [schemas/preliminar.py](../Backend/src/bovapp/schemas/preliminar.py) y la cadena de migraciones | `BusinessProfileUpdate` admite en cada texto exactamente su largo máximo: el de su columna (lo lee del modelo) y, en razón social, dirección, ciudad y provincia, el del PDF de la preliminar, igual que `EmisorActualizar` y el modelo `Emisor`; vacío es `null`; el carácter nulo y otros caracteres de control dan 422 (también en `EmisorActualizar`); RUC, DNI y CCI con mensajes claros; `EmisorActualizar` nunca admite más que la columna donde se guarda cada campo; `normalizar_cci` (20 dígitos con o sin espacios y guiones, superíndices que no cuentan como dígitos, "---" es un error y no un borrado); las frases en español de los 422; `es_texto_demasiado_largo` y `es_caracter_no_valido` con la cadena de excepciones real de SQLAlchemy y asyncpg, los SQLSTATE `22001` y `22021` de otro driver y otros errores que no se confunden; `emisor_para_pdf`, que explica con los nombres de la pantalla un dato guardado que no entra en el PDF; y que la cabeza de las migraciones es `e8c2f4a6b971`, sobre `b6d4f2a8c913`, con 21 revisiones. |

La integración está en [test_api_mi_empresa.py](../Backend/tests/integration/test_api_mi_empresa.py) y [test_migracion_cuenta_bancaria.py](../Backend/tests/integration/test_migracion_cuenta_bancaria.py) (sección 5.2).

---

## 5. Backend: pruebas de integración de la API

### 5.1 Infraestructura

Las pruebas de [Backend/tests/integration](../Backend/tests/integration/) levantan la aplicación FastAPI real (`bovapp.main.app`) y la recorren por HTTP como lo harían la web o la app Android, sin PostgreSQL ni servicios externos. La infraestructura está en [integration/conftest.py](../Backend/tests/integration/conftest.py):

```mermaid
flowchart LR
    T["Prueba pytest async"] --> S["SesionWeb: cookies + X-CSRF-Token"]
    S --> H["httpx.AsyncClient con ASGITransport"]
    H --> A["bovapp.main.app real (sin lifespan)"]
    A --> D["get_db sustituido"]
    D --> Q["SQLite en memoria (aiosqlite, StaticPool, claves foráneas activas)"]
    T --> DB["Sesión directa para sembrar o revisar filas"]
    DB --> Q
```

- **Base nueva por prueba.** La fixture `motor` crea un motor `sqlite+aiosqlite` en memoria con `StaticPool` (todas las sesiones comparten una conexión), activa `PRAGMA foreign_keys=ON` para que `ON DELETE CASCADE` y `SET NULL` se comporten como en PostgreSQL y crea las tablas con `Base.metadata.create_all`. Cada prueba empieza con las tablas vacías.
- **Tipos de PostgreSQL.** `JSONB` se compila como `JSON` en SQLite; el UUID de PostgreSQL se adapta solo.
- **La app real.** La fixture `app` reemplaza la dependencia `bovapp.db.get_db` con `app.dependency_overrides`, usando un `async_sessionmaker` con `expire_on_commit=False`, igual que `SessionLocal` de producción.
- **Sin procesos de fondo.** `ASGITransport` no ejecuta el lifespan: no arrancan los planificadores ni se crea el administrador inicial.
- **Sesiones reales.** `crear_usuario` guarda un usuario con contraseña bcrypt (4 rondas para que la suite sea rápida; `verify_password` de producción lo verifica igual porque las rondas van dentro del hash) y `iniciar_sesion` hace el login real por `POST /api/auth/login`. `usuario_a` y `usuario_b` son dos cuentas independientes con su propia sesión. Una prueba usa `hash_password` de producción (12 rondas) para cubrir también ese camino.
- **Errores 500 visibles.** Por defecto una excepción no controlada de la app se propaga a la prueba con su traza. La fixture `sesion_tolerante` copia una sesión en un cliente que recibe los 500 como respuesta; la usan las pruebas que documentan defectos de ese tipo.
- **Ayudas.** [ayudas_api_integracion.py](../Backend/tests/integration/ayudas_api_integracion.py) define `SesionWeb`, que agrega la cabecera CSRF en las mutaciones, y atajos para crear buses, tarifas, días trabajados, gastos e ingresos y para leer el calendario y el dashboard.
- **Determinismo.** `today_lima` se congela con `monkeypatch` en `bovapp.api.tarifas` (2026-03-15) y en el planificador de notificaciones; las marcas de tiempo de los avisos se fijan de forma explícita.

### 5.2 Inventario

| Archivo | Pruebas | Con defecto (`xfail`) | Qué cubre |
|---|---|---|---|
| [test_api_autenticacion.py](../Backend/tests/integration/test_api_autenticacion.py) | 39 | 0 | Login web (credenciales correctas e incorrectas, cookies `bov_access` y `bov_refresh` httpOnly, `bov_csrf` legible, duración según `remember_me` calculada desde la configuración); `GET /api/auth/me` con tokens vencidos, de otro tipo o de un usuario borrado; renovación con rotación del CSRF y rechazo de un token vencido; cierre de sesión; login y renovación móvil con `Bearer`; CSRF de doble envío (403 sin cabecera, con cabecera distinta o sin cookie) y la excepción del `Bearer`; alta de usuarios reservada al superadmin. |
| [test_api_aislamiento.py](../Backend/tests/integration/test_api_aislamiento.py) | 61 | 1 | El usuario A tiene bus, tarifa, día trabajado, gasto, ingreso, factura, documento con carpeta y aviso. El usuario B no ve nada de A en listados, calendario, dashboard ni sueldo; recibe 404 al leer, editar o borrar cada recurso de A (y A recibe 200 en la misma ruta, lo que demuestra que el 404 viene del aislamiento); no puede colgar datos propios de recursos de A ni por la API web ni por `POST /api/voice/confirm`, y se comprueba en la base que no quedó ninguna fila. |
| [test_api_buses_tarifas_calendario.py](../Backend/tests/integration/test_api_buses_tarifas_calendario.py) | 41 | 7 | Colores automáticos, unicidad y validaciones de buses; tarifas con `POST /api/tarifas/change` (un cambio desde una fecha no altera los días anteriores, un rango intermedio parte la tarifa en dos, los días de tarifa propia se preservan); propagación de la tarifa oficial del mes; totales del calendario (ingresos por tarifa, pérdida potencial, ingresos extra, gastos, ganancia y días de relleno); que el cambio de un bus no toca a otro. |
| [test_api_gastos_ingresos.py](../Backend/tests/integration/test_api_gastos_ingresos.py) | 45 | 7 | Gasto de un bus, extracurricular y compartido (partes que deben sumar el total, reparto equitativo en céntimos de la confirmación de voz); validaciones de monto, descripción, categoría y reparto; edición y borrado; ingresos extra; efecto en el calendario y en el dashboard (ganancia bruta, gastos por bus, gastos generales, ranking y desglose por categoría, con y sin filtro de buses). |
| [test_api_sueldo.py](../Backend/tests/integration/test_api_sueldo.py) | 20 | 0 | `GET /api/payroll/week`: límites de la semana y cruce de mes; solo cuentan los días, viajes y adelantos de ese bus y esa semana; valores por defecto 90 y 15 y un S/ 0 configurado que se respeta; saldo negativo; un adelanto compartido o movido a otro bus deja de descontarse. |
| [test_notificaciones_servicio.py](../Backend/tests/integration/test_notificaciones_servicio.py) | 20 | 0 | `reconcile_user_notifications` contra la base: avisos "por vencer" y "vencido", idempotencia, actualización de textos al día siguiente, borrado si el documento se renueva o se borra, un aviso descartado no se recrea salvo que el documento se edite o cambie de tipo, aislamiento entre usuarios y el mismo ciclo por la API (`/reconcile`, `DELETE`). |
| [test_api_reclasificacion.py](../Backend/tests/integration/test_api_reclasificacion.py) | 6 | 0 | Mover un archivo entre Documentos y Facturas por la API: ida y vuelta que conserva nombre (aunque tenga "/"), vencimiento, carpeta y buses; segunda llamada sobre el mismo documento (404); duplicado sin `remove_source` (no se toca nada) y con `remove_source=true` (el documento se quita y sus datos quedan en la factura existente sin pisar los que ya tenía); aislamiento entre usuarios. El OCR y la detección de vencimientos se reemplazan por dobles. |
| **Total** | **232** | **15** | |

El 7 de octubre de 2026 se agregó [test_api_preliminares.py](../Backend/tests/integration/test_api_preliminares.py), hoy con 95 pruebas y ninguna marcada como defecto: la API de preliminares de factura completa, la generación desde el calendario (viajes principales e internos, por fechas o por semanas, rango por días trabajados, placas en el orden de la flota, vencimiento, también el mes siguiente pedido desde Sia, y monto escrito a mano), errores que no consumen número, aislamiento entre usuarios, la herramienta de Sia, los choques de correlativo y la re-descarga desde el chat (también la de una preliminar guardada que ya no se puede dibujar: 422, y 404 en el chat, nunca 500). Ese mismo día se agregó [test_api_preliminares_vista_previa.py](../Backend/tests/integration/test_api_preliminares_vista_previa.py), con 9 pruebas: la vista previa del PDF (a mano y desde el calendario) sin número, sin guardar ni consumir el correlativo, con los mismos montos y los mismos errores que la generación, y con sesión, CSRF y aislamiento entre usuarios. Con los dos, la integración suma 336 pruebas en 9 archivos.

También el 7 de octubre de 2026, con el arreglo del 500 de "Mi empresa", se agregaron [test_api_mi_empresa.py](../Backend/tests/integration/test_api_mi_empresa.py), con 64 pruebas (14 de ellas de las correcciones finales), y [test_migracion_cuenta_bancaria.py](../Backend/tests/integration/test_migracion_cuenta_bancaria.py), con 2; ninguna está marcada como defecto. El primero recorre `PUT /api/business/profile`: la cuenta bancaria de 54 caracteres se guarda, cada texto admite el largo de su columna y uno más da 422 con el campo y el máximo en español, el CCI con espacios y guiones se guarda con sus 20 dígitos y uno de 18 dígitos se rechaza, RUC y DNI, JSON roto, cuerpo ausente y varios errores a la vez; `PUT /api/preliminares/emisor` con textos largos (422 sin tocar el perfil) y vacíos; y la defensa general de `main.py`, con el error de PostgreSQL simulado (422 con el mensaje claro, registro sin los valores y la app que sigue funcionando) y otros errores de la base que siguen siendo 500. Las correcciones finales agregan: un CCI viejo inválido guardado no impide guardar la cuenta bancaria si no se reenvía; el CCI "---" da 422 y no borra el guardado; el carácter nulo da 422 en "Mi empresa" y en `PUT /api/preliminares/emisor`, y el 22021 simulado da 422 por la defensa general; con cada dato compartido en su máximo, `/api/preliminares/calcular` funciona; y un perfil viejo con una razón social de 230 caracteres hace que `/calcular` explique qué corregir y dónde. El segundo ejecuta el `downgrade` de la migración `e8c2f4a6b971` con una cuenta de más de 40 caracteres y comprueba que se detiene sin tocar los datos. Tres pruebas solo corren con `BOVAPP_TEST_DATABASE_URL`: las que provocan los errores reales de PostgreSQL por la API (el texto demasiado largo, sin guardar nada, y el carácter nulo en `PATCH /api/buses/{id}`) y la que baja y sube la columna entre `varchar(40)` y `varchar(120)` dentro de una transacción que se deshace. Con ellos, la integración suma 402 pruebas en 11 archivos y `business` queda cubierto también en la edición del perfil.

Las pruebas de integración usan las rutas de 18 de los 27 routers: `auth`, `buses`, `tarifas`, `records`, `expenses`, `extra-incomes`, `calendar`, `monthly-notes`, `monthly-rates`, `payroll`, `dashboard`, `notifications`, `voice` (solo `/confirm`), `invoices` y `library` en su parte de lectura, aislamiento y reclasificación entre Documentos y Facturas, `preliminares` completo, y `documents` y `business` solo en la re-descarga de una preliminar y la lectura del perfil que hacen las pruebas de preliminares.

### 5.3 Límites de SQLite frente a PostgreSQL

SQLite en memoria permite que la suite corra en segundos y sin Docker, pero no es PostgreSQL. Lo que una prueba verde **no** garantiza:

| Aspecto | En PostgreSQL (producción) | En SQLite de pruebas | Consecuencia |
|---|---|---|---|
| Esquema | Lo crean las 21 migraciones de Alembic | Lo crea `Base.metadata.create_all` desde los modelos | Las migraciones no se prueban, salvo `e8c2f4a6b971` (su `downgrade` se ejecuta sobre la base de la prueba; el cambio de tipo, solo con PostgreSQL). Los objetos que solo existen en una migración, como el índice único parcial de notificaciones (`postgresql_where="dismissed_at IS NULL"`), no están presentes. |
| Longitud de texto | `String(200)` rechaza valores más largos | No se comprueba la longitud | Un texto demasiado largo pasa en SQLite. Por eso el defecto del título de aviso de más de 200 caracteres se prueba como unitario (B-07). El 500 de "Mi empresa" (cuenta bancaria de 54 caracteres en `varchar(40)`) es de esta clase: `test_api_mi_empresa.py` simula el error de PostgreSQL con la misma cadena de excepciones que arma SQLAlchemy con asyncpg y, en modo PostgreSQL, lo provoca de verdad. |
| `Numeric(10, 2)` | Decimal exacto con límite de dígitos | Se guarda como punto flotante; el aviso de SQLAlchemy se silencia en el `conftest.py` | Con dos decimales los valores de las pruebas son exactos, pero no se detectaría un desbordamiento de dígitos ni un error de redondeo con más decimales. |
| Enumeraciones | Tipos `ENUM` nativos | Columnas de texto | Un valor fuera del enum que llegara a la base no sería rechazado por SQLite. |
| Fechas con zona horaria | `timestamptz` devuelve fechas con zona | Devuelve fechas sin zona | Las pruebas de notificaciones fijan las marcas de tiempo de forma explícita para no depender de esto. |
| `ilike` y mayúsculas | Mayúsculas y minúsculas Unicode | `lower()` de SQLite solo pliega ASCII | Una búsqueda con "Ñ" o letras con tilde en mayúscula puede comportarse distinto. |
| Bloqueos y concurrencia | `SELECT ... FOR UPDATE` y aislamiento de transacciones | `with_for_update()` se ignora y hay una sola conexión (`StaticPool`) | No se prueban condiciones de carrera ni el comportamiento concurrente. |
| `extract("year" / "month")` | Función nativa | SQLAlchemy la traduce a `strftime` | Funciona en ambas, pero el SQL generado es distinto. |

Ninguna prueba tuvo que omitirse por usar una consulta que SQLite no soporta. Para cubrir los límites anteriores, la recomendación 4 de la sección 15 propone una suite opcional contra PostgreSQL con las migraciones aplicadas.

---

## 6. Scripts manuales del backend

La carpeta [Backend/scripts](../Backend/scripts/) contiene scripts de mayo de 2026 que se usaron como pruebas de humo durante las primeras fases. No son pruebas de pytest aunque varios se llamen `test_*.py`: se ejecutan a mano (el docstring de `seed.py` indica `docker compose exec api python scripts/seed.py`); los `test_*.py` insertan `/app/src` en `sys.path`, es decir, asumen el contenedor, y los que usan HTTP apuntan a `http://localhost:8000`. Las pruebas de integración de la sección 5 cubren hoy lo que estos scripts verificaban de la autenticación y los buses, sin tocar una base real.

| Script | Qué hace | Estado según el código actual |
|---|---|---|
| [seed.py](../Backend/scripts/seed.py) | Borra buses, tarifas, registros diarios y gastos, y crea tres buses con tarifas, unos 90 días de registros y gastos aleatorios (`random.seed(42)`). | Incompatible con el código actual. Es anterior a la incorporación de usuarios, alcance de gastos, facturas y documentos, y sortea la categoría entre todos los valores de `ExpenseCategory`, que hoy incluye `adelanto_sueldo`, ausente de `RANGOS_MONTO`. Reproduciendo sin base de datos la secuencia aleatoria de la semilla 42, el cuarto gasto sorteado es de esa categoría, por lo que el script fallaría con `KeyError` cuando el borrado inicial ya está confirmado. No debe ejecutarse contra producción. |
| [test_auth_flow.py](../Backend/scripts/test_auth_flow.py) | Asegura un administrador de prueba y recorre login, `/me`, registro con y sin `X-CSRF-Token`, refresco, cierre de sesión y `/me` sin sesión. | Vigente en lo esencial, pero superado por `test_api_autenticacion.py`. Modifica usuarios de la base de datos. |
| [test_auth_with_buses.py](../Backend/scripts/test_auth_with_buses.py) | Login, listar y crear buses con y sin CSRF, y acceso sin sesión. | Vigente en lo esencial, pero superado por las pruebas de integración. |
| [test_business_profile.py](../Backend/scripts/test_business_profile.py) | `GET` y `PUT /api/business/profile` sin iniciar sesión y la herramienta `get_business_profile`. | Desactualizado: hoy esos endpoints exigen `get_current_user` y, el `PUT`, `require_csrf` ([business.py](../Backend/src/bovapp/api/business.py)). |
| [test_tools_documents.py](../Backend/scripts/test_tools_documents.py) | Invoca `confirm_data_for_document`, `generate_document` y `analyze_uploaded_pdf` con `execute_tool`. | Desactualizado: las dos primeras ya no están registradas como herramientas (un comentario en [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py) las declara obsoletas). El prompt web todavía las menciona (defecto B-12). |
| [test_upload_flow.py](../Backend/scripts/test_upload_flow.py) | Genera un PDF, lo sube a `/api/uploads/pdf` y consulta sus metadatos y texto. | Desactualizado: los endpoints de [uploads.py](../Backend/src/bovapp/api/uploads.py) exigen sesión y CSRF, y el script no inicia sesión. |
| `inspect_reports.py`, `inspect_template.py`, `map_template.py` | Análisis de las planillas Excel originales del negocio y de la plantilla de reportes. | Históricos y ligados a una máquina: usan rutas absolutas de Windows. |

---

## 7. Frontend web: pruebas con Vitest

### 7.1 Configuración

- **Herramienta.** Vitest 3.2 (`"vitest": "^3.2.7"` en `devDependencies`), que reutiliza el Vite 5 del proyecto. El script `"test": "vitest run"` de [package.json](../Frontend/package.json) ejecuta la suite una vez.
- **[vitest.config.ts](../Frontend/vitest.config.ts).** Entorno `node` (sin DOM ni renderizado de React), alias `@` hacia `src/` igual que [vite.config.ts](../Frontend/vite.config.ts), recolección de `tests/**/*.test.{ts,tsx}`, restauración automática de mocks, variables de entorno y globales entre pruebas, y **zona horaria fija** `process.env.TZ = "America/Lima"` para que las fechas locales den lo mismo en cualquier máquina.
- **Fuera del build.** Las pruebas viven en `Frontend/tests/`, fuera de `src/`, así que `tsc -b && vite build` no las compila. [tests/tsconfig.json](../Frontend/tests/tsconfig.json) existe solo para revisar sus tipos con `npx tsc --noEmit -p tests/tsconfig.json`.
- **Defectos conocidos.** Se marcan con `it.fails(...)` y conservan la aserción correcta: pasan mientras el defecto exista y fallarán cuando alguien lo corrija, lo que obliga a convertirlas en `it(...)`.

### 7.2 Inventario

| Archivo | Pruebas | Con defecto (`it.fails`) | Módulo bajo prueba | Qué cubre |
|---|---|---|---|---|
| [format.test.ts](../Frontend/tests/format.test.ts) | 27 | 0 | [lib/format.ts](../Frontend/src/lib/format.ts) | `formatSoles` (con el espacio de no separación U+00A0), etiquetas de mes en es-PE, relleno de la grilla del calendario, último día del mes con bisiestos, fecha ISO local, períodos del dashboard (`presetRange` con cruces de año y `previousPeriod`) y que la suite corre en la zona de Lima. |
| [documentsShared.test.ts](../Frontend/tests/documentsShared.test.ts) | 23 | 0 | [components/documents/shared.tsx](../Frontend/src/components/documents/shared.tsx) | Días hasta el vencimiento y etiqueta de vencimiento en los umbrales 0, ±1, 30/31 y 45/46 con el reloj congelado (`vi.useFakeTimers`), formato de fecha y tamaño, icono y color por extensión. |
| [invoicesShared.test.ts](../Frontend/tests/invoicesShared.test.ts) | 27 | 1 | [components/invoices/shared.tsx](../Frontend/src/components/invoices/shared.tsx) | Reparto equitativo en centavos (la suma siempre da el total), rebalanceo al editar la parte de un bus (vacío, texto no numérico o negativo), etiquetas de factura y de movimiento, formato de fecha y tamaño, catálogos. |
| [catalogs.test.ts](../Frontend/tests/catalogs.test.ts) | 13 | 1 | [gastos/shared.tsx](../Frontend/src/components/gastos/shared.tsx), [lib/busColors.ts](../Frontend/src/lib/busColors.ts), [dashboard/ExpensesBreakdown.tsx](../Frontend/src/components/dashboard/ExpensesBreakdown.tsx) | Categorías y alcances de gasto frente a los enums de [models/expense.py](../Backend/src/bovapp/models/expense.py); paleta de colores de bus frente a `BUS_COLOR_PALETTE` de [api/buses.py](../Backend/src/bovapp/api/buses.py) (mismo orden); etiquetas del gráfico "Gastos por categoría", invocando el componente como función, sin renderizar. |
| [authState.test.ts](../Frontend/tests/authState.test.ts) | 11 | 0 | [lib/authState.ts](../Frontend/src/lib/authState.ts) | La cookie viva `bov_csrf` tiene prioridad sobre el token en memoria y lo resincroniza; coincidencia exacta del nombre; cookie sin valor; aviso de sesión caída. |
| [apiClient.test.ts](../Frontend/tests/apiClient.test.ts) | 38 | 0 | [lib/api.ts](../Frontend/src/lib/api.ts) | Con `fetch` simulado: prefijo `/api`, `credentials: "include"`, CSRF solo en mutaciones, 401 que avisa una sola vez, 403, 409 con detalle, 500, 204, HTTP/2 sin `statusText`, error de red, subidas multipart sin `Content-Type` propio, conflictos 409 de `uploadDocument` y `moveInvoiceToDocuments`, query strings y `apiErrorMessage`. |
| [apiBase.test.ts](../Frontend/tests/apiBase.test.ts) | 7 | 0 | [lib/apiBase.ts](../Frontend/src/lib/apiBase.ts) | `buildWsUrl`: en producción el WebSocket va a `VITE_API_URL` (http a ws, https a wss, sin barra final); en desarrollo usa el origen de la página. |
| [chatAttachments.test.ts](../Frontend/tests/chatAttachments.test.ts) | 5 | 0 | [components/chat/ChatInput.tsx](../Frontend/src/components/chat/ChatInput.tsx) | `suggestAttachmentKind`: imágenes sugieren factura, ofimática sugiere documento, PDF y XML quedan neutros. |
| [preliminares.test.ts](../Frontend/tests/preliminares.test.ts) | 72 | 0 | [lib/preliminares.ts](../Frontend/src/lib/preliminares.ts) | Módulo Facturación: armado de la solicitud desde el formulario (calendario y a mano), validación de RUC, semanas y fechas fijadas, errores visibles solo tras pasar por el campo, "Usar como base" desde una preliminar guardada (por semanas y por fechas), borradores con claves de ítems únicas y exclusiones de ingresos. |
| [perfilNegocio.test.ts](../Frontend/tests/perfilNegocio.test.ts) | 20 | 0 | [lib/perfilNegocio.ts](../Frontend/src/lib/perfilNegocio.ts) y `LARGOS_EMISOR` de [lib/preliminares.ts](../Frontend/src/lib/preliminares.ts) | "Mi empresa" (7 de octubre de 2026): CCI con espacios y guiones que cuenta dígitos y no caracteres ("18/20 dígitos") y "---" como error, RUC y DNI con los mismos mensajes que el backend, `apiErrorMessage` con el 422 en español; el guardado que manda solo lo que cambió (un CCI viejo de 18 dígitos no bloquea la cuenta bancaria y se avisa junto al campo) y la mezcla con una recarga del servidor; `LARGOS_PERFIL` frente a las columnas de [business_profile.py](../Backend/src/bovapp/models/business_profile.py) y a los topes del PDF, `LARGOS_EMISOR` frente a `EmisorActualizar` e igual a "Mi empresa" en los campos que comparten. |
| **Total** | **243** | **2** | | |

Las pruebas no renderizan componentes ni páginas: no están instalados jsdom ni Testing Library. No hay ESLint ni Prettier.

---

## 8. App Android: pruebas JVM

### 8.1 Configuración

Definida en `Bovapp/app/build.gradle.kts` y `Bovapp/gradle/libs.versions.toml`:

| Elemento | Valor |
|---|---|
| Pruebas locales (JVM) | `testImplementation(libs.junit)`: JUnit 4.13.2 |
| Pruebas instrumentadas | `androidx.test.ext:junit` 1.3.0 y `espresso-core` 3.7.0; solo existe la plantilla |
| Librerías de apoyo | Ninguna adicional: no hay MockK, Mockito, Robolectric, `kotlinx-coroutines-test`, Turbine, `MockWebServer` ni `ui-test-junit4` de Compose. Las pruebas usan solo JUnit 4 y lo que ya trae la app (kotlinx.serialization, OkHttp, Retrofit y corrutinas). |
| Gradle | 8.12 (wrapper) con el JDK que incluye Android Studio (`jbr`) |

Como no hay librerías de dobles de prueba, se construyeron en el propio código de pruebas:

- **API falsa.** [testutil/TestDoubles.kt](../Bovapp/app/src/test/java/com/bova/Bovapp/testutil/TestDoubles.kt) implementa la interfaz Retrofit `BovApi` con `java.lang.reflect.Proxy`: registra cada llamada, lee los cuerpos con `okio.Buffer` y entrega las excepciones verificadas (por ejemplo `IOException` para simular "sin señal") a través de la continuación de la corrutina, igual que Retrofit. Sin ese detalle, Java las envolvería en `UndeclaredThrowableException` y el repositorio vería un error distinto al real.
- **`android.util.Log`.** [src/test/java/android/util/Log.java](../Bovapp/app/src/test/java/android/util/Log.java) reemplaza la clase solo en las pruebas: el `android.jar` de las pruebas unitarias lanza "Method ... not mocked" en cada llamada. Con el reemplazo se pueden probar los caminos que escriben en el log (frame de error del WebSocket, caída de la conexión, índice de escaneos dañado). No se empaqueta en el APK.
- **Contexto de Android.** Un `ContextWrapper` que solo redefine `getFilesDir()` hacia una carpeta temporal permite probar la persistencia de escaneos sin emulador.

### 8.2 Inventario

Las rutas son relativas a `Bovapp/app/src/test/java/com/bova/Bovapp/`.

| Clase | Pruebas | Ignoradas por defecto | Qué cubre |
|---|---|---|---|
| `FoundationUtilsTest` | 14 | 0 | Base compartida: `Money` (parseo, reparto, formato), `Dates` y `expiryLabel`, JSON de `NetworkModule.provideJson()`, errores de `apiCall`, filtros de gastos y nombre de archivo de `Content-Disposition`. |
| `data/api/ApiResultErrorsTest` | 33 | 1 | Mensaje en español por código HTTP y por forma del `detail` de FastAPI; `toApiException` con `Response.error` real (JSON, HTML de un proxy, cuerpo vacío); `userMessage()` de cada excepción; envoltura de `apiCall`; parseo tolerante de fechas e instantes; cuerpos multipart y de texto. |
| `data/api/DtoContractTest` | 28 | 0 | Contrato de los DTO con respuestas realistas del backend (Decimal como texto, fechas con zona, campos extra) usando la misma configuración de JSON que Retrofit; cuerpos que envía la app (nulls omitidos, montos como texto). |
| `data/voice/ChatWsClientFramesTest` | 17 | 0 | WebSocket de Sia: frames `ack`, `assistant_ack`, `tool_call` y `assistant_message` con la forma real de [chat_ws.py](../Backend/src/bovapp/api/chat_ws.py), orden de eventos, `user_message` enviado, frame `error` (su texto técnico nunca llega a la interfaz), JSON inválido, caída de la conexión y cierre pedido por la app. |
| `ui/util/MoneyEdgeCasesTest` | 24 | 0 | Negativos, redondeo HALF_UP sin errores de coma flotante, montos escritos a mano (NBSP, "s/", coma decimal frente a separador de miles) e invariantes del reparto al céntimo. |
| `ui/util/DatesLabelsTimeTest` | 20 | 0 | Meses fuera de rango, fechas ISO tolerantes, todos los cortes de `expiryLabel`, tiempos relativos en la zona de Lima y catálogos de `Labels` frente al código Python del backend (lee los enums y la paleta si el backend está junto al proyecto). |
| `data/scan/ScanDocPersistenceTest` | 16 | 0 | Serialización de `ScanDoc` en `index.json`, transiciones de `ScanRepository` y un índice dañado: la app arranca con la lista vacía y guarda una copia exacta del archivo dañado sin sobrescribirla. |
| `data/auth/AuthInterceptorSessionTest` | 7 | 0 | Cuándo `AuthInterceptor` agrega `Authorization: Bearer` y cuándo no; mapeo del usuario de sesión. |
| `data/calendar/CalendarRepositoryContractTest` | 12 | 0 | Mapeo del calendario del mes, cuerpos con null explícito donde el backend lo necesita, tarifa de un solo día, conflicto 409 al crear el registro del día y liquidación semanal. |
| `data/invoice/InvoiceLibraryRepositoryTest` | 18 | 0 | Mover facturas a Documentos (409 `linked_movement` y `duplicate`), subida repetida, registrar como gasto según el alcance, factura de un movimiento, subir documentos con conflicto de nombre y alcance de toda la flota. |
| `data/RepositoryMappingTest` | 16 | 2 | Repositorios de Inicio, Avisos, Gastos e Ingresos, Buses y Resumen: textos del backend a enums y fechas, cuerpos de altas y ediciones, filtros, errores de red reales que llegan como "sin conexión" o "tardó demasiado" y el manejo de errores de `HomeRepository`. |
| `data/DomainModelsTest` | 20 | 0 | Modelos de dominio de facturas y documentos, aplanado del JSON del OCR, `ReportDownloader`, `LocalFiles` (SHA-256 y mimes) y cabecera RIFF de `WavBuilder`. |
| `ui/UiPureLogicTest` | 17 | 0 | Lógica pura de las pantallas: `SplitMath`, `DateRange`, `DashboardPeriod`, `deltaPct`, rutas de carpetas con ciclos, orden alfabético en español, búsqueda sin tildes, nombres de archivo seguros e `isServerUnreachable`. |
| `ExampleUnitTest` | 1 | 0 | Plantilla de Android Studio (2 + 2 = 4); no verifica comportamiento. |
| **Total** | **243** | **3** | |

Además existe `app/src/androidTest/java/com/bova/Bovapp/ExampleInstrumentedTest.kt`, la plantilla que comprueba que el paquete es `com.bova.Bovapp`. No se ejecutó: requiere dispositivo o emulador y no aporta verificación.

Los defectos conocidos se marcan con `@Ignore("BUG: ...")` y conservan la aserción correcta. A diferencia de `xfail` estricto e `it.fails`, JUnit 4 no avisa cuando el defecto se corrige: hay que quitar el `@Ignore` a mano al hacer la corrección.

---

## 9. Cómo preparar y ejecutar las pruebas

Los comandos están escritos para Windows con Git Bash, que es el entorno de desarrollo del proyecto. Al final de cada bloque se indica el equivalente en PowerShell cuando cambia.

### 9.1 Backend

Requisitos: Python 3.12 o superior (`requires-python = ">=3.12"`). No hacen falta Docker, PostgreSQL, Redis, archivo `.env` ni claves de API.

```bash
cd Backend
python -m venv .venv                              # una sola vez
.venv/Scripts/python -m pip install -e ".[dev]"   # una sola vez: app + pytest, aiosqlite, tzdata, ruff

.venv/Scripts/python -m pytest                    # suite completa (unitarias + integración)
.venv/Scripts/python -m pytest tests/unit         # solo unitarias (unos 8 s)
.venv/Scripts/python -m pytest tests/integration  # solo integración (unos 35 s)
.venv/Scripts/python -m pytest tests/unit/test_tts_texto.py -v   # un archivo, con detalle
.venv/Scripts/python -m pytest -k aislamiento     # filtrar por nombre
.venv/Scripts/python -m pytest -rx                # listar los xfail con su motivo
.venv/Scripts/python -m pytest --runxfail         # ejecutar los xfail como pruebas normales
```

- En PowerShell se usa la barra invertida: `.venv\Scripts\python -m pytest`. También se puede activar el entorno (`source .venv/Scripts/activate` en Git Bash, `.venv\Scripts\Activate.ps1` en PowerShell) y llamar a `pytest` directamente.
- La opción `-p no:cacheprovider` evita que pytest cree la carpeta `.pytest_cache`; es útil cuando varias personas o procesos ejecutan pruebas a la vez sobre la misma copia.
- `--runxfail` sirve para comprobar que cada prueba marcada falla por el motivo documentado y no por un error de la propia prueba.
- La salvaguarda de la sección 3.3 se aplica sola: no hace falta configurar nada para que las pruebas no salgan a internet.

### 9.2 Frontend web

Requisitos: Node.js y npm (se usaron Node 24.15 y npm 11.12).

```bash
cd Frontend
npm install                                    # una sola vez: instala Vitest entre otras dependencias
npm test                                       # vitest run: suite completa
npx vitest                                     # modo observación: vuelve a ejecutar al guardar
npx vitest run tests/format.test.ts            # un archivo
npx tsc --noEmit -p tests/tsconfig.json        # revisar los tipos de las pruebas
npx tsc -b                                     # revisar los tipos de la app (lo mismo que exige el build)
```

Los comandos son iguales en PowerShell.

### 9.3 App Android

Requisitos: Android Studio instalado (aporta el JDK y el SDK). Las pruebas JVM no necesitan dispositivo ni emulador.

```bash
cd Bovapp
export JAVA_HOME="/c/Program Files/Android/Android Studio/jbr"

./gradlew :app:testDebugUnitTest --offline --console=plain       # pruebas locales en la JVM
./gradlew :app:testDebugUnitTest --offline --rerun               # forzar la ejecución si Gradle la da por vigente
./gradlew :app:testDebugUnitTest --offline --tests "com.bova.Bovapp.data.api.ApiResultErrorsTest"
./gradlew :app:connectedDebugAndroidTest                         # instrumentadas: requiere dispositivo o emulador
```

En PowerShell:

```powershell
cd Bovapp
$env:JAVA_HOME = "C:\Program Files\Android\Android Studio\jbr"
.\gradlew.bat :app:testDebugUnitTest --offline --console=plain
```

- `--offline` solo funciona si las dependencias ya están en la caché de Gradle; la primera vez hay que omitirlo.
- Si nada cambió desde la última ejecución, Gradle marca la tarea como `UP-TO-DATE` y no vuelve a ejecutar las pruebas; `--rerun` la fuerza.
- Resultados: un XML por clase en `app/build/test-results/testDebugUnitTest/` (atributos `tests`, `skipped`, `failures` y `errors`) e informe HTML en `app/build/reports/tests/testDebugUnitTest/index.html`.
- No conviene ejecutar dos procesos de Gradle a la vez sobre el mismo proyecto.
- `DatesLabelsTimeTest` lee el código Python del backend y `test_contrato_herramientas.py` lee `VoiceRecorderViewModel.kt`: las pruebas de sincronía entre plataformas se omiten si la otra carpeta no está junto al proyecto.

### 9.4 Análisis estático del backend

```bash
cd Backend
.venv/Scripts/ruff check src tests
```

Con el código actual este comando no termina limpio (sección 12).

---

## 10. Resultado de la última ejecución

Ejecución completa del 28 de septiembre de 2026 en la máquina de desarrollo (Windows 10), con los comandos de la sección 9, actualizada el 5 de octubre de 2026 con las 6 pruebas de reclasificación:

| Suite | Herramienta y versión | Recolectadas | Aprobadas | Marcadas como defecto | Fallidas | Duración |
|---|---|---|---|---|---|---|
| Backend completo | pytest 9.1.1 y pytest-asyncio 1.4.0 sobre Python 3.14.4 (SQLAlchemy 2.1.1, FastAPI 0.141.1, aiosqlite 0.22.1) | 1 203 | 1 142 | 61 `xfailed` | 0 | 47,0 s |
| Web | Vitest 3.2.7 sobre Node 24.15 | 151 | 149 | 2 `it.fails` | 0 | 3,1 s |
| Web, 7 de octubre de 2026 (con el módulo Facturación) | Las mismas versiones | 220 | 218 | 2 `it.fails` | 0 | unos 5 s |
| Android | Gradle 8.12 y JUnit 4.13.2 con el JDK de Android Studio | 243 | 240 | 3 `@Ignore` | 0 (y 0 errores) | unos 5 s (con la compilación al día) |
| Backend completo, 7 de octubre de 2026 (con las preliminares de factura) | Las mismas versiones; PyMuPDF 1.28.2 | 1 685 | 1 624 | 61 `xfailed` | 0 | 207,8 s |
| Backend completo, 7 de octubre de 2026 (con el arreglo de "Mi empresa") | Las mismas versiones | 1 795 | 1 732 (y 2 omitidas: solo corren con PostgreSQL) | 61 `xfailed` | 0 | 219,2 s (en paralelo con la integración contra PostgreSQL; unos 177 s sola) |
| Web, 7 de octubre de 2026 (con el arreglo de "Mi empresa") | Las mismas versiones | 233 | 231 | 2 `it.fails` | 0 | unos 10 s |
| Backend completo, 7 de octubre de 2026 (con las correcciones finales de "Mi empresa") | Las mismas versiones | 1 837 | 1 773 (y 3 omitidas: solo corren con PostgreSQL) | 61 `xfailed` | 0 | 146,0 s |
| Web, 7 de octubre de 2026 (con las correcciones finales de "Mi empresa") | Las mismas versiones | 243 | 241 | 2 `it.fails` | 0 | unos 7 s |

Observaciones:

- **Verificación de los defectos.** Con `--runxfail`, el backend da exactamente 61 fallidas y 1 136 aprobadas: cada prueba marcada falla por su aserción (o por el `TypeError` y el `JSONDecodeError` que documentan los defectos B-21 y B-11), no por un error de la propia prueba. Las 5 marcas de la web y de Android se verificaron del mismo modo al escribirlas, quitando la marca de forma temporal.
- **Estabilidad.** Las tres suites dan el mismo resultado al repetirse. Las unitarias del backend también se ejecutaron por separado (925 aprobadas y 46 `xfailed` en 7,3 s) y varios grupos de archivos en orden inverso, sin cambios. La web da el mismo resultado con `TZ=UTC` y `TZ=Asia/Tokyo`, porque `vitest.config.ts` fija la zona de Lima.
- **Avisos del backend.** La ejecución informa 15 avisos `StarletteDeprecationWarning` porque el código de producción usa `HTTP_422_UNPROCESSABLE_ENTITY`, que Starlette renombró a `HTTP_422_UNPROCESSABLE_CONTENT` ([expenses.py](../Backend/src/bovapp/api/expenses.py) y la validación de FastAPI), y un aviso de PyMuPDF por usar el nombre de módulo `fitz`. Ninguno afecta al resultado.
- **Tipos.** `npx tsc --noEmit -p tests/tsconfig.json` y `npx tsc -b` terminan sin errores: agregar Vitest no rompió el build de la web.
- **Versión de Python.** La suite se ejecutó con Python 3.14.4. La imagen Docker de producción usa Python 3.12 (`python:3.12-slim`) y no hay evidencia de que la suite se haya ejecutado con esa versión.
- **Sin registro histórico.** No hay integración continua ni informes versionados: los resultados de esta tabla son los de la ejecución local.
- **Duración de la ejecución del 7 de octubre.** La suite pasó de unos 47 s a entre 125 y 210 s según la carga de la máquina (208 s en la última ejecución). Ejecutados solos, los ocho archivos de las preliminares tardan entre 65 y 100 s, porque generan y abren PDF reales (la prueba más lenta tarda unos 4 s). El resto del aumento no se investigó: la máquina no estaba dedicada a la ejecución.

### 10.1 Validación contra PostgreSQL real (5 de octubre de 2026)

Para cubrir las diferencias entre SQLite y el motor de producción, se ejecutó lo siguiente contra el PostgreSQL 16 del `docker compose` del proyecto, en una base y un usuario dedicados a pruebas (`bovapp_pruebas`), sin tocar la base de desarrollo:

| Verificación | Resultado |
|---|---|
| `alembic upgrade head` desde una base vacía | Las 19 migraciones se aplican sin errores (cabeza `a7f1c3e9d520`, 19 tablas más `alembic_version`) |
| Suite de integración con `BOVAPP_TEST_DATABASE_URL` sobre el esquema de las migraciones | 211 aprobadas y 15 `xfailed` (el mismo resultado que con SQLite); luego, las 6 de reclasificación también aprobadas |
| Arranque del contenedor `bovapp_api` con el código actual | Migraciones al día, servidor en marcha, planificador de avisos ejecutado sin errores (incluida la consulta de avisos descartados) y `/health` responde |

Esta validación es anterior a las preliminares de factura. El 7 de octubre de 2026 se repitió en una base PostgreSQL 16 desechable: las 20 migraciones se aplicaron desde cero, la de las preliminares (`b6d4f2a8c913`) también se revirtió y se volvió a aplicar, y la suite de integración dio 310 aprobadas y 15 `xfail` ([Backend/tests/README.md](../Backend/tests/README.md)).

Ese mismo día, con el arreglo de "Mi empresa", se repitió en otra base PostgreSQL 16 desechable (un contenedor temporal aparte, sin tocar los del proyecto):

| Verificación | Resultado |
|---|---|
| Error original, con la base en `b6d4f2a8c913` | Guardar una cuenta bancaria de 54 caracteres falla con `DBAPIError` cuyo `orig` tiene SQLSTATE `22001` y cuya causa es `StringDataRightTruncationError`; `es_texto_demasiado_largo` lo reconoce |
| `alembic upgrade head` | Aplica `e8c2f4a6b971`: `cuenta_bancaria` pasa a `varchar(120)` y la cuenta de 54 caracteres se guarda |
| `alembic downgrade -1` con una cuenta de más de 40 caracteres | Se detiene con `RuntimeError: No se puede volver business_profiles.cuenta_bancaria a VARCHAR(40): 1 perfil(es) tienen una cuenta bancaria de más de 40 caracteres...`; la base queda en `e8c2f4a6b971` y los datos intactos |
| `alembic downgrade -1` con cuentas de hasta 40 caracteres, y `upgrade head` otra vez | La columna vuelve a `varchar(40)` y luego a `varchar(120)` sin errores |
| `alembic check` | Solo propone eliminar los tres índices que existen únicamente en migraciones (sección 11 de [Modelo de datos](05-modelo-de-datos.md)); ninguna diferencia de columnas |
| Suite de integración con `BOVAPP_TEST_DATABASE_URL` | 373 aprobadas y 15 `xfailed`, sin omitidas: incluye las 2 pruebas que solo corren contra PostgreSQL (el error real por la API responde 422 sin guardar nada; la migración baja y sube la columna dentro de una transacción que se deshace) |
| Correcciones finales, otra base desechable en la cabeza `e8c2f4a6b971` y la API real | Antes del cambio: el carácter nulo en "Mi empresa", en `PUT /api/preliminares/emisor` y en `PATCH /api/buses/{id}` respondía 500 (`CharacterNotInRepertoireError`, SQLSTATE `22021`); el CCI "---" dejaba el CCI en `NULL` con 200; "Mi empresa" aceptaba una razón social de 230 y `/calcular` fallaba con "razon_social" y "distrito". Después: 422 claros en los tres casos del nulo, 422 para "---" sin tocar el guardado, 422 "Razón social: máximo 200 caracteres (tiene 230)" y, con un perfil viejo, `/calcular` dice qué dato corregir y dónde. En el navegador, con un CCI viejo de 18 dígitos guardado, la cuenta bancaria de 55 caracteres se guarda (el PUT lleva solo ese campo) y el CCI muestra el aviso; un CCI inválido escrito lleva el foco al campo, lo marca en rojo con el mensaje debajo y no envía nada. `test_api_mi_empresa.py`, `test_migracion_cuenta_bancaria.py`, `test_api_preliminares.py` y `test_api_buses_tarifas_calendario.py` contra esa base: 195 aprobadas y 7 `xfailed`, sin omitidas |

El modo PostgreSQL es opcional y se describe en [Backend/tests/README.md](../Backend/tests/README.md): con la variable `BOVAPP_TEST_DATABASE_URL`, el `conftest.py` de integración usa esa base ya migrada en lugar de SQLite y vacía todas sus tablas antes de cada prueba.

---

## 11. Defectos detectados por las pruebas

Las pruebas nuevas encontraron 28 defectos reales en el código de producción, más uno que no se pudo cubrir porque la función no está exportada. Ninguno se corrigió como parte del trabajo de pruebas: cada uno queda documentado por una prueba con la aserción correcta y marcada como defecto conocido. La gravedad es una valoración de impacto: **alta** si afecta montos, la seguridad o lo que el usuario oye con frecuencia; **media** si rompe una función en un caso alcanzable; **baja** si es cosmético, poco probable o de impacto acotado.

### 11.1 Backend: API y reglas de negocio

| ID | Gravedad | Archivo | Escenario | Comportamiento esperado | Prueba |
|---|---|---|---|---|---|
| B-01 | Alta | [api/records.py](../Backend/src/bovapp/api/records.py) (`update_record`) | Al editar un día (`PATCH`), la tarifa aplicada no se valida contra el dueño y el bus como sí hace el `POST`. | 404 o 422 como el `POST`, sin cambiar el registro. | `test_api_aislamiento.py::test_b_no_puede_apuntar_su_dia_a_la_tarifa_de_a_al_editar` |
| B-02 | Alta | [api/tarifas.py](../Backend/src/bovapp/api/tarifas.py) (`change_tarifa`) | Al partir una tarifa con un rango intermedio, los días posteriores al rango siguen apuntando a la tarifa original recortada, que ya no los cubre. Un segundo cambio que cubre por completo esa tarifa la borra y esos días quedan con `tarifa_aplicada_id` nulo: el dashboard deja de sumarlos (S/ 0 frente a S/ 500 en el calendario). Se llega solo con `/tarifas/change`, el endpoint que usan la web y Android. | Reasignar los días posteriores al tramo nuevo que los cubre (o que el dashboard caiga a la tarifa vigente). | `test_api_buses_tarifas_calendario.py::test_dias_despues_de_partir_la_tarifa_siguen_sumando_en_el_dashboard` |
| B-03 | Media | [api/dashboard.py](../Backend/src/bovapp/api/dashboard.py) | Un día marcado antes de que existiera la tarifa suma S/ 500 en el calendario (que cae a la tarifa vigente) y S/ 0 en el dashboard (que solo une por `tarifa_aplicada_id`). Es la diferencia L-23 de [Decisiones y limitaciones](14-decisiones-y-limitaciones.md). | Dashboard y calendario deben coincidir. | `test_api_buses_tarifas_calendario.py::test_dashboard_y_calendario_coinciden_si_el_dia_no_tiene_tarifa_aplicada` |
| B-04 | Baja | [schemas/tarifa.py](../Backend/src/bovapp/schemas/tarifa.py), [schemas/daily_record.py](../Backend/src/bovapp/schemas/daily_record.py), [schemas/bus.py](../Backend/src/bovapp/schemas/bus.py) | `PATCH` con `null` explícito en un campo obligatorio: tarifa `valor` o `fecha_inicio` y registro `trabajado` responden 500 (`IntegrityError` o `TypeError`); bus `placa` o `alias` responde 409 "Placa o alias ya existe", un mensaje engañoso. | 422 de validación. | `test_api_buses_tarifas_calendario.py::test_patch_con_null_en_campo_obligatorio_responde_422` (5 casos) |
| B-05 | Baja | [schemas/expense.py](../Backend/src/bovapp/schemas/expense.py), [schemas/extra_income.py](../Backend/src/bovapp/schemas/extra_income.py) | `PATCH` con `null` explícito en monto, fecha, descripción o categoría de un gasto, o en monto, fecha o descripción de un ingreso extra: responde 500. Android no lo provoca (`explicitNulls = false`), pero la API queda expuesta. | 422 sin tocar el registro. | `test_api_gastos_ingresos.py::test_patch_con_null_en_campo_obligatorio_responde_422` (7 casos) |
| B-06 | Media | [services/invoices.py](../Backend/src/bovapp/services/invoices.py) | `register_invoice_as_expense` y `register_invoice_as_income` aceptan montos menores o iguales a 0 (un monto 0 o negativo en la herramienta de Sia, o una factura con total 0), y crean un gasto o ingreso de S/ 0 o negativo. Contradice la regla de montos positivos de [Modelo de datos](05-modelo-de-datos.md). | `ValueError` sin escribir nada. | `test_facturas_helpers.py::test_gasto_desde_factura_con_monto_cero_o_negativo_se_rechaza` y `::test_ingreso_desde_factura_con_monto_cero_o_negativo_se_rechaza` (5 casos) |
| B-07 | Media | [notifications_scheduler.py](../Backend/src/bovapp/services/notifications_scheduler.py) (`_build_notification_payload`) | El título del aviso es el nombre del documento más el bus y "vence en N días", sin recortar. Con un nombre de 200 caracteres (el máximo permitido) sale de 223, y `notifications.title` es `String(200)`: PostgreSQL rechaza la escritura y la reconciliación de ese usuario falla en cada pasada. | Recortar el nombre para que el título quepa en 200 caracteres. | `test_avisos_vencimiento.py::test_titulo_con_nombre_de_200_caracteres_cabe_en_la_columna` |
| B-08 | Media | [services/invoices.py](../Backend/src/bovapp/services/invoices.py) (`_analyze_xml`) | En una Nota de Débito (08) UBL 2.1 el total viene en `cac:RequestedMonetaryTotal`, pero el lector solo busca `cac:LegalMonetaryTotal`: el total queda vacío aunque el docstring dice que soporta ese tipo. | Leer el total (59.0 en la prueba). | `test_facturas_helpers.py::test_nota_de_debito_lee_el_total` |
| B-09 | Media | [services/invoices.py](../Backend/src/bovapp/services/invoices.py) (`_analyze_xml`) | En una Nota de Crédito (07) las líneas son `cac:CreditNoteLine`, pero el lector solo recorre `cac:InvoiceLine`: los ítems y la descripción quedan vacíos. | Leer la línea "AJUSTE POR PRECIO". | `test_facturas_helpers.py::test_nota_de_credito_lee_sus_lineas` |
| B-10 | Baja | [services/invoices.py](../Backend/src/bovapp/services/invoices.py) (`_normalize_extracted`) | Un monto "S/. 150.00" (notación peruana tradicional) queda como ".150.00" tras la limpieza y se pierde. | 150.0, como ya ocurre con "S/ 150.00". | `test_facturas_helpers.py::test_monto_con_simbolo_tradicional_s_punto` |

### 11.2 Backend: asistente Sia

| ID | Gravedad | Archivo | Escenario | Comportamiento esperado | Prueba |
|---|---|---|---|---|---|
| B-11 | Media | [llm_clients.py](../Backend/src/bovapp/services/llm_clients.py) (`LLMClient.chat`) | El proveedor o un proxy responde HTTP 200 con un cuerpo que no es JSON (una página HTML o un cuerpo vacío). Escapa `json.JSONDecodeError` en vez de `LLMError`, y los llamadores solo capturan `LLMError`: se saltan las degradaciones previstas (mensaje hablado en voz, intención "execute", texto del agente sin redactar) y el turno completo falla. | `LLMError` con mensaje en español. | `test_llm_clients.py::test_respuesta_200_que_no_es_json_lanza_llmerror` (2 casos) |
| B-12 | Media | [prompts.py](../Backend/src/bovapp/services/prompts.py) (`_AGENT_SYSTEM_TEMPLATE`) | El prompt del chat web todavía ordena llamar a `confirm_data_for_document` y `generate_document`, herramientas retiradas que no existen en `TOOLS`. Si el modelo obedece, recibe "Tool desconocida"; si no, recibe instrucciones que contradicen el flujo de `generate_slide_preview`. | Que toda herramienta que el prompt ordena llamar exista. | `test_prompts.py::test_prompt_web_solo_ordena_herramientas_declaradas` |

### 11.3 Backend: lectura en voz alta de números

La función `numbers_to_spoken` de [tts.py](../Backend/src/bovapp/services/tts.py) convierte cifras en palabras antes de enviar el texto a ElevenLabs desde [chat_ws.py](../Backend/src/bovapp/api/chat_ws.py). El texto en pantalla conserva las cifras; el error se oye.

| ID | Gravedad | Entrada | Resultado actual | Resultado esperado | Prueba en `test_tts_texto.py` |
|---|---|---|---|---|---|
| B-13 | Alta | `S/ 10`, `S/ 510`, `S/ 10,000`, `10%`, `2026-01-10` | "cero soles", "quinientos cero soles", "cero mil soles", "cero por ciento", "el cero de enero..." | "diez soles", "quinientos diez soles", "diez mil soles", "diez por ciento", "el diez de enero..." | `test_montos_con_diez`, `test_porcentaje_diez`, `test_fecha_del_dia_diez` |
| B-14 | Alta | `S/ 120`, `S/ 150`, `S/ 115,000` | "cien veinte soles", "cien cincuenta soles", "cien quince mil soles" | "ciento veinte", "ciento cincuenta", "ciento quince mil" | `test_montos_entre_ciento_uno_y_ciento_noventa_y_nueve` |
| B-15 | Alta | `S/ 5000`, `S/ 1234`, `S/ 2500.50` (sin coma de miles) | "quinientos soles0", "cien veintitrés soles4", "doscientos cincuenta soles0.50" | "cinco mil soles", "mil doscientos treinta y cuatro soles", "dos mil quinientos soles con cincuenta céntimos" | `test_montos_de_cuatro_o_mas_cifras_sin_separador_de_miles` |
| B-16 | Baja | `S/ 1,000,000` | "un millón soles" | "un millón de soles" | `test_millones_redondos_llevan_de` |
| B-17 | Baja | `01/05`, `31/12`, `15/03/2021` | "el un de mayo", "el treinta y un de diciembre", "dos mil veintiún" | "el uno de mayo", "el treinta y uno de diciembre", "dos mil veintiuno" | `test_fechas_con_uno_no_usan_la_forma_apocopada` |
| B-18 | Baja | "Vence el 15/03/2026" | "Vence el el quince de marzo..." | "Vence el quince de marzo..." | `test_fecha_precedida_de_articulo_no_lo_duplica` |
| B-19 | Baja | "Subió 12.5% este mes" | "Subió 12.cinco por ciento este mes" | "doce punto cinco por ciento" (o "coma") | `test_porcentajes_con_decimales` |
| B-20 | Baja | `humanize_for_voice("Ganancia bruta:\nS/ 500")` | "Ganancia bruta,. S/ 500" | Sin ",." | `test_etiqueta_al_final_de_linea_no_deja_coma_seguida_de_punto` |

Las causas son visibles en el código: el 10 no está en `_ESPECIALES_10_19` y la rama de una decena usa `_UNIDADES[0]`; `_CENTENAS[1]` es "cien" en lugar de "ciento"; la expresión `_MONTO_RE` prueba primero la alternativa con separador de miles y la acepta con solo tres dígitos; las fechas reutilizan la forma apocopada "un" y anteponen "el" aunque el texto ya lo tenga; la expresión de porcentajes solo toma los dígitos que siguen al punto decimal. Además, `_MESES` de este módulo usa "septiembre" mientras [timezone.py](../Backend/src/bovapp/services/timezone.py) usa "setiembre"; no se marcó como defecto porque ambas formas son válidas.

### 11.4 Backend: seguridad y utilidades HTTP

| ID | Gravedad | Archivo | Escenario | Comportamiento esperado | Prueba |
|---|---|---|---|---|---|
| B-21 | Baja | [security.py](../Backend/src/bovapp/services/security.py) (`verify_csrf`) | `secrets.compare_digest` con cadenas lanza `TypeError` si hay caracteres no ASCII y las longitudes coinciden. Una cabecera `X-CSRF-Token` manipulada con un byte mayor o igual a 0x80 hace que `require_csrf` responda 500 en vez de 403. No permite saltarse la protección. | Devolver `False` (por ejemplo, comparando bytes). | `test_seguridad.py::test_csrf_con_caracteres_no_ascii_devuelve_false_sin_excepcion` (2 casos) |
| B-22 | Baja | [security.py](../Backend/src/bovapp/services/security.py) (`_cookie_kwargs`) | Se pasa `expires` como entero; Starlette lo interpreta como segundos desde ahora y el `Set-Cookie` de `bov_access`, `bov_refresh` y `bov_csrf` sale con una fecha de 2083. Hoy lo tapa `Max-Age`, que tiene prioridad en los navegadores y en OkHttp. | Pasar la fecha de expiración para que salga como fecha HTTP correcta. | `test_seguridad.py::test_set_cookie_lleva_expires_igual_a_la_expiracion` (3 casos) |
| B-23 | Baja | [http_utils.py](../Backend/src/bovapp/api/http_utils.py) (`content_disposition`) | El nombre ASCII de respaldo conserva CR, LF y NUL. Con un nombre original que los contenga, uvicorn rechaza la cabecera ("Invalid HTTP header value") y la descarga falla. No es inyección de cabeceras porque uvicorn la bloquea. | Quitar o reemplazar los caracteres de control. | `test_http_utils.py::test_el_header_no_contiene_caracteres_de_control` (3 casos) |

### 11.5 Web

| ID | Gravedad | Archivo | Escenario | Comportamiento esperado | Prueba |
|---|---|---|---|---|---|
| B-24 | Baja | [ExpensesBreakdown.tsx](../Frontend/src/components/dashboard/ExpensesBreakdown.tsx) | Los mapas locales `CATEGORY_LABELS` y `CATEGORY_COLORS` no tienen `adelanto_sueldo`, que el backend sí envía. El gráfico "Gastos por categoría" muestra la clave cruda con el color de relleno. | "Adelanto de sueldo" con un color propio, como en el resto de la web. | `catalogs.test.ts`, `it.fails` de "ExpensesBreakdown: etiquetas por categoría" |
| B-25 | Baja | [invoices/shared.tsx](../Frontend/src/components/invoices/shared.tsx) (`formatDate`) | Corta `iso.slice(0, 10)` y descarta la hora y la zona. Una factura subida el 31 de agosto a las 21:00 en Lima llega como `2026-09-01T02:00:00Z` y se muestra "1 set 2026" en la vista previa, el diálogo de duplicado y el detalle. | "31 ago 2026", como ya hace `formatDate` de Documentos. | `invoicesShared.test.ts`, `it.fails` de "formatDate (facturas)" |
| B-26 | Baja (sin prueba) | [ChatInput.tsx](../Frontend/src/components/chat/ChatInput.tsx) (`friendlyError`) | La expresión `/^\d{3}\s+[^:]+:\s*/` exige un `statusText`. En HTTP/2 viene vacío, el error queda como `422 : {"detail":...}` y el usuario ve el código y el JSON crudos. `apiClient.test.ts` fija ese formato de entrada. | Mostrar solo el `detail`, por ejemplo reutilizando `apiErrorMessage`. | No se pudo probar: la función no está exportada. |

### 11.6 Android

| ID | Gravedad | Archivo | Escenario | Comportamiento esperado | Prueba |
|---|---|---|---|---|---|
| B-27 | Baja | `data/home/HomeRepository.kt` y `ui/home/HomeViewModel.kt` | `fetchSnapshot` no usa `apiCall`: cualquier error HTTP se convierte en "Error del servidor (NNN)". Con el servidor caído o un proxy que responde 502, Inicio muestra "Error del servidor (502)" en vez del mensaje amigable; un servidor antiguo (404) no da el aviso de versión; un error de parseo muestra texto técnico en inglés. | El mismo contrato de mensajes que el resto de los repositorios. | `RepositoryMappingTest`: "inicio con error HTTP usa los mismos mensajes que el resto de la app" |
| B-28 | Baja | `data/home/HomeRepository.kt` | `catch (t: Throwable)` también atrapa la `CancellationException` y devuelve un fallo: una corrutina cancelada sigue su curso y puede publicar un estado de error. Hoy el impacto es bajo porque la carga solo se cancela al destruir el ViewModel. | Relanzar la cancelación, como promete `apiCall`. | `RepositoryMappingTest`: "inicio no se traga la cancelacion de la corrutina" |
| B-29 | Baja | `data/api/ApiResult.kt` (`errorMessageFor`, rama 422) | Muestra el primer mensaje de validación de Pydantic y solo quita el prefijo "Value error, ". Los mensajes estándar llegan en inglés: un monto de 11 dígitos muestra "Revisa los datos: Decimal input should have no more than 10 digits in total". Contradice la promesa de `userMessage()` de no devolver texto técnico en inglés. | Mostrar solo los mensajes de los validadores propios y, para los demás, "Revisa los datos e inténtalo de nuevo.". | `ApiResultErrorsTest`: "422 con mensaje estandar de Pydantic en ingles no llega al usuario" |

### 11.7 Observaciones que no se marcaron como defecto

Durante el trabajo de pruebas se registraron comportamientos discutibles que se dejaron como decisiones de diseño; se listan para que no se pierdan:

- `_resolve_bus` de [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py) da prioridad a `bus_id` sobre `bus_alias`: si el modelo envía un id existente que no coincide con el alias dicho, el gasto va a ese bus. La corrección con el alias solo actúa cuando el id no existe.
- `_normalize_extracted` interpreta "150,00" como 15 000 (quita la coma como separador de miles); es ambiguo frente a "1,234.50".
- En la voz no hay tope superior del monto (la columna admite hasta 99 999 999,99), a diferencia de la API web.
- `_spoken_date` de [agent.py](../Backend/src/bovapp/services/agent.py) dice "septiembre" y omite el año, de modo que una fecha de un año anterior se lee como si fuera del actual.
- Con `max_retries=0`, un timeout del cliente de modelos espera 0,5 s antes de fallar; un timeout que llega después de un 5xx no se reintenta.
- En voz, `delete_*` y `set_*_note` se ejecutan de verdad sin tarjeta de confirmación; es una decisión de producto pendiente y no se fijó con una prueba.
- El docstring de `new_csrf_token` dice "64 caracteres", pero `token_urlsafe(32)` produce 43; la prueba verifica la longitud real.

---

## 12. Herramientas de calidad estática

### 12.1 Inventario

| Herramienta | Componente | Configuración | Uso real |
|---|---|---|---|
| Ruff (linter) | Backend | `[tool.ruff]` con `line-length = 100` y `target-version = "py312"`; `[tool.ruff.lint]` con `select = ["E", "F", "I", "B", "UP", "SIM"]` | Solo manual. No hay pre-commit ni integración continua. |
| Anotaciones de tipos de Python | Backend | Uso extendido de anotaciones y `from __future__ import annotations` | No hay mypy ni pyright: las anotaciones no se verifican. |
| Pydantic | Backend | Esquemas con restricciones (`Field(gt=0, max_digits=10, decimal_places=2)` en montos, longitudes máximas, patrón de color) | Validación en tiempo de ejecución de cada petición HTTP (respuestas 422). Los esquemas de actualización aceptan `null` en campos obligatorios (B-04 y B-05). |
| TypeScript estricto | Frontend | `strict`, `noUnusedLocals`, `noUnusedParameters`, `noFallthroughCasesInSwitch` en [tsconfig.app.json](../Frontend/tsconfig.app.json) | Se ejecuta en cada `npm run build`, incluido el despliegue. Las pruebas se revisan aparte con [tests/tsconfig.json](../Frontend/tests/tsconfig.json). |
| Compilador de Kotlin y kotlinx.serialization | Android | Nulabilidad del lenguaje y serializadores generados en compilación | En cada compilación. |
| Estilo de Kotlin | Android | `kotlin.code.style=official` en `Bovapp/gradle.properties` | Solo como convención del IDE; no hay ktlint ni detekt. |
| Android Lint | Android | Sin bloque `lint {}` ni línea base | La tarea `lint` no forma parte de ningún flujo. |

### 12.2 Estado de Ruff

Al preparar este documento se ejecutó Ruff 0.16.9 con la configuración del proyecto:

| Alcance | Hallazgos | Principales |
|---|---|---|
| `ruff check src` | 312 | 145 de B008 (llamadas en valores por defecto, que corresponden al patrón `Depends(...)` de FastAPI), 67 de E501 (líneas de más de 100 caracteres, la mayoría en [prompts.py](../Backend/src/bovapp/services/prompts.py)), 20 de UP037, 17 de SIM105, 13 de I001, 12 de F401 (importaciones sin usar) y 11 de UP017. Hay uno de B033 que señala el valor duplicado `"alquiler"` en `_RUBROS` de [quick_completeness.py](../Backend/src/bovapp/services/quick_completeness.py), sin efecto porque se trata de un conjunto. |
| `ruff check tests/unit` | 86 | 63 de E501, 15 de UP017 (`timezone.utc` en lugar de `datetime.UTC`) y otros menores. Son de estilo; no afectan al resultado de las pruebas. |
| `ruff check tests/integration` | 0 | Sin hallazgos. |

- **Comentarios `noqa` sin efecto.** El código contiene comentarios `# noqa: BLE001` y `# noqa: PLC0415` de reglas que no están seleccionadas en la configuración. No causan daño, pero documentan una intención que la herramienta no verifica.
- **TypeScript como única puerta del frontend.** La compilación estricta ha detenido al menos un despliegue con un error real (sección 13.5), pero no detecta errores de lógica ni violaciones de las reglas de los hooks de React.

---

## 13. Estrategia de verificación empleada

No existe un plan de pruebas formal en el repositorio. La estrategia se reconstruye a partir del código, los docstrings de las pruebas y el historial de commits.

### 13.1 Pruebas a partir de situaciones del uso real

Las primeras pruebas del backend se escribieron a partir de situaciones observadas en el uso real: el defecto de montos perdidos del 27 de septiembre de 2026 (`test_quick_completeness.py` y `test_quick_mode_recovery.py`, pruebas de regresión) y la petición del dueño de mover un escaneo entre Documentos y Facturas (`test_reclassify.py`). Las dos suites de voz reproducen primero el caso original y luego sus variantes, con frases en la forma en que habla el usuario: alias y placas escritos de varias formas ("P2R-732", "P 2 R"), montos coloquiales peruanos ("3 mil 500", "12 soles 50"), autocorrecciones ("más bien", "me confundí") y precios por unidad.

### 13.2 Campaña de pruebas por áreas de riesgo

El 28 de septiembre de 2026 se amplió la verificación con una campaña organizada por áreas: núcleo del backend (seguridad, zona horaria, configuración, voz), reglas de dominio (sueldo, reparto, vencimientos, facturas), asistente Sia, integración de la API, web y Android. Cada área siguió dos pasos:

1. **Autoría.** Pruebas de comportamiento con fechas fijas, sin red y sin tocar el código de producción. Si una prueba revelaba un defecto, se marcaba con la aserción correcta en lugar de debilitarla.
2. **Revisión adversarial.** Una segunda pasada buscó pruebas débiles, es decir, pruebas que pasarían aunque el código estuviera mal. Se corrigieron 47 en total: una prueba de aislamiento que recibía 404 porque el archivo no existía y no por el control de dueño; una prueba de fecha del prompt que usaba justo la fecha escrita de forma fija en la plantilla; una API falsa de Android que ocultaba los errores de red; preparaciones que no comprobaban su propio resultado. En los casos dudosos se verificó con una mutación del código (por ejemplo, vaciar `_DRY_RUN_AWARE_TOOLS`) que la prueba efectivamente falla. Esta pasada también encontró defectos nuevos: B-06, B-19 y B-22.

### 13.3 Aislamiento de lo no determinista y de lo externo

El modelo de lenguaje es la parte menos predecible del sistema. La estrategia fue separar la lógica determinista en funciones y módulos que se pueden probar sin el modelo, y probar la orquestación con dobles:

```mermaid
flowchart TD
    subgraph Backend
        U["Unitarias: funciones puras y sesiones falsas en memoria"]
        I["Integración: app FastAPI real + SQLite en memoria"]
        F["FakeClient, httpx.MockTransport y funciones en memoria en lugar de OpenAI, DeepSeek, OCR y ElevenLabs"]
        G["conftest.py: claves falsas, almacenamiento temporal, red bloqueada"]
    end
    subgraph Web
        V["Vitest en Node: funciones puras y cliente HTTP con fetch simulado"]
    end
    subgraph Android
        J["JUnit 4 en la JVM: BovApi falsa con Proxy, Log reemplazado, Context mínimo"]
    end
    S["Pruebas de sincronía entre plataformas"]
    S --- U
    S --- V
    S --- J
```

Así se verifican de forma repetible las decisiones del sistema (cuándo reintentar, qué descartar, qué avisar, qué validar) sin depender de la respuesta real del modelo ni generar costos. La calidad de las respuestas del modelo real no tiene pruebas automatizadas.

### 13.4 Contratos entre plataformas

Tres grupos de pruebas leen el código de otra plataforma para detectar cuando alguien cambia un valor en un solo lado:

- `test_contrato_herramientas.py` (backend) compara las herramientas con `dry_run` con la constante `MUTATING_TOOLS` de `VoiceRecorderViewModel.kt` (Android).
- `catalogs.test.ts` (web) compara las categorías, los alcances y la paleta de colores de bus con [models/expense.py](../Backend/src/bovapp/models/expense.py) y [api/buses.py](../Backend/src/bovapp/api/buses.py).
- `DatesLabelsTimeTest` (Android) compara `Labels` con los enums y la paleta del backend.

Además, `DtoContractTest` y `ChatWsClientFramesTest` (Android) y `apiClient.test.ts` (web) fijan la forma de las respuestas del backend que consumen. Estas pruebas se omiten si la otra carpeta no está presente; como `Bovapp/` está fuera de git, en una copia recién clonada la comparación con Android no se ejecuta.

### 13.5 Puertas automáticas de las plataformas de despliegue

Sin integración continua propia, las únicas comprobaciones automáticas antes de que un cambio llegue a producción son las que imponen las plataformas. Las pruebas descritas en este documento **no** forman parte de esas puertas: se ejecutan a mano. El repositorio solo contiene [vercel.json](../Frontend/vercel.json) con reglas de reescritura; el comando de construcción de Vercel, el disparo de los despliegues y la configuración de Railway no están en el repositorio, y el disparo por push es una suposición.

```mermaid
flowchart TD
    A["Cambio en el código"] --> B["Verificación local manual: pytest, npm test, gradlew testDebugUnitTest, tsc"]
    B --> C["git push a main"]
    C --> D["Vercel: npm run build"]
    C --> E["Railway: build de la imagen Docker"]
    D --> D1{"tsc -b sin errores"}
    D1 -->|"sí"| D2["Frontend publicado"]
    D1 -->|"no"| X1["Despliegue rechazado"]
    E --> E1{"alembic upgrade head correcto"}
    E1 -->|"sí"| E2["uvicorn sirve la API"]
    E1 -->|"no"| X2["El contenedor no arranca"]
    B --> G["Android: compilación local con Gradle"]
    G --> H["APK instalado manualmente"]
```

- [entrypoint.sh](../Backend/entrypoint.sh) usa `set -euo pipefail`: si una migración falla, el servidor no arranca.
- `GET /health` responde `{"status": "ok"}` sin comprobar la base de datos ni los proveedores externos.
- El historial registra una corrección hecha porque el despliegue del frontend falló por un error de tipos: `7056f80`, cuyo mensaje indica "(build Vercel)", agrega la categoría `adelanto_sueldo` a un `Record<ExpenseCategory, string>`. El mapa de `ExpensesBreakdown.tsx` no es un `Record` exhaustivo y por eso quedó sin esa categoría (B-24): el compilador no lo detectó, la prueba sí.

### 13.6 Salvaguardas en tiempo de ejecución

Parte del aseguramiento de la calidad está en el propio diseño, como defensa ante errores del modelo o del usuario. La tabla indica qué prueba protege hoy cada salvaguarda:

| Salvaguarda | Ubicación | Qué evita | Prueba que la protege |
|---|---|---|---|
| Previsualización en `dry_run` y confirmación explícita con "Listo" en la voz | [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py), `POST /api/voice/confirm` | Escrituras de gastos, ingresos, días y tarifas no revisadas por el usuario | `test_reparto_y_categorias.py` (la sesión falsa falla si se escribe), `test_contrato_herramientas.py`, pruebas de voz en `test_api_aislamiento.py` y `test_api_gastos_ingresos.py` |
| Verificación de completitud con una ronda de recuperación limitada a 6 s | [agent.py](../Backend/src/bovapp/services/agent.py) | Montos dichos que se pierden sin aviso | `test_quick_completeness.py`, `test_quick_mode_recovery.py` |
| Aserción `_RECOVERABLE_TOOLS <= _DRY_RUN_AWARE_TOOLS` al importar | [agent.py](../Backend/src/bovapp/services/agent.py) | Que la recuperación ejecute de verdad una herramienta sin previsualización | `test_contrato_herramientas.py`, `test_recuperacion_nunca_ejecuta_deletes` |
| Rechazo de montos menores o iguales a 0 y de repartos inconsistentes | [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py) y esquemas | Gastos de S/ 0 inventados por el modelo (defecto corregido en `2bd46bf`) | `test_reparto_y_categorias.py`, `test_api_gastos_ingresos.py`; falta en el registro desde facturas (B-06) |
| Normalización de categorías | [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py) | Categorías mal clasificadas por plurales, tildes o sinónimos | `test_reparto_y_categorias.py` |
| Reintentos ante errores transitorios del modelo | [llm_clients.py](../Backend/src/bovapp/services/llm_clients.py) | Fallos puntuales de OpenAI o DeepSeek | `test_llm_clients.py`; falta el caso de cuerpo no JSON (B-11) |
| Aislamiento por `user_id` | Routers de [api](../Backend/src/bovapp/api/) | Que una cuenta vea o modifique datos de otra | `test_api_aislamiento.py`; falla en la edición de la tarifa aplicada (B-01) |
| Decodificación tolerante (`ignoreUnknownKeys = true`, `explicitNulls = false`) | `Bovapp/.../di/NetworkModule.kt` | Que un campo nuevo del backend rompa la app Android | `FoundationUtilsTest`, `DtoContractTest` |

### 13.7 Revisión del código y verificación manual

El repositorio tiene un único autor y 93 commits, todos directamente en `main`, sin otras ramas ni revisión por pares formal. Desde agosto de 2026 casi todos los mensajes de commit siguen un formato de tipo con ámbito (`feat(...)`, `fix(...)`), lo que facilita rastrear correcciones. No hay un plan de pruebas manuales ni registros de pruebas de aceptación: la verificación funcional de la interfaz se hace de forma manual, en buena parte con el uso real del dueño de la flota. Como referencia visual, [Frontend/template/preview](../Frontend/template/preview/) contiene páginas HTML con los fundamentos y componentes del design system.

---

## 14. Cobertura y vacíos que quedan

### 14.1 Alcance de las pruebas

No hay medidor de cobertura configurado (ni `pytest-cov`, ni la cobertura de Vitest, ni Kover o JaCoCo), así que no hay un porcentaje de líneas cubiertas. La tabla resume el tamaño de cada componente, el de sus pruebas y qué partes tienen pruebas directas.

| Componente | Código de producción | Código de pruebas | Con pruebas directas |
|---|---|---|---|
| Backend | 97 archivos Python en `src/`, unas 27 400 líneas | 24 archivos de pruebas más 3 de infraestructura, unas 9 900 líneas | Servicios: `security`, `timezone`, `tts` (texto), `payroll`, `tool_executor` (validaciones y reparto), `tool_schemas`, `agent` (modo rápido), `prompts`, `llm_clients`, `notifications_scheduler`, `document_expiry_extractor`, `invoices` (sin OCR real), `quick_completeness`, `reclassify` y `config`. API: 15 de 26 routers por integración y `http_utils`. Al 7 de octubre de 2026 se suman el núcleo `preliminares/` y `preliminares_bovapp`, y la integración llega a 18 de 27 routers (sección 5.2); con el arreglo de "Mi empresa", también `api/validacion`, el esquema de `api/business` y el manejador de errores de la base de `main.py` (sección 4.5). |
| Frontend web | 86 archivos `.ts` y `.tsx`, unas 26 500 líneas | 8 archivos, unas 1 500 líneas | `lib/format`, `lib/api`, `lib/apiBase`, `lib/authState`, `lib/busColors` (y, al 7 de octubre de 2026, `lib/preliminares` y `lib/perfilNegocio`) y los ayudantes de `documents/shared`, `invoices/shared` y `gastos/shared`, más dos funciones sueltas de componentes. Ningún componente se renderiza. |
| App Android | 127 archivos `.kt`, unas 42 000 líneas | 16 archivos, unas 4 400 líneas | `ApiResult`, DTO y JSON, `ChatWsClient`, `Money`, `Dates`, `Labels`, `RelativeTime`, `ScanStore` y `ScanRepository`, `AuthInterceptor`, los repositorios de calendario, facturas, biblioteca, inicio, avisos, movimientos, buses y resumen, modelos de dominio y lógica pura de pantallas. Ningún ViewModel ni pantalla. |

### 14.2 Vacíos por área

| Área | Estado | Riesgo principal |
|---|---|---|
| Routers sin pruebas de integración: `reports`, `conversations`, `chat_ws` y `stt` (WebSocket), `tts`, `slide_previews`, `share`, `uploads` y `home`; `documents` solo en lo que usan las pruebas de preliminares; `business` en la lectura y la edición del perfil, no en el logo ni la hoja membretada; `invoices` y `library` solo en lectura y aislamiento | Sin pruebas de sus flujos (subida y deduplicación de facturas, OCR, mover entre módulos, enlaces públicos, informes Excel) | Cambios de contrato que rompen la web o la app sin aviso. |
| Ciclo completo del agente en el chat web, clasificador de intención y redactor | Solo ayudantes y el modo rápido de voz con dobles | Regresiones en el chat web que solo se ven con el uso. |
| Herramientas de consulta de Sia (lecturas) en [tool_executor.py](../Backend/src/bovapp/services/tool_executor.py) | Sin pruebas; solo las de escritura en `dry_run` | Respuestas del asistente con datos incorrectos. |
| Migraciones de Alembic (21 revisiones) y comportamiento propio de PostgreSQL | Sin pruebas salvo `e8c2f4a6b971` y la cadena (una sola cabeza): la integración usa `create_all` sobre SQLite (sección 5.3) | Que una migración falle en producción o que una consulta se comporte distinto que en SQLite. |
| Generación de documentos, presentaciones e informes (Playwright, LibreOffice, dom-to-pptx, plantilla Excel) | Solo scripts manuales; la excepción es el PDF de las preliminares de factura, que se dibuja con PyMuPDF y sí tiene pruebas (sección 4.4) | Fallos por dependencias externas o cambios de la librería del CDN. |
| Planificadores en segundo plano (bucle de notificaciones, arranque de la app) | Solo `reconcile_user_notifications` por usuario | Avisos duplicados o faltantes; un error de un usuario que arrastre a los siguientes (ver B-07). |
| Calidad real de las respuestas de los modelos, OCR y voz | Sin evaluación (por diseño, las pruebas no llaman a servicios externos) | Cambios de comportamiento al cambiar prompt o modelo. |
| Web: componentes, páginas, hooks, TanStack Query, `AuthProvider` y chat por WebSocket | Sin pruebas; no hay jsdom ni Testing Library | Regresiones visuales y de flujo, como la pantalla en blanco de `f9590ee`. |
| Android: 18 ViewModels (incluido `VoiceRecorderViewModel`), interfaz Compose, `TokenAuthenticator`, `SessionRefresher`, escáner de documentos y grabación de audio | Sin pruebas; la única instrumentada es la plantilla | Errores en la confirmación de la voz y en los flujos de las pantallas. |
| Concurrencia | Sin pruebas (una sola conexión en la integración) | Condiciones de carrera al registrar desde la web y la app a la vez. |
| Integración continua y control de versiones de las pruebas | Las pruebas no están en git y nadie las ejecuta de forma automática | Que las pruebas dejen de ejecutarse y se desactualicen. |

### 14.3 Defectos históricos que una herramienta habría adelantado

| Commit | Fecha | Defecto | Qué lo habría detectado antes |
|---|---|---|---|
| `8a8bd6b` | 2026-06-05 | Faltaba `await` en la llamada a `save_document_file` al subir documentos ([library.py](../Backend/src/bovapp/api/library.py)) | Un verificador de tipos (mypy o pyright) o una prueba de integración del endpoint de subida, que hoy tampoco existe |
| `40c5f57` | 2026-06-05 | Importación y constante sin usar en `SlidePreviewCard.tsx`, que con `noUnusedLocals` hacen fallar `tsc -b` | Ejecutar `tsc -b` antes de publicar (integración continua o pre-commit) |
| `7056f80` | 2026-08-02 | Categoría `adelanto_sueldo` ausente en un `Record<ExpenseCategory, string>` del dashboard | Igual que el anterior: `tsc` lo detectó, pero recién en el despliegue |
| `f9590ee` | 2026-08-02 | Pantalla en blanco en el detalle del día por hooks de React llamados después de un `return` condicional ([DayDetail.tsx](../Frontend/src/components/calendar/DayDetail.tsx)) | ESLint con la regla `rules-of-hooks` |
| `317c7c9` | 2026-08-11 | Editar la tarifa de un día con tarifa propia la duplicaba en lugar de reemplazarla ([tarifas.py](../Backend/src/bovapp/api/tarifas.py)) | Una prueba de integración de tarifas; hoy `test_api_buses_tarifas_calendario.py` cubre ese caso |
| `2bd46bf` | 2026-09-13 | El asistente registraba gastos de S/ 0 cuando el usuario no decía el monto | Una prueba de las validaciones de `register_expense`; hoy la cubre `test_reparto_y_categorias.py` |

---

## 15. Recomendaciones priorizadas

Las recomendaciones se ordenan por relación entre riesgo reducido y esfuerzo. Las de prioridad alta son condiciones previas para que el resto tenga valor.

### 15.1 Prioridad alta

| N.º | Recomendación | Justificación |
|---|---|---|
| 1 | Confirmar en git `Backend/tests/`, `Frontend/tests/`, `Frontend/vitest.config.ts`, los cambios de `Frontend/package.json` y `package-lock.json`, `quick_completeness.py` y `reclassify.py`; poner la carpeta `Bovapp/` bajo control de versiones (en este repositorio o en uno propio con remoto). | Mientras no estén versionadas, las 1 597 pruebas no existen para el repositorio remoto ni para el historial del proyecto. |
| 2 | Crear una integración continua mínima en GitHub Actions (el remoto `origin` está en GitHub) que ejecute en cada push `pytest`, `npm test`, `npx tsc -b` y, en un trabajo aparte con el SDK de Android, `gradlew :app:testDebugUnitTest`. | Convierte las pruebas en una puerta real y adelanta al push los errores que hoy aparecen en el despliegue (sección 14.3). |
| 3 | Corregir los defectos de gravedad alta: B-01 (tarifa ajena en la edición de un día), B-02 (días que pierden la tarifa al partirla) y B-13 a B-15 (montos que Sia lee mal). Al corregir, se quita la marca `xfail`; el modo estricto obliga a hacerlo. | Afectan al aislamiento entre cuentas, a los montos del dashboard y a lo que el dueño escucha, por ejemplo un monto de S/ 120. |
| 4 | Agregar una suite opcional de integración contra PostgreSQL real (el servicio `postgres` de Docker Compose en el puerto 5434), que aplique `alembic upgrade head` y reutilice las pruebas de `tests/integration` cambiando el motor. | Cubre las migraciones y los límites de SQLite de la sección 5.3 (longitudes, `Numeric`, enums, índices parciales, zonas horarias). |

### 15.2 Prioridad media

| N.º | Recomendación | Justificación |
|---|---|---|
| 5 | Corregir los defectos de gravedad media (B-03, B-06 a B-09, B-11 y B-12). | Descuadres entre vistas, montos no positivos desde facturas, reconciliación de avisos que falla, notas de crédito y débito mal leídas y turnos de Sia que se caen. |
| 6 | Extender la integración a los routers sin pruebas, empezando por la subida de facturas y documentos (con el OCR sustituido), los informes Excel, los enlaces públicos y `home`; y probar el WebSocket del chat con un agente falso. | Son los flujos con más lógica que hoy dependen solo de la verificación manual. |
| 7 | En la web, incorporar ESLint con `typescript-eslint` y `eslint-plugin-react-hooks`, y pruebas de componentes con jsdom y Testing Library para las pantallas de calendario, gastos y dashboard. | Detecta la clase de defecto de `f9590ee` y cubre la interfaz, hoy sin pruebas. |
| 8 | En Android, probar `VoiceRecorderViewModel` (confirmación en secuencia, corte en el primer error y retiro de los ítems ya guardados) con `kotlinx-coroutines-test`, y `TokenAuthenticator` con `MockWebServer` de OkHttp. | Es el flujo en el que un error duplica o pierde registros del usuario. |
| 9 | Medir cobertura con `pytest-cov`, la cobertura de Vitest (`@vitest/coverage-v8`) y Kover en Android. | Reemplaza la descripción cualitativa de la sección 14.1 por datos y permite fijar metas. |
| 10 | Adoptar un verificador de tipos para Python (mypy o pyright) de forma gradual, empezando por `services/`. | Aprovecha las anotaciones existentes y detecta errores como el `await` faltante de `8a8bd6b`. |
| 11 | Construir un conjunto de regresión del asistente: frases reales con las llamadas a herramientas esperadas. La parte determinista se ejecuta con `FakeClient` en cada cambio; la evaluación contra el modelo real se ejecuta a mano antes de cambiar el prompt o el modelo. | Los prompts y los modelos cambian con frecuencia y hoy no hay forma repetible de comparar el comportamiento antes y después. |

### 15.3 Prioridad baja

| N.º | Recomendación | Justificación |
|---|---|---|
| 12 | Corregir los defectos de gravedad baja (B-04, B-05, B-10, B-16 a B-29), en especial los que muestran textos técnicos al usuario (B-26, B-27 y B-29). | Mejoran la robustez y los mensajes sin cambiar reglas de negocio. |
| 13 | Ejecutar la suite del backend también con Python 3.12, la versión de la imagen Docker. | Hoy solo se ejecutó con Python 3.14. |
| 14 | Actualizar o retirar los scripts de `Backend/scripts/` (los de autenticación ya están cubiertos por la integración; eliminar los que usan herramientas obsoletas y adaptar `seed.py`). | Evita confundir scripts desactualizados con pruebas vigentes. |
| 15 | Dejar `ruff check src tests` en cero y agregar pre-commit: declarar `Depends` y afines como llamadas inmutables para B008 (`extend-immutable-calls`), aplicar las correcciones automáticas y recortar las líneas largas. | Mantiene el linter útil y sin ruido. |
| 17 | Crear pruebas de extremo a extremo para la web con Playwright en los flujos críticos: iniciar sesión, marcar un día, registrar un gasto y abrir el dashboard. | Verifica la integración completa del frontend con la API. |
| 18 | Incluir Android Lint en el flujo de compilación y evaluar ktlint o detekt. | Detecta problemas de API de Android, accesibilidad y estilo. |

### 15.4 Hoja de ruta sugerida

| Nivel | Estado actual | Meta a corto plazo |
|---|---|---|
| Unitarias del backend | 971 pruebas en 18 archivos | Consultas de Sia, generación de informes y planificadores |
| Integración de la API | 232 pruebas con SQLite (o PostgreSQL opcional) en 15 de 26 routers; 402 en 18 de 27 routers al 7 de octubre de 2026 | Resto de routers y WebSocket; ejecutar el modo PostgreSQL de forma periódica |
| Web | 243 pruebas de funciones y del cliente HTTP | ESLint y pruebas de componentes |
| Android | 242 pruebas JVM útiles | ViewModel de voz y autenticación con `MockWebServer` |
| Extremo a extremo | Ninguna | Flujos críticos de la web |
| Defectos conocidos | 28 documentados con pruebas marcadas | Corregir primero los de gravedad alta |
| Integración continua | Ninguna | pytest, Vitest, `tsc -b` y pruebas JVM en cada push |

La terminología usada en este documento (tarjeta, previsualización, modo rápido, `dry_run`) se define en el [Glosario](15-glosario.md).
