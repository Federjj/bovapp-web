# Documentación de BovApp

**Proyecto:** BovApp, sistema de gestión de flota de buses con asistente de voz
**Autor:** Fabricio Obando Gamboa
**Versión del documento:** 1.0, septiembre de 2026

---

## 1. Propósito

Esta carpeta reúne la documentación técnica y de producto de BovApp. Describe qué problema resuelve el sistema, cómo está construido, qué decisiones se tomaron y por qué, cómo se despliega y opera, y cuáles son sus limitaciones conocidas. Las afirmaciones se contrastaron con el código fuente del repositorio; cuando algo no puede verificarse desde el código (por ejemplo, la configuración real de producción), el documento correspondiente lo indica de forma explícita.

BovApp es un sistema de información para una pequeña flota familiar de buses en el Perú que reemplaza el registro manual en Excel. Se compone de tres piezas que comparten un único backend:

| Componente | Tecnología principal | Carpeta |
|---|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy asíncrono, PostgreSQL | [Backend/](../Backend/src/bovapp/main.py) |
| Aplicación web | React 18, TypeScript, Vite, Tailwind CSS, TanStack Query | [Frontend/](../Frontend/src/App.tsx) |
| App Android | Kotlin, Jetpack Compose, Hilt, Retrofit y OkHttp | [Bovapp/](../Bovapp/app/src/main/java/com/bova/Bovapp/MainActivity.kt) |

Sobre ellas funciona **Sia**, un asistente con inteligencia artificial que registra y consulta información en lenguaje natural: por texto en la web y por voz en Android, donde los gastos, ingresos extra, días trabajados y cambios de tarifa se confirman con el botón "Listo" antes de guardarse.

## 2. A quién va dirigida

- **Jurado de tesis.** Encontrará el planteamiento del problema, los objetivos, la arquitectura, las decisiones técnicas con sus alternativas y consecuencias, la estrategia de verificación y una evaluación crítica de las limitaciones.
- **Desarrollador que se incorpora al proyecto.** Encontrará un mapa del código, la referencia completa de la API, los procedimientos para levantar el entorno local, desplegar y agregar funcionalidad, y la lista de deuda técnica.
- **Responsable de la operación.** Encontrará las variables de entorno, las migraciones, las tareas periódicas, los respaldos y los problemas frecuentes.

No es un manual de usuario final: la interfaz se describe solo en la medida en que explica el comportamiento del sistema.

## 3. Índice

| N.º | Documento | Contenido |
|---|---|---|
| 01 | [Visión general del sistema](01-vision-general.md) | Contexto del negocio, problema, usuarios y restricciones, objetivos, alcance funcional por módulo y estado del proyecto. |
| 02 | [Stack tecnológico](02-stack-tecnologico.md) | Lenguajes, frameworks, librerías, servicios de IA e infraestructura, con sus versiones reales y el motivo de cada elección. |
| 03 | [Arquitectura del sistema](03-arquitectura.md) | Vistas de contexto, contenedores y componentes; comunicación REST y WebSocket; flujos clave; procesos en segundo plano y decisiones arquitectónicas (AD-01 a AD-15). |
| 04 | [Patrones de diseño](04-patrones-de-diseno.md) | Patrones aplicados en el backend, la web y Android, con su ubicación en el código, y patrones evaluados que no se encontraron. |
| 05 | [Modelo de datos](05-modelo-de-datos.md) | Las 22 tablas, el diagrama entidad-relación, las enumeraciones, las invariantes, las reglas de cálculo derivadas y la historia de las 21 migraciones. |
| 06 | [Documentación técnica del backend](06-backend.md) | Estructura del paquete `bovapp`, arranque, configuración, acceso a datos, servicios, tareas de fondo, almacenamiento de archivos, errores y guía para agregar un endpoint. |
| 07 | [Referencia de la API](07-referencia-api.md) | Los 137 endpoints (134 HTTP de 27 routers, 2 WebSocket y `/health`), sus esquemas, errores y protocolos de mensajes, y qué cliente usa cada uno. |
| 08 | [Asistente Sia: chat, voz e inteligencia artificial](08-asistente-sia.md) | Pipeline del chat, agente y catálogo de 25 herramientas, modo rápido de voz con confirmación, prompts, OCR, generación de presentaciones y documentos, latencia y costos. |
| 09 | [Documentación técnica del frontend web](09-frontend-web.md) | Arranque, rutas, páginas, capa de API, sesión y CSRF, estado con React Query, chat de Sia, visor de presentaciones, design system y build. |
| 10 | [Documentación técnica de la app Android](10-app-android.md) | Arquitectura MVVM con Hilt, red y sesión, funcionamiento sin señal, pantallas, Sia por voz, facturas, escáner "Mis escaneos", tema visual y compilación. |
| 12 | [Despliegue y operación](12-despliegue-y-operacion.md) | Entornos, topología de producción, imagen Docker, puesta en marcha local, variables de entorno, migraciones, despliegue, APK, respaldos y monitoreo. |
| 13 | [Pruebas y aseguramiento de la calidad](13-pruebas-y-calidad.md) | Pruebas automatizadas del backend, la web y Android, cómo ejecutarlas, último resultado, defectos detectados, scripts manuales, herramientas de calidad estática, estrategia de verificación, vacíos de cobertura y recomendaciones. |
| 14 | [Decisiones técnicas, limitaciones y trabajo futuro](14-decisiones-y-limitaciones.md) | Cronología del desarrollo, registro de decisiones (DT-01 a DT-32), limitaciones y deuda técnica (L-01 a L-31) y trabajo futuro priorizado. |
| 15 | [Glosario](15-glosario.md) | Siglas y términos del dominio y del sistema, y correspondencia entre la interfaz, el código y la API. |
| 16 | [Preliminares de factura](16-preliminares-de-factura.md) | Generador de pre-facturas con el formato de la preliminar del portal SUNAT SOL (y, como alternativa, el de la factura impresa): reglas de cálculo (IGV, detracción, crédito, monto en letras) y de armado (descripción, semanas, rango por días trabajados, vencimiento), núcleo reutilizable para siresu, fuentes libres, tablas, API, herramienta de Sia y línea de comandos. |

## 4. Orden de lectura sugerido

### 4.1 Para el jurado de tesis

1. [Visión general del sistema](01-vision-general.md): el problema, los objetivos y el alcance.
2. [Arquitectura del sistema](03-arquitectura.md), secciones 2 a 4, 9 y 12: la solución en conjunto, los flujos principales y las decisiones arquitectónicas.
3. [Asistente Sia](08-asistente-sia.md), secciones 2, 7 y 8: el componente de inteligencia artificial y la confirmación de los registros por voz, que es el aporte central para el usuario principal.
4. [Modelo de datos](05-modelo-de-datos.md), secciones 4 y 9: las entidades y las reglas de cálculo que reemplazan al Excel.
5. [Decisiones técnicas, limitaciones y trabajo futuro](14-decisiones-y-limitaciones.md): la justificación de las decisiones y la evaluación crítica del resultado.
6. [Pruebas y aseguramiento de la calidad](13-pruebas-y-calidad.md): la estrategia de verificación.
7. [Glosario](15-glosario.md), como consulta durante toda la lectura.

### 4.2 Para un desarrollador nuevo

1. [Visión general del sistema](01-vision-general.md) y [Stack tecnológico](02-stack-tecnologico.md).
2. [Arquitectura del sistema](03-arquitectura.md) y [Patrones de diseño](04-patrones-de-diseno.md).
3. [Despliegue y operación](12-despliegue-y-operacion.md), sección 5, para levantar el entorno local.
4. Según el área de trabajo:
   - Backend: [Documentación técnica del backend](06-backend.md), [Modelo de datos](05-modelo-de-datos.md) y [Referencia de la API](07-referencia-api.md).
   - Asistente e IA: [Asistente Sia](08-asistente-sia.md).
   - Web: [Documentación técnica del frontend web](09-frontend-web.md).
   - Android: [Documentación técnica de la app Android](10-app-android.md).
5. [Pruebas y aseguramiento de la calidad](13-pruebas-y-calidad.md) y [Decisiones técnicas, limitaciones y trabajo futuro](14-decisiones-y-limitaciones.md) antes de modificar comportamiento existente.

### 4.3 Consultas frecuentes

| Necesidad | Dónde está |
|---|---|
| Levantar el backend, la web y la app en local | [Despliegue y operación, sección 5](12-despliegue-y-operacion.md#5-puesta-en-marcha-local-paso-a-paso) |
| Variables de entorno y sus valores por defecto | [Despliegue y operación, sección 6](12-despliegue-y-operacion.md#6-variables-de-entorno) |
| Crear o aplicar una migración | [Despliegue y operación, sección 7](12-despliegue-y-operacion.md#7-migraciones-de-base-de-datos-alembic) |
| Agregar un endpoint | [Backend, sección 14](06-backend.md#14-cómo-agregar-un-endpoint-nuevo) |
| Extender la web | [Frontend web, sección 20](09-frontend-web.md#20-guía-rápida-para-extender-el-frontend) |
| Mensajes del WebSocket del chat | [Referencia de la API, sección 4](07-referencia-api.md#4-protocolo-del-websocket-de-chat) |
| Funcionamiento del modo rápido de voz | [Asistente Sia, sección 8](08-asistente-sia.md#8-modo-rápido-de-voz) |
| Diagrama entidad-relación | [Modelo de datos, sección 4](05-modelo-de-datos.md#4-diagrama-entidad-relación) |
| Ejecutar las pruebas | [Pruebas y calidad, sección 9](13-pruebas-y-calidad.md#9-cómo-preparar-y-ejecutar-las-pruebas) |
| Compilar el APK | [App Android, sección 14](10-app-android.md#14-compilación) y [Despliegue y operación, sección 10](12-despliegue-y-operacion.md#10-build-e-instalación-del-apk) |
| Deuda técnica y trabajo pendiente | [Decisiones y limitaciones, secciones 4 y 5](14-decisiones-y-limitaciones.md#4-limitaciones-conocidas-y-deuda-técnica) |
| Generar una preliminar de factura por la API, con Sia o por línea de comandos | [Preliminares de factura, secciones 7 a 9](16-preliminares-de-factura.md#7-api) |

## 5. Cifras de referencia

Estas cifras se repiten en varios documentos y se verificaron contra el código del área de trabajo al 28 de septiembre de 2026. Las que cambió el generador de preliminares de factura (archivos del backend, routers, endpoints, tablas, migraciones, herramientas de Sia y pruebas del backend) se volvieron a verificar el 7 de octubre de 2026, y ese mismo día las que cambió el arreglo de "Mi empresa" (archivos del backend, migraciones y pruebas del backend y de la web).

| Aspecto | Valor |
|---|---|
| Historial de git | 93 commits en la rama `main`, del 16 de mayo al 13 de septiembre de 2026; último commit `2bd46bf` |
| Backend | 114 archivos Python en `Backend/src/` (unas 33 300 líneas); 27 routers bajo `/api` más `GET /health` |
| API | 134 endpoints HTTP y 2 WebSocket (`/api/chat/ws` y `/api/stt/ws`) |
| Base de datos | 22 tablas y 21 migraciones de Alembic en cadena lineal (cabeza `e8c2f4a6b971`) |
| Sia | 25 herramientas en el chat web; 13 en el modo rápido de voz, 4 de ellas con ejecución en seco y confirmación |
| Modelos por defecto | OpenAI `gpt-5.4-mini` (intención, redacción, análisis del dashboard y lectura de facturas con texto), DeepSeek `deepseek-v4-pro` (agente del chat web y detección de vencimientos), OpenAI `gpt-5-mini` (agente de voz, fijo en el código), OpenAI `gpt-4o` (visión), ElevenLabs `scribe_v2_realtime` y `scribe_v2` (voz a texto) y `eleven_turbo_v2_5` (texto a voz) |
| Web | 86 archivos `.ts` y `.tsx` (unas 26 500 líneas); 10 páginas |
| Android | 127 archivos Kotlin (42 049 líneas); 18 ViewModels; `minSdk` 26 y `targetSdk` 36 |
| Pruebas | 1 597 pruebas automatizadas: 1 203 pytest en el backend (971 unitarias y 232 de integración de la API con SQLite en memoria, validadas también contra PostgreSQL 16), 151 Vitest en la web y 243 JVM en Android (una es la plantilla por defecto). En la última ejecución no falló ninguna; 66 están marcadas porque reproducen 28 defectos conocidos. Al 7 de octubre de 2026 el backend reúne 1 837 pruebas pytest (1 773 aprobadas, 61 marcadas y 3 que solo corren contra PostgreSQL, 0 fallidas), 457 de ellas de las preliminares de factura y 152 del arreglo de "Mi empresa"; la web tiene 243 pruebas Vitest (241 aprobadas y 2 `it.fails`, 0 fallidas) y la suite de Android no se volvió a ejecutar |

Los valores de configuración de producción (modelos efectivos, backend de almacenamiento, dominios) no forman parte del repositorio; los documentos citan los valores por defecto de [config.py](../Backend/src/bovapp/config.py) y lo advierten en cada caso.

## 6. Convenciones

- **Base del análisis.** La documentación describe el código al 28 de septiembre de 2026: el último commit de `main` más los cambios del área de trabajo aún no confirmados en git (46 archivos modificados y tres rutas nuevas: [quick_completeness.py](../Backend/src/bovapp/services/quick_completeness.py), [reclassify.py](../Backend/src/bovapp/services/reclassify.py) y `Backend/tests/`). Las funciones que dependen de esos cambios se marcan como "en desarrollo". El generador de preliminares de factura (7 de octubre de 2026, también sin confirmar en git) se describe en su propio documento y sus cifras ya están incluidas en la sección 5.
- **El código manda.** Cuando un comentario, un docstring o la documentación anterior contradicen al código, se documenta lo que hace el código y se señala la discrepancia. Lo que no se pudo confirmar se indica con expresiones como "no se encontró en el código" o "según el comentario de"; las deducciones se marcan como tales.
- **Enlaces.** Las referencias al código son enlaces relativos desde `documentacion/`. La carpeta `Bovapp/` de la app Android está excluida de git por `.gitignore`, de modo que sus enlaces solo funcionan en una copia local que la incluya.
- **Identificadores.** El texto en `monoespaciado` corresponde a nombres reales del código: archivos, clases, funciones, campos, constantes, valores de enumeración y rutas. Los endpoints se escriben con su método y su ruta, y los parámetros de ruta entre llaves (`GET /api/library/documents/{id}`).
- **Terminología.** Se usan de forma uniforme los términos definidos en el [Glosario](15-glosario.md): Sia, modo rápido (también llamado modo de voz), dry run o ejecución en seco, preview o vista previa, tarifa aplicada, tarifa del mes, ingreso extra, alcance, extracurricular, entre otros. Se conservan en inglés los términos que así aparecen en el código o en la práctica de la industria.
- **Identificadores de registro.** Las decisiones arquitectónicas se numeran AD-xx en [Arquitectura del sistema](03-arquitectura.md); las decisiones técnicas DT-xx y las limitaciones L-xx en [Decisiones técnicas, limitaciones y trabajo futuro](14-decisiones-y-limitaciones.md). Los commits se citan por su hash abreviado.
- **Cifras y unidades.** Los montos se expresan en soles (S/). En la prosa se usa la coma decimal y el espacio como separador de miles (0,4 s; 42 049 líneas); los valores copiados del código conservan su notación original (`1.2`, `480`).
- **Diagramas.** Se escriben en Mermaid (diagramas de flujo, de secuencia y entidad-relación) y se visualizan en cualquier visor de Markdown compatible, como el de GitHub.
- **Idioma.** Español neutro, con tratamiento de "tú" cuando hace falta la segunda persona, igual que la interfaz del sistema.

## 7. Mapa del repositorio

| Ruta | Contenido | Documento de referencia |
|---|---|---|
| `Backend/src/bovapp/` | Código del backend: `api/` (routers), `services/` (lógica de dominio, IA y archivos), `models/` (tablas), `schemas/` (validación) | [06](06-backend.md), [07](07-referencia-api.md) |
| `Backend/alembic/` | Migraciones de la base de datos | [05](05-modelo-de-datos.md), [12](12-despliegue-y-operacion.md) |
| `Backend/templates/` | Plantillas de diapositivas (Jinja2 con su manifiesto) y la plantilla Excel `reporte_template.xlsm` | [08](08-asistente-sia.md), [06](06-backend.md) |
| `Backend/scripts/` | Carga de datos de ejemplo, inspección de la plantilla Excel y pruebas manuales de flujos | [13](13-pruebas-y-calidad.md) |
| `Backend/tests/` | Pruebas pytest: `unit/` y `integration/`, con la salvaguarda común en `conftest.py` (aún no confirmadas en git) | [13](13-pruebas-y-calidad.md), [Backend/tests/README.md](../Backend/tests/README.md) |
| `Backend/Dockerfile`, `entrypoint.sh`, `pyproject.toml`, `.env.example` | Imagen del contenedor, arranque, dependencias y plantilla de variables | [12](12-despliegue-y-operacion.md), [02](02-stack-tecnologico.md) |
| `Frontend/src/` | Aplicación web | [09](09-frontend-web.md) |
| `Frontend/tests/`, `Frontend/vitest.config.ts` | Pruebas Vitest de la web (aún no confirmadas en git) | [13](13-pruebas-y-calidad.md), [Frontend/tests/README.md](../Frontend/tests/README.md) |
| `Frontend/template/` | Design system de referencia (colores, tipografía, componentes y maquetas) | [09](09-frontend-web.md), sección 15 |
| `Frontend/vercel.json` | Reglas de reescritura del despliegue de la web: `/api` hacia el backend y el resto de las rutas hacia `index.html` | [12](12-despliegue-y-operacion.md) |
| `Bovapp/` | App Android (fuera de git) | [10](10-app-android.md) |
| `docker-compose.yml` | PostgreSQL, Redis y el backend para el desarrollo local | [12](12-despliegue-y-operacion.md) |
| `scripts/` | Respaldo manual de la base de datos (`backup_db.ps1`) y sus instrucciones | [12](12-despliegue-y-operacion.md), sección 11 |
| `ARCHITECTURE.md` | Documentación anterior del proyecto (junio de 2026) | Ver sección 8 |
| `documentacion/` | Este conjunto de documentos | Este documento |

## 8. Relación con la documentación anterior

El archivo [ARCHITECTURE.md](../ARCHITECTURE.md) de la raíz del repositorio es la versión anterior de la documentación técnica. Se creó en junio de 2026 (commit `8c7491b`, del 2 de junio), no tiene commits posteriores y en el área de trabajo solo tiene correcciones de voseo. Describe un estado del sistema que ya cambió: menciona Whisper para la transcripción (hoy se usa ElevenLabs Scribe), 14 migraciones (hoy son 20) y un despliegue en un servidor privado virtual (VPS) con Docker; trata la app Android solo como trabajo futuro y no cubre el modo rápido de voz, la liquidación del chofer ni los enlaces públicos de presentaciones.

**Esta carpeta reemplaza a `ARCHITECTURE.md`.** Ante cualquier diferencia entre ambos, vale lo descrito aquí. Las diferencias concretas se registran en [Decisiones técnicas, limitaciones y trabajo futuro](14-decisiones-y-limitaciones.md) (limitación L-27) y, para la web, en la sección 19 de [Documentación técnica del frontend web](09-frontend-web.md). El README del design system ([Frontend/template/README.md](../Frontend/template/README.md)) sigue siendo la referencia de las reglas visuales, con las divergencias frente a la interfaz actual que registra la sección 15.8 de [Documentación técnica del frontend web](09-frontend-web.md).

## 9. Mantenimiento de esta documentación

- Al cambiar el código, se actualiza el documento temático correspondiente y, si cambia una cifra de la sección 5, todos los documentos que la repiten.
- Las decisiones nuevas se agregan al registro de [Decisiones técnicas, limitaciones y trabajo futuro](14-decisiones-y-limitaciones.md) con el siguiente identificador DT libre; las limitaciones resueltas se retiran de su sección 4.
- Los términos nuevos se agregan al [Glosario](15-glosario.md) en orden alfabético.
- Cada documento conserva el mismo encabezado y se versiona de forma conjunta: esta es la versión 1.0, de septiembre de 2026.
