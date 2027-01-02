# BovApp

Sistema web para llevar la operación de una flota pequeña de buses (días trabajados, tarifas, gastos, sueldos, comprobantes y documentos), con un asistente que atiende por texto y por voz. Se hizo para Turismo Bova, una empresa familiar de transporte, en reemplazo de las hojas de Excel con las que llevaba sus cuentas.

**Estado:** desplegado y con arreglos salidos de su uso en producción. Aquí están la web y la API; la app Android que describe la documentación no forma parte de este repositorio.

<p>
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-14525e?style=flat-square&logo=fastapi&logoColor=white">
  <img alt="PostgreSQL 16" src="https://img.shields.io/badge/PostgreSQL_16-14525e?style=flat-square&logo=postgresql&logoColor=white">
  <img alt="SQLAlchemy 2.0" src="https://img.shields.io/badge/SQLAlchemy_2.0-14525e?style=flat-square&logo=sqlalchemy&logoColor=white">
  <img alt="React 18" src="https://img.shields.io/badge/React_18-14525e?style=flat-square&logo=react&logoColor=white">
  <img alt="TypeScript" src="https://img.shields.io/badge/TypeScript-14525e?style=flat-square&logo=typescript&logoColor=white">
  <img alt="Tailwind CSS" src="https://img.shields.io/badge/Tailwind_CSS-14525e?style=flat-square&logo=tailwindcss&logoColor=white">
  <img alt="Docker" src="https://img.shields.io/badge/Docker-14525e?style=flat-square&logo=docker&logoColor=white">
</p>

<p align="center">
  <img src="documentacion/capturas/portada.jpg" alt="BovApp en escritorio y en celular: resumen de la flota y calendario de un bus">
</p>

## Qué hace

- **Calendario por bus.** Cada día se marca como trabajado o no, con su tarifa. Hay tarifas por rango de fechas, tarifa del mes y notas por día y por mes.
- **Gastos e ingresos extra.** Por categoría; un gasto puede ser de un bus, repartirse entre varios o ser general del negocio.
- **Sueldo del chofer.** Liquidación semanal a partir de los días trabajados, los viajes y los adelantos.
- **Tablero y avisos.** Ingresos, gastos y ganancia por bus y de la flota, con comentarios redactados por un modelo de lenguaje, y avisos antes de que venzan el SOAT y otros documentos.
- **Informe anual en Excel.** Un archivo `.xlsm` por bus sobre una plantilla con macros.
- **Comprobantes.** Lee el XML de SUNAT sin modelo de lenguaje; a los PDF con texto les extrae el texto y lo pasa a un modelo de lenguaje, y las imágenes y los PDF escaneados van a un modelo de visión. Cada comprobante se enlaza con su gasto o ingreso.
- **Preliminares de factura.** Calcula IGV, detracción, neto, cuotas y monto en letras, y genera el PDF.
- **Biblioteca de documentos.** Carpetas, fechas de vencimiento y lectura del contenido, también de PDF escaneados.
- **Documentos y presentaciones.** Contratos, cotizaciones y cartas en Word o PDF, y presentaciones en PDF o PPTX que se pueden compartir con un enlace de solo lectura.
- **Sia, el asistente.** Chat por texto o dictado, con respuesta hablada opcional. Tiene 25 herramientas para consultar y registrar sobre los mismos datos de la aplicación.

## Capturas

Tomadas en local con una base de datos de demostración: la empresa, los buses, los montos y los documentos son inventados.

<table>
  <tr>
    <td width="50%"><img src="documentacion/capturas/calendario.jpg" alt="Calendario de un bus con el detalle de un día"><br><sub><b>Calendario por bus.</b> Días trabajados y no trabajados del mes, con el detalle de un día: tarifa, gastos e ingresos extra.</sub></td>
    <td width="50%"><img src="documentacion/capturas/tendencia.jpg" alt="Gráficos del tablero"><br><sub><b>Tablero.</b> Gastos por categoría y tendencia mensual de ingresos, gastos y ganancia.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="documentacion/capturas/gastos.jpg" alt="Lista de gastos con filtros"><br><sub><b>Gastos.</b> Lista con filtros por alcance, bus, categoría, factura, fecha y monto.</sub></td>
    <td width="50%"><img src="documentacion/capturas/preliminar.jpg" alt="Formulario de una preliminar de factura"><br><sub><b>Preliminar de factura.</b> Toma los días trabajados del calendario y calcula IGV, detracción y neto.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="documentacion/capturas/notificaciones.jpg" alt="Avisos de documentos por vencer"><br><sub><b>Avisos.</b> Documentos vencidos o por vencer, ordenados por urgencia.</sub></td>
    <td width="50%"><img src="documentacion/capturas/asistente.jpg" alt="Pantalla de inicio del asistente Sia"><br><sub><b>Sia.</b> La pantalla de inicio del asistente, con sugerencias de consulta.</sub></td>
  </tr>
  <tr>
    <td colspan="2"><img src="documentacion/capturas/movil.jpg" alt="Cuatro pantallas de BovApp en un celular"><br><sub><b>En el celular.</b> Resumen, calendario, asistente y avisos.</sub></td>
  </tr>
</table>

## Tecnologías

| Parte | Herramientas |
|---|---|
| API | Python 3.12+, FastAPI 0.115+, SQLAlchemy 2.0 asíncrono, Alembic 1.14+, Pydantic 2 |
| Base de datos | PostgreSQL 16 |
| Web | React 18.3, TypeScript 5.6, Vite 5.4, Tailwind CSS 3.4, TanStack Query 5, React Router 6, Recharts 3, Framer Motion 12 |
| Documentos | Playwright, PyMuPDF, Jinja2, openpyxl, python-docx, python-pptx, LibreOffice |
| Modelos | OpenAI y DeepSeek (asistente y lectura de documentos), ElevenLabs (voz a texto y texto a voz) |
| Despliegue | Docker Compose en local; Vercel (web) y Railway (API); Cloudflare R2 para los archivos |
| Pruebas | pytest y Vitest 3 |

## Arquitectura

```mermaid
flowchart LR
  web["Web<br/>React + Vite"] -->|"HTTP y WebSocket"| api["API<br/>FastAPI"]
  movil["App Android<br/>(fuera de este repositorio)"] --> api
  api --> db[("PostgreSQL")]
  api --> archivos[("Archivos<br/>disco local o Cloudflare R2")]
  api --> llm["OpenAI y DeepSeek<br/>asistente y visión"]
  api --> voz["ElevenLabs<br/>voz a texto y texto a voz"]
```

La web nunca llama directamente a los proveedores de modelos o de voz: todo pasa por la API, que guarda sus claves.

## En cifras

- 12 pantallas en la web.
- 27 routers, 136 operaciones HTTP (más `/health`) y 2 WebSocket.
- 22 tablas y 21 migraciones.
- 25 herramientas del asistente y 15 plantillas de diapositivas.
- Unas 34 300 líneas de Python en `Backend/src` y 31 400 de TypeScript en `Frontend/src`.

## Estructura

```text
Backend/
  src/bovapp/       api/, services/, models/ y schemas/
  alembic/          migraciones
  templates/        diapositivas y plantilla del informe anual
  tests/            pruebas unitarias y de integración
Frontend/
  src/              pages/, components/ y lib/
  tests/            pruebas de la web
  template/         sistema de diseño
documentacion/      documentación técnica
scripts/            respaldo de la base de datos (PowerShell)
docker-compose.yml  PostgreSQL, Redis y la API para desarrollo
```

## Cómo ejecutarlo

Requiere Docker con Compose y Node.js 18 o superior.

1. Copia `Backend/.env.example` como `Backend/.env`.
2. En ese archivo:
   - Cambia `POSTGRES_PASSWORD` por la contraseña que usa el PostgreSQL de `docker-compose.yml`.
   - Define `BOOTSTRAP_ADMIN_EMAIL` y `BOOTSTRAP_ADMIN_PASSWORD`: con ellas se crea la primera cuenta. No hay registro público.
   - Completa `OPENAI_API_KEY`, `DEEPSEEK_API_KEY` y `ELEVENLABS_API_KEY` para usar el asistente, la lectura de comprobantes y la voz.
   - Borra las líneas `OPENAI_MODEL` y `DEEPSEEK_MODEL`: la plantilla trae modelos antiguos y, sin ellas, se usan los de `config.py`.
3. Levanta la base de datos y la API (las migraciones se aplican solas):

```bash
docker compose up -d --build     # API en http://localhost:8000
```

4. Levanta la web:

```bash
cd Frontend
npm install
npm run dev                      # http://localhost:5173
```

Las portadas de las presentaciones admiten una foto de fondo en `Backend/templates/slides/assets/` (`bg_flota.jpg`, `bg_k1r.jpg`, `bg_g5s.jpg` y `bg_p2r.jpg`). El repositorio no incluye fotos, así que salen con fondo azul liso.

Para desplegar, cambia `api.example.com` en `Frontend/vercel.json` por la dirección de tu API, define `VITE_API_URL` con esa misma dirección para los WebSocket y usa un `AUTH_JWT_SECRET` propio.

## Pruebas

No necesitan claves ni conexión a internet. Las de la API usan SQLite, así que se corren sin PostgreSQL; las pocas que piden uno real se omiten.

- **API:** 1 852 pruebas con pytest: 1 786 pasan, 5 se omiten (3 piden un PostgreSQL real y 2 el código de la app Android) y 61 están marcadas como fallo esperado porque documentan errores conocidos.
- **Web:** 243 pruebas con Vitest, todas pasan. Algunas comparan la web con los modelos de `Backend/`, así que necesitan el repositorio completo.

```bash
cd Backend
python -m venv .venv
source .venv/bin/activate        # en Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest

cd ../Frontend
npm test
```

## Sesión y datos

La web inicia sesión con JWT en cookies `httpOnly` y protección CSRF; un cliente móvil usa el token en la cabecera. Los datos se separan por cuenta y hay pruebas de integración dedicadas a ese aislamiento; queda un caso conocido pendiente, marcado en ellas como fallo esperado.

## Documentación

Describe el código tal como estaba a comienzos de octubre de 2026. [ARCHITECTURE.md](ARCHITECTURE.md) es el diseño inicial y se conserva como referencia.

| Documento | Contenido |
|---|---|
| [Índice](documentacion/README.md) | Por dónde empezar |
| [01](documentacion/01-vision-general.md) · [02](documentacion/02-stack-tecnologico.md) | Visión general y tecnologías |
| [03](documentacion/03-arquitectura.md) · [04](documentacion/04-patrones-de-diseno.md) | Arquitectura y patrones de diseño |
| [05](documentacion/05-modelo-de-datos.md) | Modelo de datos |
| [06](documentacion/06-backend.md) · [07](documentacion/07-referencia-api.md) | Backend y referencia de la API |
| [08](documentacion/08-asistente-sia.md) | Asistente Sia: chat, voz y modelos |
| [09](documentacion/09-frontend-web.md) · [10](documentacion/10-app-android.md) | Web y app Android |
| [12](documentacion/12-despliegue-y-operacion.md) · [13](documentacion/13-pruebas-y-calidad.md) | Despliegue, pruebas y calidad |
| [14](documentacion/14-decisiones-y-limitaciones.md) · [15](documentacion/15-glosario.md) | Decisiones, limitaciones y glosario |
| [16](documentacion/16-preliminares-de-factura.md) | Preliminares de factura |

## Limitaciones conocidas

- La placa y el alias de un bus son únicos en toda la instalación, no por cuenta.
- En el chat web, lo que Sia registra se guarda sin pantalla de confirmación.
- Las tareas periódicas corren dentro de la API, una vez por cada proceso.
- No hay monitoreo de errores ni integración continua, y el respaldo de la base es manual.
- Generar el PPTX editable necesita internet, porque carga una librería desde un CDN.
- La interfaz está solo en español y los montos, en soles.

## Autoría

Diseño y desarrollo: [Fabricio Obando](https://github.com/Federjj).

## English summary

- Web system to run a small bus fleet: worked days, daily rates, expenses, driver pay, invoices and documents. Built for Turismo Bova, a family transport company in Peru, to replace its Excel spreadsheets.
- Deployed and fixed from real use. This repository holds the web app and the API; the Android app described in the documentation is not included.
- Includes a fleet calendar, dashboard and expiry notices, an annual Excel report, SUNAT invoice reading, draft invoices, a document library and shareable slide decks.
- Sia, the built-in assistant, works by text or voice and has 25 tools over the same data, using OpenAI, DeepSeek and ElevenLabs.
- Python 3.12, FastAPI, SQLAlchemy 2.0 and PostgreSQL 16; React 18, TypeScript, Vite and Tailwind CSS.
- Data is separated per account and there are integration tests dedicated to that isolation; one known case is still open, marked in them as an expected failure.
- Run it with `docker compose up -d --build` plus `npm install && npm run dev` in `Frontend`, after filling in `Backend/.env`, where `POSTGRES_PASSWORD` must be changed to the one used by the database in `docker-compose.yml`.
- 1,852 backend tests (pytest): 1,786 pass, 5 are skipped (3 need a real PostgreSQL, 2 the Android app code) and 61 are expected failures that document known bugs. All 243 web tests (Vitest) pass. Neither suite needs API keys or network.
- The screenshots were taken locally on a demo database: the company, buses, amounts and documents are made up.
