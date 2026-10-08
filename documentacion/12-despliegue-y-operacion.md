# Despliegue y operación

**Proyecto:** BovApp, sistema de gestión de flota de buses con asistente de voz
**Autor:** Fabricio Obando Gamboa
**Versión del documento:** 1.0, septiembre de 2026

---

## 1. Propósito y alcance

Este documento describe cómo se ejecuta BovApp en cada entorno y cómo se opera en el día a día: la topología de producción, la construcción del contenedor del backend, la puesta en marcha local paso a paso (backend, base de datos, migraciones, web y Android), las variables de entorno, el manejo de migraciones con Alembic, el despliegue del backend y de la web, la construcción e instalación del APK, los respaldos de la base de datos, el monitoreo mediante registros y un procedimiento recomendado de despliegue. Cierra con una guía de problemas frecuentes.

La arquitectura lógica se describe en [Arquitectura del sistema](03-arquitectura.md); la configuración interna del backend (tipos y valores por defecto de cada variable) en [Documentación técnica del backend](06-backend.md); la cadena completa de migraciones en [Modelo de datos](05-modelo-de-datos.md); y la ejecución de pruebas en [Pruebas y aseguramiento de la calidad](13-pruebas-y-calidad.md).

### 1.1 Base del análisis

Todo lo afirmado se verificó en los archivos del repositorio: [docker-compose.yml](../docker-compose.yml), [Backend/Dockerfile](../Backend/Dockerfile), [Backend/entrypoint.sh](../Backend/entrypoint.sh), [Backend/.dockerignore](../Backend/.dockerignore), [Backend/.env.example](../Backend/.env.example), [config.py](../Backend/src/bovapp/config.py), [main.py](../Backend/src/bovapp/main.py), la configuración de Alembic, [Frontend/vercel.json](../Frontend/vercel.json), [Frontend/vite.config.ts](../Frontend/vite.config.ts), los scripts de [scripts/](../scripts/) y los archivos de build de la app Android.

La configuración de las plataformas de hosting (paneles de Railway y Vercel, dominios de la web, valores reales de las variables, plan contratado, volúmenes) no se versiona en el repositorio. Cuando un dato depende de esa configuración se indica expresamente como no verificable desde el código.

Las rutas de archivo se expresan relativas a la raíz del repositorio.

---

## 2. Entornos

El sistema reconoce en la práctica dos entornos, desarrollo local y producción. No se encontró configuración de un entorno intermedio (staging) ni de variantes de build diferenciadas por entorno. La separación se hace exclusivamente mediante variables de entorno; la variable `APP_ENV` existe en [config.py](../Backend/src/bovapp/config.py), pero ningún módulo la lee.

| Aspecto | Desarrollo local con Docker Compose (vía prevista) | Desarrollo local sin Docker (alternativa) | Producción |
|---|---|---|---|
| Backend | Contenedor `bovapp_api` construido desde `Backend/Dockerfile`; Uvicorn con un proceso y `--reload`; código montado en vivo | Uvicorn nativo ejecutado desde `Backend/` | Contenedor construido desde el mismo Dockerfile; `entrypoint.sh` con 2 workers; dominio `api.example.com` |
| Base de datos | Contenedor `postgres:16-alpine`, expuesto en el puerto 5434 del host | El PostgreSQL del compose u otro accesible | PostgreSQL gestionado por la plataforma de hosting (la versión no consta en el repositorio) |
| Archivos de usuario | Disco local; por el montaje del código, quedan en `Backend/data/` | Disco local en una ruta del host | Cloudflare R2 según la recomendación de la plantilla; la configuración efectiva no consta en el repositorio |
| Redis | Contenedor `redis:7-alpine` (sin uso por el código) | No necesario | No necesario |
| Web | Servidor de desarrollo de Vite en el puerto 5173 con proxy de `/api` | Igual | Vercel: build estático con reescrituras (`rewrites`) |
| Android | APK debug apuntando al backend local (requiere un cambio manual en el código) | Igual | APK instalado directamente en los teléfonos; apunta a `https://api.example.com/` |

---

## 3. Topología de producción

```mermaid
flowchart LR
    subgraph usuarios["Usuarios"]
        nav["Navegador web"]
        app["App Android"]
    end
    subgraph vercel["Vercel"]
        spa["SPA estática: build de Vite"]
        rw["Rewrite /api/:path*"]
    end
    subgraph hosting["Hosting del backend: Railway según comentarios del código"]
        api["Contenedor API: entrypoint.sh, Alembic y Uvicorn con 2 workers"]
        pg[("PostgreSQL")]
    end
    r2["Almacenamiento de objetos: Cloudflare R2 o volumen local"]
    ext["Proveedores: OpenAI, DeepSeek y ElevenLabs"]

    nav -->|"HTTPS"| spa
    nav -->|"HTTPS a /api"| rw
    rw -->|"HTTPS a api.example.com"| api
    nav -->|"WSS directo mediante VITE_API_URL"| api
    app -->|"HTTPS y WSS a api.example.com"| api
    api -->|"asyncpg"| pg
    api -->|"API S3 o disco"| r2
    api -->|"HTTPS y WSS"| ext
```

### 3.1 Componentes y evidencia

| Componente | Plataforma | Evidencia en el repositorio |
|---|---|---|
| API FastAPI | Railway | Comentario del [Dockerfile](../Backend/Dockerfile) sobre el plan "Railway Hobby"; comentario de [entrypoint.sh](../Backend/entrypoint.sh); sección "Notas para deploy en Railway" de [.env.example](../Backend/.env.example); URL de ejemplo `*.up.railway.app` en [apiBase.ts](../Frontend/src/lib/apiBase.ts) |
| Dominio de la API | `api.example.com` | Destino del rewrite en [vercel.json](../Frontend/vercel.json) y constante `BASE_URL` en [BovApiConfig.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/api/BovApiConfig.kt) |
| PostgreSQL | Postgres de Railway | [.env.example](../Backend/.env.example) indica mapear `PGHOST`, `PGUSER`, `PGPASSWORD`, `PGDATABASE` y `PGPORT` a las variables `POSTGRES_*`; [scripts/.env.backup.example](../scripts/.env.backup.example) indica obtener la URL de conexión desde el panel de Postgres de Railway |
| Archivos de usuario | Cloudflare R2 (recomendado) o volumen montado en `/app/data` | Sección "Fase 16" de [config.py](../Backend/src/bovapp/config.py), [object_storage.py](../Backend/src/bovapp/services/object_storage.py) y las notas de despliegue de `.env.example` |
| Web | Vercel | [vercel.json](../Frontend/vercel.json) y comentarios de [apiBase.ts](../Frontend/src/lib/apiBase.ts) |
| App Android | Instalación directa del APK | [build.gradle.kts](../Bovapp/app/build.gradle.kts) no define configuración de firma de release; en las salidas de build solo existe la variante debug |

El repositorio no contiene archivos de configuración de Railway (`railway.json`, `railway.toml`), `Procfile`, `nixpacks.toml` ni archivos de otras plataformas, y tampoco flujos de integración continua (no existe `.github/`). La elección de Railway se deduce de los comentarios del código y de la URL de ejemplo; la configuración del servicio (directorio raíz, uso del Dockerfile, puerto, comprobación de salud, variables, plan) reside en el panel de la plataforma. El historial de git muestra que `vercel.json` apuntó primero a la URL pública de Railway (commit `368e6fe`, 2026-06-05) y ese mismo día se cambió al dominio propio (commit `1cbf6fa`).

La documentación anterior (`ARCHITECTURE.md`, sección "13. Deployment") describe un despliegue en un servidor privado virtual con Docker y nginx; esa descripción no corresponde a la configuración actual.

### 3.2 Flujos de red

**Web, peticiones HTTP.** El frontend usa rutas relativas (`/api/...`). En producción, Vercel reescribe `/api/:path*` hacia `https://api.example.com/api/:path*`. Para el navegador la API es del mismo origen que la web, de modo que las cookies de sesión (`bov_access`, `bov_refresh`, `bov_csrf`) quedan asociadas al dominio de la web.

**Web, WebSocket.** Según el comentario de [apiBase.ts](../Frontend/src/lib/apiBase.ts), Vercel no reenvía WebSockets. Por eso `buildWsUrl(path)` construye la URL a partir de `VITE_API_URL` (sustituyendo `http` por `ws`) y el navegador se conecta directamente al backend para `/api/chat/ws` y `/api/stt/ws`. Si `VITE_API_URL` está vacía, se usa `window.location.origin`, que en desarrollo resuelve el proxy de Vite.

El backend autentica el WebSocket aceptando, en este orden, la cabecera `Authorization: Bearer`, el parámetro `?token=` y la cookie `bov_access` ([auth.py](../Backend/src/bovapp/services/auth.py)). La web depende de la cookie. De ello se deduce un requisito de configuración que no puede verificarse desde el repositorio: para que la cookie creada a través del dominio de la web llegue a `api.example.com`, ambos dominios deben compartir el dominio padre y `AUTH_COOKIE_DOMAIN` debe apuntar a él.

**Android.** Retrofit usa `BovApiConfig.BASE_URL`, fijo en el código. Las URL de WebSocket se derivan de la misma constante reemplazando `https://` por `wss://` (o `http://` por `ws://`) y agregan `?token=<jwt>` ([ChatWsClient.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/voice/ChatWsClient.kt), [SttClient.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/voice/SttClient.kt)). La renovación de sesión usa `api/auth/refresh-mobile`. El cliente HTTP compartido de [NetworkModule.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/di/NetworkModule.kt) usa 30 s de conexión y 60 s de lectura y escritura (constantes de `BovApiConfig`).

**Enlaces públicos de presentaciones.** El backend devuelve `share_path = "/api/share/<token>"` ([share.py](../Backend/src/bovapp/api/share.py)) y la web compone el enlace con `window.location.origin`. El enlace público usa, por tanto, el dominio de la web y llega al backend a través del mismo rewrite.

### 3.3 Dependencias externas en tiempo de ejecución

El contenedor del backend necesita salida a Internet hacia los siguientes servicios:

| Servicio | Dirección en el código | Uso |
|---|---|---|
| OpenAI | `https://api.openai.com/v1` ([llm_clients.py](../Backend/src/bovapp/services/llm_clients.py)) | Modo rápido de voz, OCR de facturas, insights del panel y servicios auxiliares |
| DeepSeek | `https://api.deepseek.com/v1` (mismo archivo) | Agente del chat web y extracción automática de fechas de vencimiento de documentos |
| ElevenLabs | `wss://api.elevenlabs.io/v1/speech-to-text/realtime` y `https://api.elevenlabs.io/v1/speech-to-text` ([stt.py](../Backend/src/bovapp/services/stt.py)); `https://api.elevenlabs.io/v1` ([tts.py](../Backend/src/bovapp/services/tts.py)) | Transcripción en tiempo real y por lotes; síntesis de voz |
| Cloudflare R2 | `https://<account_id>.r2.cloudflarestorage.com` o el endpoint configurado | Archivos de usuario cuando `STORAGE_BACKEND=r2` |
| jsDelivr | `https://cdn.jsdelivr.net/npm/dom-to-pptx@latest/...` ([documents.py](../Backend/src/bovapp/services/documents.py)) | Librería cargada por Chromium headless para exportar presentaciones a PPTX editable. Al usar `@latest`, la versión no está fijada |
| Google Fonts | `https://fonts.googleapis.com` y `https://fonts.gstatic.com`, enlazados con `<link>` en las plantillas de `Backend/templates/slides/` | Chromium headless carga las plantillas con `wait_until="networkidle"` al renderizar presentaciones, por lo que el contenedor también descarga esas fuentes. No se verificó el resultado cuando no hay acceso a ellas |

El visor público de presentaciones ([share.py](../Backend/src/bovapp/api/share.py)) también admite Google Fonts en su política de contenido; en ese caso la carga la realiza el navegador del visitante.

---

## 4. Contenedores e imagen del backend

### 4.1 `docker-compose.yml`

[docker-compose.yml](../docker-compose.yml), en la raíz del repositorio, define el entorno de desarrollo:

| Servicio | Imagen o build | Contenedor | Puertos (host:contenedor) | Volumen | Comprobación de salud |
|---|---|---|---|---|---|
| `postgres` | `postgres:16-alpine` | `bovapp_postgres` | `5434:5432` | `postgres_data:/var/lib/postgresql/data` | `pg_isready` cada 5 s, 5 reintentos |
| `redis` | `redis:7-alpine` | `bovapp_redis` | `6379:6379` | `redis_data:/data` | `redis-cli ping` cada 5 s, 5 reintentos |
| `api` | build de `./Backend` con `Dockerfile` | `bovapp_api` | `8000:8000` | `./Backend:/app` (código en vivo) | Ninguna |

Detalles relevantes:

- `api` carga `./Backend/.env` mediante `env_file` y sobrescribe `POSTGRES_HOST=postgres` y `REDIS_HOST=redis`.
- `api` espera a que `postgres` y `redis` estén sanos (`condition: service_healthy`).
- El comando de `api` reemplaza al del Dockerfile: `alembic upgrade head && uvicorn bovapp.main:app --host 0.0.0.0 --port 8000 --reload`. Aplica las migraciones igual que en producción, pero con un solo proceso y recarga automática.
- El puerto 5434 del host evita el conflicto con un PostgreSQL instalado localmente.
- Todos los servicios usan `restart: unless-stopped`.
- Como el código se monta en `/app` y `STORAGE_LOCAL_BASE` apunta por defecto a `/app/data`, los archivos subidos en desarrollo quedan en `Backend/data/` del host.

### 4.2 `Backend/Dockerfile`

La imagen se construye en una sola etapa:

1. Base `python:3.12-slim` con `PYTHONUNBUFFERED=1`, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONPATH=/app/src` y `WORKDIR /app`.
2. Paquetes del sistema: `build-essential` y `libpq-dev`; bibliotecas que requiere Chromium headless de Playwright; fuentes `fonts-liberation` y `fonts-noto-color-emoji`; LibreOffice headless (`libreoffice-impress`, `libreoffice-writer`, `libreoffice-calc`, `libreoffice-core`) y `default-jre-headless`. Según los comentarios, Impress convierte PDF a PPTX editable, Writer convierte DOCX a PDF, Calc convierte hojas de cálculo a PDF para las vistas previas y Java evita fallos en algunos filtros de LibreOffice.
3. Instalador `uv` fijado en la versión 0.5.11 (`COPY --from=ghcr.io/astral-sh/uv:0.5.11`).
4. `COPY pyproject.toml`, `COPY src` y `uv pip install --system -e .`. Se instalan solo las dependencias de ejecución; el extra `dev` (pytest, ruff) no forma parte de la imagen. `COPY src` también lleva a la imagen los archivos del paquete que no son Python, como las fuentes Bitstream Vera y su licencia que usa el PDF de las preliminares de factura (`services/preliminares/fuentes/`); `pyproject.toml` las declara además como `artifacts` para que entren en una distribución construida con hatchling.
5. `playwright install chromium` (aproximadamente 150 MB según el comentario).
6. `COPY . .` para el resto del contexto (`alembic/`, `alembic.ini`, `entrypoint.sh`, `scripts/`, `templates/` y, si existe en el contexto, `tests/`), filtrado por `.dockerignore`. Al redactar este documento `Backend/tests/` no está versionada, de modo que solo entra en las imágenes construidas desde la copia local.
7. `chmod +x /app/entrypoint.sh`, `EXPOSE 8000` y `CMD ["/app/entrypoint.sh"]`.

### 4.3 `Backend/entrypoint.sh`

El script se ejecuta con `set -euo pipefail` y realiza dos pasos:

1. `alembic upgrade head`. Si falla, el script termina y el servidor no arranca. El comentario lo justifica: operar con un esquema desactualizado puede corromper datos.
2. `exec uvicorn bovapp.main:app --host 0.0.0.0 --port 8000 --workers 2 --proxy-headers --forwarded-allow-ips='*'`. Las opciones de proxy permiten que el backend vea la IP real del cliente detrás del balanceador de la plataforma.

```mermaid
sequenceDiagram
    participant P as Plataforma
    participant E as entrypoint.sh
    participant A as Alembic
    participant DB as PostgreSQL
    participant U as Uvicorn
    participant W as Cada worker
    P->>E: inicia el contenedor
    E->>A: alembic upgrade head
    A->>DB: aplica las revisiones pendientes
    alt la migración falla
        E-->>P: termina con error y el contenedor no queda en servicio
    else migraciones aplicadas
        E->>U: exec uvicorn con 2 workers
        U->>W: ejecuta el lifespan de FastAPI
        W->>W: inicializa el almacenamiento de objetos
        W->>DB: crea el primer superadministrador si corresponde
        W->>W: lanza la limpieza de borradores y el scheduler de avisos
    end
```

Las migraciones se ejecutan una sola vez por arranque, antes de que Uvicorn cree los procesos. El `lifespan`, en cambio, se ejecuta en cada worker (ver la sección 4.5).

### 4.4 `Backend/.dockerignore`

Excluye de la imagen los artefactos de Python y cachés, los secretos (`.env` y `.env.*`, salvo `.env.example`; el comentario indica que la plataforma inyecta las variables en tiempo de ejecución), los metadatos de git, los datos locales (`data/`, `media/`, `uploads/`, `*.sqlite`, `*.db`), los archivos de editor y sistema operativo, los cuadernos `*.ipynb`, `docs/` y `README.md`. Las carpetas `tests/` (cuando existe en el contexto) y `scripts/` no se excluyen.

### 4.5 Observaciones operativas sobre la imagen

- **Caché de capas.** El comentario del Dockerfile afirma que la capa de dependencias solo se reconstruye cuando cambia `pyproject.toml`. Sin embargo, `COPY src ./src` se ejecuta antes de `uv pip install`, por lo que cualquier cambio en `src/` invalida esa capa y la de `playwright install chromium`. En la práctica, cada cambio de código reinstala dependencias y Chromium, lo que alarga las construcciones.
- **Usuario y comprobación de salud.** La imagen no define `HEALTHCHECK`; la comprobación de salud depende de la plataforma.
- **Puerto fijo.** `entrypoint.sh` usa siempre el puerto 8000 y no lee una variable `PORT`. La plataforma debe dirigir el tráfico a ese puerto.
- **Dos workers.** Cada worker ejecuta su propio `lifespan`, por lo que en producción la limpieza de borradores de facturas y el scheduler de notificaciones corren duplicados, uno por proceso, y el arranque del superadministrador se evalúa dos veces. El único estado en memoria por proceso encontrado es el diccionario `_locks` de [document_previews.py](../Backend/src/bovapp/services/document_previews.py), que no sincroniza entre procesos. Los archivos temporales en `/tmp` sí se comparten, porque ambos procesos viven en el mismo contenedor. El análisis de estas consecuencias está en la sección 8.3 de [Documentación técnica del backend](06-backend.md).
- **Tamaño.** No se verificó el tamaño de la imagen; incluye Chromium, LibreOffice y un JRE.

---

## 5. Puesta en marcha local paso a paso

### 5.1 Requisitos

| Pieza | Requisito | Fuente |
|---|---|---|
| Backend y base de datos | Docker con Docker Compose | [docker-compose.yml](../docker-compose.yml) |
| Web | Node.js 18 o 20 y posteriores (requisito de Vite 5.4.21 instalado); npm | `engines` de Vite en `node_modules`; el proyecto no fija versión (no hay `.nvmrc` ni `engines` en [package.json](../Frontend/package.json)) |
| Backend sin Docker | Python 3.12 o superior; LibreOffice con `soffice` en el `PATH`; Chromium de Playwright | `requires-python` de [pyproject.toml](../Backend/pyproject.toml); llamadas a `soffice` en los servicios de documentos |
| Android | Android Studio o un JDK compatible; SDK de Android con API 36 | [build.gradle.kts](../Bovapp/app/build.gradle.kts), `gradle/gradle-daemon-jvm.properties` |
| Funciones de IA | Claves de OpenAI, DeepSeek y ElevenLabs | [config.py](../Backend/src/bovapp/config.py) |

Sin claves de IA el sistema arranca y la gestión manual (calendario, gastos, facturas sin OCR, documentos) funciona; el chat, la voz, el OCR y los insights fallarán al invocar al proveedor.

### 5.2 Backend y base de datos con Docker Compose

**Paso 1. Crear el archivo de entorno del backend.**

```bash
cp Backend/.env.example Backend/.env
```

Ajustes necesarios en `Backend/.env`:

- `POSTGRES_PASSWORD` debe coincidir con la contraseña con la que se inicializa el contenedor de PostgreSQL. `docker-compose.yml` toma esa contraseña de la variable `POSTGRES_PASSWORD` del shell (o de un `.env` en la raíz, que no existe) y, en su ausencia, usa su propio valor por defecto, que es distinto del que trae la plantilla. Si no se alinean, la API no puede autenticarse contra la base de datos (ver la sección 14).
- `BOOTSTRAP_ADMIN_EMAIL` y `BOOTSTRAP_ADMIN_PASSWORD` para crear el primer superadministrador al arrancar.
- `OPENAI_API_KEY`, `DEEPSEEK_API_KEY` y `ELEVENLABS_API_KEY` si se desea usar Sia, la voz o el OCR.
- Eliminar las líneas `OPENAI_MODEL` y `DEEPSEEK_MODEL` para usar los modelos por defecto del código (ver la sección 6.3).
- Mantener `AUTH_COOKIE_SECURE=false` y `STORAGE_BACKEND=local`, que ya vienen así en la plantilla.

**Paso 2. Construir y levantar los servicios.**

```bash
docker compose up -d --build
```

La primera construcción es lenta porque instala LibreOffice y Chromium. Al terminar, `api` aplica `alembic upgrade head` sobre la base vacía (las 20 revisiones) y arranca Uvicorn con recarga automática.

**Paso 3. Verificar.**

```bash
curl http://localhost:8000/health
docker compose logs -f api
```

La comprobación de salud devuelve `{"status": "ok"}`. En los registros deben aparecer la aplicación de migraciones, el mensaje `Object storage: disco local` y, si se definieron las variables de arranque, el aviso de creación del superadministrador. La documentación interactiva de FastAPI queda disponible en `http://localhost:8000/docs` (no está deshabilitada en el código).

**Paso 4. Acceso a la base de datos desde el host (opcional).**

```bash
psql -h localhost -p 5434 -U <POSTGRES_USER> <POSTGRES_DB>
```

Operaciones habituales:

| Acción | Comando |
|---|---|
| Ver registros de la API | `docker compose logs -f api` |
| Reiniciar la API | `docker compose restart api` |
| Aplicar cambios de `Backend/.env` | `docker compose up -d --force-recreate api` (la configuración se lee una sola vez por proceso) |
| Detener conservando datos | `docker compose down` |
| Detener y borrar la base local | `docker compose down -v` (elimina los volúmenes `postgres_data` y `redis_data`) |

La contraseña de PostgreSQL solo se fija la primera vez que se crea el volumen `postgres_data`; cambiarla después en las variables no altera la base existente.

### 5.3 Backend sin Docker (alternativa)

Esta vía no está automatizada en el repositorio y tiene particularidades en Windows. Pasos, desde `Backend/`:

```bash
python -m venv .venv
# activar el entorno virtual según el sistema operativo
pip install -e ".[dev]"
playwright install chromium
```

1. Base de datos: puede levantarse solo el contenedor de PostgreSQL con `docker compose up -d postgres` y configurar en `Backend/.env` `POSTGRES_HOST=localhost` y `POSTGRES_PORT=5434`.
2. `STORAGE_LOCAL_BASE` debe apuntar a una ruta existente del host; el valor por defecto `/app/data` es una ruta de contenedor.
3. En Windows, `ZoneInfo("America/Lima")` ([timezone.py](../Backend/src/bovapp/services/timezone.py)) requiere el paquete `tzdata`, que no figura en las dependencias; debe instalarse con `pip install tzdata`.
4. El código usa rutas temporales fijas de estilo Linux (`/tmp/bovapp_uploads`, `/tmp/bovapp_generated`, `/tmp/bovapp_slide_previews` y temporales creados con `tempfile.mkdtemp(dir="/tmp")`). En Windows, Python las interpreta como relativas a la raíz de la unidad actual. Este comportamiento no se probó en este análisis.
5. Migraciones: `alembic upgrade head`. Funciona desde `Backend/` gracias a `prepend_sys_path = src` en [alembic.ini](../Backend/alembic.ini).
6. Servidor: `uvicorn bovapp.main:app --reload --port 8000`. Debe ejecutarse desde `Backend/`, porque `Settings` busca `.env` en el directorio de trabajo.

### 5.4 Frontend web

```bash
cd Frontend
npm install
npm run dev
```

El servidor de desarrollo escucha en `http://localhost:5173`. [vite.config.ts](../Frontend/vite.config.ts) reenvía `/api` a `http://localhost:8000` con `changeOrigin: true` y `ws: true`, de modo que también los WebSockets pasan por el proxy. Con el proxy la web y la API comparten origen y las cookies funcionan sobre HTTP (por eso `AUTH_COOKIE_SECURE` debe ser `false` en local). En desarrollo no se define `VITE_API_URL`.

Scripts disponibles en [package.json](../Frontend/package.json): `dev` (Vite), `build` (`tsc -b && vite build`, genera `Frontend/dist/`) y `preview` (sirve el build localmente). No hay scripts de pruebas ni de lint.

### 5.5 App Android contra el backend local

El proyecto Android está en `Bovapp/`. Esta carpeta está excluida del repositorio git (`/Bovapp/` en [.gitignore](../.gitignore)) y no tiene un repositorio propio, por lo que los enlaces a sus archivos solo funcionan en la copia local del autor.

1. En [BovApiConfig.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/api/BovApiConfig.kt), cambiar `BASE_URL` a `"http://10.0.2.2:8000/"` (10.0.2.2 es la IP del host vista desde el emulador) y agregar temporalmente `android:usesCleartextTraffic="true"` al manifiesto, tal como indica el comentario del archivo. Las URL de WebSocket se derivan solas y también convierten `http://` en `ws://`.
2. Para un emulador x86_64, agregar `"x86_64"` a `ndk.abiFilters` en [build.gradle.kts](../Bovapp/app/build.gradle.kts); por defecto solo se incluyen `arm64-v8a` y `armeabi-v7a`.
3. Para un teléfono físico en la misma red, se usa la IP local de la computadora en lugar de 10.0.2.2; el compose publica el puerto 8000 en el host.
4. Iniciar sesión con el superadministrador creado en el paso 1 de la sección 5.2.
5. Antes de construir un APK para producción, revertir `BASE_URL`, el atributo de tráfico en claro y, si se cambió, el filtro de ABI.

La construcción del APK se describe en la sección 10.

### 5.6 Datos de prueba

[Backend/scripts/seed.py](../Backend/scripts/seed.py) se ejecuta con `docker compose exec api python scripts/seed.py`. Advertencias:

- Borra todos los gastos, registros diarios, tarifas y buses antes de insertar datos ficticios (3 buses, tarifas con cambio en 2025-07-01, unos 90 días de registros y 30 gastos).
- Es anterior al modelo multiusuario y a las tablas de facturas, documentos y gastos compartidos: no asigna `user_id`, por lo que depende del `server_default` que introdujo la migración `7f4b9c2d5e80` (el usuario por defecto), y deja `scope` en su valor por defecto del modelo (`UN_BUS`). No se ejecutó en este análisis; puede fallar o dejar datos incoherentes con el esquema actual.
- El borrado afecta a todos los usuarios, no solo a uno. Además, como las claves foráneas hacia `buses` se declaran en los modelos con `ondelete="CASCADE"` o `"SET NULL"`, borrar los buses elimina también sus ingresos extra, notas y tarifas mensuales, y desvincula facturas y documentos.
- Nunca debe ejecutarse contra producción.

Una alternativa más fiel para probar con datos realistas es restaurar un respaldo de producción en la base local (sección 11.2), teniendo en cuenta que contiene datos reales del negocio.

---

## 6. Variables de entorno

### 6.1 Mecanismo de carga

La configuración del backend se define en la clase `Settings` de [config.py](../Backend/src/bovapp/config.py) (pydantic-settings). Cada campo se lee de la variable de entorno homónima en mayúsculas o, en su defecto, del archivo `.env` del directorio de trabajo; si no existe, se usa el valor por defecto del código. `get_settings()` usa `@lru_cache`, así que cualquier cambio exige reiniciar el proceso.

- **Desarrollo con Compose:** las variables provienen de `Backend/.env` (vía `env_file`, y además el archivo queda visible en `/app/.env` por el montaje).
- **Producción:** `.dockerignore` excluye `.env`; todas las variables se definen en el panel de la plataforma.

La tabla completa con tipos y valores por defecto está en la sección 5.2 de [Documentación técnica del backend](06-backend.md). Aquí se listan desde el punto de vista operativo, sin valores.

### 6.2 Variables del backend

| Variable | Propósito | Desarrollo local | Producción |
|---|---|---|---|
| `POSTGRES_HOST` | Host de PostgreSQL | El compose la fuerza a `postgres`; sin Docker, `localhost` | Host del Postgres gestionado (en Railway, `PGHOST`) |
| `POSTGRES_PORT` | Puerto de PostgreSQL | 5432 dentro de la red del compose; 5434 desde el host | Puerto del Postgres gestionado |
| `POSTGRES_USER` | Usuario de la base de datos | Debe coincidir con el del contenedor | Obligatoria |
| `POSTGRES_PASSWORD` | Contraseña de la base de datos (secreto) | Debe coincidir con la del contenedor | Obligatoria |
| `POSTGRES_DB` | Nombre de la base de datos | Debe coincidir con el del contenedor | Obligatoria |
| `APP_DEBUG` | Activa el modo depuración de FastAPI y el registro de todo el SQL (`echo`) | `true` | `false` |
| `APP_CORS_ORIGINS` | Orígenes permitidos por CORS, separados por comas, con credenciales | Origen de Vite | Origen de la web publicada |
| `APP_ENV` | Declarada; no se lee en el código | Opcional | Opcional |
| `OPENAI_API_KEY` | Credencial de OpenAI (secreto) | Necesaria para voz, OCR e insights | Obligatoria |
| `OPENAI_MODEL` | Modelo por defecto del cliente OpenAI en los servicios auxiliares; el modo rápido de voz usa un modelo fijado en [agent.py](../Backend/src/bovapp/services/agent.py) | Omitir para usar el del código | Omitir o fijar conscientemente |
| `OPENAI_REASONING_EFFORT` | Esfuerzo de razonamiento enviado con el modelo por defecto; vacío significa que no se envía | Omitir | Coherente con `OPENAI_MODEL` |
| `OPENAI_VISION_MODEL` | Modelo de visión para el OCR de facturas y las imágenes del chat | Omitir | Omitir o fijar |
| `DEEPSEEK_API_KEY` | Credencial de DeepSeek (secreto) | Necesaria para el chat web | Obligatoria |
| `DEEPSEEK_MODEL` | Modelo del cliente DeepSeek | Omitir para usar el del código | Omitir o fijar conscientemente |
| `ELEVENLABS_API_KEY` | Credencial de ElevenLabs para transcripción y síntesis (secreto) | Necesaria para la voz | Obligatoria |
| `ELEVENLABS_VOICE_ID` | Voz de la síntesis | Opcional | Opcional |
| `ELEVENLABS_MODEL` | Modelo de síntesis | Opcional | Opcional |
| `AUTH_JWT_SECRET` | Clave de firma de los JWT (secreto). La plantilla sugiere generarla con `openssl rand -hex 32` | Puede quedar el marcador de desarrollo | Obligatoria, aleatoria y privada |
| `AUTH_JWT_ALGORITHM` | Algoritmo de firma | Omitir | Omitir |
| `AUTH_ACCESS_TOKEN_MINUTES` | Vigencia del token de acceso (8 horas por defecto) | Omitir | Omitir |
| `AUTH_REFRESH_TOKEN_DAYS_SHORT` | Vigencia del token de renovación sin "mantener sesión" | Omitir | Omitir |
| `AUTH_REFRESH_TOKEN_DAYS_LONG` | Vigencia del token de renovación con "mantener sesión" (la app Android siempre lo solicita) | Omitir | Omitir |
| `AUTH_COOKIE_SECURE` | Atributo `Secure` de las cookies | `false` (HTTP) | `true` (HTTPS) |
| `AUTH_COOKIE_SAMESITE` | Atributo `SameSite` de las cookies | Omitir | Omitir |
| `AUTH_COOKIE_DOMAIN` | Dominio de las cookies; vacío equivale al host actual | Vacía | Dominio padre compartido por la web y la API, si el WebSocket de la web debe recibir la cookie (sección 3.2) |
| `BOOTSTRAP_ADMIN_EMAIL` | Correo del primer superadministrador, creado al arrancar si no existe ninguno | Definir la primera vez | Definir solo para el primer arranque |
| `BOOTSTRAP_ADMIN_PASSWORD` | Contraseña inicial de ese superadministrador (secreto) | Definir la primera vez | Eliminar tras el primer inicio de sesión (lo recomienda el propio registro de arranque) |
| `BOOTSTRAP_ADMIN_DISPLAY_NAME` | Nombre visible del superadministrador | Opcional | Opcional |
| `STORAGE_BACKEND` | Almacenamiento de archivos: `local` o `r2` | `local` | `r2` según la plantilla, o `local` con un volumen persistente |
| `STORAGE_LOCAL_BASE` | Directorio base cuando el almacenamiento es local, sin barra final | Por defecto `/app/data` en el contenedor | Ruta del volumen, si se usa almacenamiento local |
| `R2_ACCOUNT_ID` | Cuenta de Cloudflare; permite derivar el endpoint | No aplica | Necesaria si no se define `R2_ENDPOINT_URL` |
| `R2_ACCESS_KEY_ID` | Credencial de R2 (secreto) | No aplica | Obligatoria con `r2` |
| `R2_SECRET_ACCESS_KEY` | Credencial de R2 (secreto) | No aplica | Obligatoria con `r2` |
| `R2_BUCKET` | Nombre del bucket | No aplica | Obligatoria con `r2` |
| `R2_ENDPOINT_URL` | Endpoint S3 explícito; tiene prioridad sobre el derivado | No aplica | Opcional |
| `R2_REGION` | Región S3 | No aplica | Omitir |
| `INVOICE_DRAFT_TTL_HOURS` | Antigüedad a partir de la cual se borran los borradores de factura no guardados | Omitir | Omitir |
| `INVOICE_DRAFT_CLEANUP_INTERVAL_MINUTES` | Frecuencia de esa limpieza; cero o negativo la desactiva | Omitir | Omitir |
| `REDIS_HOST`, `REDIS_PORT` | Declaradas; ningún módulo importa Redis | No necesarias | No necesarias |

Con `STORAGE_BACKEND=r2`, la función `_build_backend()` de [object_storage.py](../Backend/src/bovapp/services/object_storage.py) lanza `RuntimeError` si faltan el bucket o las credenciales, o si no hay forma de determinar el endpoint. Como el `lifespan` inicializa el almacenamiento al arrancar, una configuración de R2 incompleta impide el arranque del servidor.

**Parámetros que no se configuran por entorno:** número de workers (2) y puerto (8000) en `entrypoint.sh`; intervalo del scheduler de notificaciones (6 horas) en `main.py`; ventana de aviso de vencimiento (45 días); modelo del modo rápido de voz. Otros valores fijos se listan en la sección 5.4 de [Documentación técnica del backend](06-backend.md).

### 6.3 Diferencias entre la plantilla y el código

[.env.example](../Backend/.env.example) no refleja por completo la clase `Settings`, lo que genera trampas al copiarla tal cual:

- **Modelos.** La plantilla fija `OPENAI_MODEL=gpt-4o-mini` y `DEEPSEEK_MODEL=deepseek-chat`, distintos de los valores por defecto del código. Además, `OPENAI_REASONING_EFFORT` no figura en la plantilla y conserva su valor por defecto, por lo que el cliente enviaría `reasoning_effort` a un modelo sin razonamiento; el propio comentario de [llm_clients.py](../Backend/src/bovapp/services/llm_clients.py) advierte que esos modelos pueden ignorar o rechazar el parámetro. Se recomienda eliminar ambas líneas de modelo del `.env` o, si se fijan, alinear `OPENAI_REASONING_EFFORT`.
- **Contraseña de la base local.** La plantilla trae una contraseña distinta del valor por defecto que usa `docker-compose.yml` para inicializar PostgreSQL (sección 5.2).
- **Variables ausentes.** No incluye `OPENAI_REASONING_EFFORT`, `OPENAI_VISION_MODEL`, `AUTH_JWT_ALGORITHM`, `AUTH_ACCESS_TOKEN_MINUTES`, `AUTH_REFRESH_TOKEN_DAYS_SHORT`, `AUTH_REFRESH_TOKEN_DAYS_LONG`, `AUTH_COOKIE_SAMESITE`, `AUTH_COOKIE_DOMAIN`, `INVOICE_DRAFT_TTL_HOURS` ni `INVOICE_DRAFT_CLEANUP_INTERVAL_MINUTES`.
- **Comentarios desactualizados.** La nota sobre la memoria mínima en Railway menciona Whisper, que ya no se usa (la transcripción la hace ElevenLabs), y la sección de Redis indica agregar un plugin de Redis en Railway, aunque el código no lo utiliza. Algunos comentarios conservan formas de voseo.

### 6.4 Variables de `docker-compose.yml`

El servicio `postgres` se inicializa con `POSTGRES_USER`, `POSTGRES_PASSWORD` y `POSTGRES_DB` interpolados desde el entorno del shell que ejecuta `docker compose` (o desde un `.env` en la raíz del repositorio), con valores por defecto propios. Estas variables no se leen de `Backend/.env`.

### 6.5 Frontend web

La única variable es `VITE_API_URL` ([apiBase.ts](../Frontend/src/lib/apiBase.ts)): URL completa del backend, usada solo para construir las URL de WebSocket en producción. Se define en el panel de Vercel; su valor no consta en el repositorio. Por ser una variable `VITE_`, se incrusta en el build: cambiarla exige reconstruir la web. No existen archivos `.env` en `Frontend/` (`.env.local` y `*.local` están ignorados).

### 6.6 App Android

La app no usa variables de entorno ni `buildConfigField`: la URL del backend es la constante `BovApiConfig.BASE_URL`. Cambiar de entorno implica editar el código y recompilar.

### 6.7 Script de respaldo

[scripts/backup_db.ps1](../scripts/backup_db.ps1) usa `DATABASE_URL` (URL de conexión de PostgreSQL de producción, con credenciales). Se toma del parámetro `-DatabaseUrl`, de la variable de entorno o del archivo `scripts/.env.backup`, que está ignorado por git. La aplicación no usa esta variable.

---

## 7. Migraciones de base de datos (Alembic)

### 7.1 Configuración

- [alembic.ini](../Backend/alembic.ini): `script_location = alembic`, `prepend_sys_path = src` y `sqlalchemy.url` vacío.
- [alembic/env.py](../Backend/alembic/env.py): toma la URL de `get_settings().database_url` (`postgresql+asyncpg://...`, construida a partir de las variables `POSTGRES_*`), usa `Base.metadata` de `bovapp.models` como metadatos objetivo y ejecuta las migraciones en modo asíncrono (`async_engine_from_config` con `NullPool` y `connection.run_sync`). El modo sin conexión (`--sql`) usa `literal_binds=True`.

Como Alembic usa la misma configuración que la aplicación, las migraciones siempre se aplican sobre la base a la que apunta el entorno activo.

### 7.2 Ejecución automática

Las migraciones se aplican solas en cada arranque:

- **Producción:** primer paso de [entrypoint.sh](../Backend/entrypoint.sh). Un error detiene el arranque.
- **Desarrollo con Compose:** primer paso del comando del servicio `api`.

No hace falta, por tanto, ejecutar `alembic upgrade head` a mano después de un despliegue. El comando `docker compose exec api alembic upgrade head` que cita la documentación anterior ya no es necesario.

### 7.3 Estado de la cadena

`Backend/alembic/versions/` contiene 21 revisiones en una cadena lineal con un único head, `e8c2f4a6b971` (agranda `business_profiles.cuenta_bancaria` de 40 a 120 caracteres, 2026-10-07), que sigue a `b6d4f2a8c913` (tablas de las preliminares de factura, 2026-10-07) y esta a `a7f1c3e9d520` (tabla `shared_links`, 2026-09-12). La primera es `885ae501be66` (2026-05-16). Al 7 de octubre de 2026, `b6d4f2a8c913` y `e8c2f4a6b971` están aplicadas en la base de desarrollo local y probadas en PostgreSQL 16 desechables, pero todavía no en producción; el siguiente despliegue aplicará las dos al arrancar el contenedor. La primera es aditiva y la segunda solo agranda un `varchar`, que en PostgreSQL no reescribe la tabla. El `downgrade` de `e8c2f4a6b971` se niega a volver a 40 caracteres si alguna cuenta bancaria es más larga, para no truncar datos. El detalle de cada revisión está en [Modelo de datos](05-modelo-de-datos.md).

El mismo despliegue endurece la validación de "Mi empresa" (CCI de 20 dígitos y no de 20 caracteres; razón social, dirección, ciudad y provincia con los topes del PDF de la preliminar). Los datos ya guardados no se migran: un valor que ya no pasa la validación no impide guardar el resto del perfil (la web manda solo lo que cambió) y se avisa junto al campo, pero conviene corregirlo. Antes de desplegar se pueden listar en producción:

```sql
SELECT id, cci FROM business_profiles WHERE cci IS NOT NULL AND cci !~ '^[0-9]{20}$';
SELECT id FROM business_profiles
 WHERE (ruc IS NOT NULL AND ruc !~ '^[0-9]{11}$') OR (rep_dni IS NOT NULL AND rep_dni !~ '^[0-9]{8}$')
    OR length(razon_social) > 200 OR length(direccion) > 250 OR length(ciudad) > 80 OR length(provincia) > 80;
```

Como la columna `cci` es `varchar(20)`, todo CCI guardado con guiones o espacios tiene menos de 20 dígitos y aparece en la primera consulta: hay que pedir al usuario el CCI correcto (no se puede deducir). Una razón social u otro dato del emisor demasiado largo hace que la preliminar responda 422 con el dato y dónde corregirlo.

### 7.4 Comandos habituales

Dentro del contenedor (`docker compose exec api ...`) o desde `Backend/` sin Docker:

| Acción | Comando |
|---|---|
| Revisión aplicada en la base | `alembic current` |
| Historial de revisiones | `alembic history` |
| Aplicar pendientes | `alembic upgrade head` |
| Generar una revisión a partir de los modelos | `alembic revision --autogenerate -m "descripcion"` |
| Ver el SQL sin ejecutarlo | `alembic upgrade <revisión_actual>:head --sql` (ver la nota siguiente) |
| Revertir una revisión | `alembic downgrade -1` |

El modo `--sql` no dispone de conexión (`op.get_bind()` no devuelve una conexión real), y las revisiones `b8d3c5a91f24`, `e1a2b3c4d5f6`, `f9a8b7c6d5e4` y `a1c2e4f6b8d0` crean tipos ENUM con `op.get_bind()` y `checkfirst=True`. Por ello es previsible que generar el SQL completo desde una base vacía (`alembic upgrade head --sql`) falle, y conviene indicar un rango a partir de la revisión aplicada. No se ejecutó en este análisis.

### 7.5 Pautas para nuevas migraciones

- Revisar siempre el archivo generado por `--autogenerate`: no detecta todos los cambios (por ejemplo, valores nuevos de un tipo ENUM de PostgreSQL).
- Para agregar valores a un ENUM, seguir el patrón de `e5b1c8d2a7f3` y `f6c2d9e3b8a4`: `ALTER TYPE ... ADD VALUE IF NOT EXISTS` dentro de `op.get_context().autocommit_block()`. SQLAlchemy persiste el nombre del miembro del Enum en mayúsculas, que es lo que corrigió `f6c2d9e3b8a4`.
- Preferir cambios aditivos (columnas nuevas anulables, tablas nuevas) para que la versión anterior del backend y las apps ya instaladas sigan funcionando durante la transición (sección 13).
- Probar la migración sobre una copia restaurada de producción (sección 11.2) antes de desplegarla.

### 7.6 Precauciones

- **Reversiones parciales.** Los `downgrade` de las revisiones que agregan valores a `expense_category` no los eliminan, porque PostgreSQL no permite quitar valores de un ENUM de forma simple. En la práctica, la estrategia de reversión ante un problema de datos es restaurar un respaldo, no encadenar `downgrade`.
- **Revisión destructiva histórica.** La revisión `7f4b9c2d5e80` (usuarios y perfil de negocio) ejecuta `DELETE FROM` sobre las tablas de negocio existentes en ese momento. Sobre una base vacía no tiene efecto, pero no debe reaplicarse sobre una base con datos (por ejemplo, bajando por debajo de ella y volviendo a subir).
- **Fallo en producción.** Si una migración falla al arrancar, el contenedor nuevo no queda en servicio. Se revisan los registros de la plataforma, se corrige la migración y se vuelve a desplegar; si la migración dejó cambios parciales, se evalúa restaurar el respaldo previo.

---

## 8. Despliegue del backend

### 8.1 Lo que define el repositorio

- La imagen se construye con [Backend/Dockerfile](../Backend/Dockerfile) usando `Backend/` como contexto.
- El arranque lo gobierna [entrypoint.sh](../Backend/entrypoint.sh): migraciones y Uvicorn con 2 workers en el puerto 8000.
- La comprobación de salud es `GET /health`, que responde `{"status": "ok"}` ([main.py](../Backend/src/bovapp/main.py)). No consulta la base de datos ni los proveedores: indica que el proceso responde, no que el sistema completo funcione. La plantilla `.env.example` recomienda configurar esa ruta como healthcheck en Railway.

### 8.2 Lo que se configura en la plataforma

Los siguientes puntos no constan en el repositorio y deben configurarse en el panel del servicio:

1. Origen del código y directorio raíz del servicio (`Backend/`), construcción con Dockerfile.
2. Puerto de destino 8000.
3. Ruta de comprobación de salud `/health`.
4. Variables de entorno de la sección 6.2, con `APP_DEBUG=false`, `AUTH_COOKIE_SECURE=true`, un `AUTH_JWT_SECRET` propio, las credenciales de la base de datos gestionada y las claves de los proveedores.
5. Almacenamiento persistente: con `STORAGE_BACKEND=r2`, las variables `R2_*`; con `STORAGE_BACKEND=local`, un volumen montado en la ruta de `STORAGE_LOCAL_BASE`. Sin ninguna de las dos opciones, los archivos de usuario se perderían en cada redespliegue, porque el disco del contenedor es efímero.
6. Dominio personalizado `api.example.com`.
7. Recursos: el comentario del Dockerfile considera 2 workers adecuados para el plan Hobby de Railway; la plantilla advierte que 512 MB de memoria no bastan por LibreOffice y Chromium.

No es necesario aprovisionar Redis: aunque el compose lo levanta y `pyproject.toml` declara la dependencia, ningún módulo del backend lo usa.

### 8.3 Disparo del despliegue

No existe configuración en el repositorio que describa cómo se dispara el despliegue. El remoto `origin` es un repositorio de GitHub. Lo habitual en esta combinación de plataformas es la integración con ese repositorio, de modo que un push a `main` provoca la reconstrucción del backend y de la web; hay commits que corrigen errores de `tsc -b` y uno de ellos lo indica en su mensaje (`7056f80`, "build Vercel"; `40c5f57` elimina imports sin uso), lo que es consistente con ese flujo. Esta descripción es una inferencia.

Una consecuencia práctica: la plataforma construye a partir de lo que está en el repositorio remoto, no del árbol de trabajo local. Todo módulo nuevo importado por código versionado debe incluirse en el mismo commit. Al redactar este documento, por ejemplo, [agent.py](../Backend/src/bovapp/services/agent.py) (modificado) importa `services/quick_completeness.py`, y los routers de facturas y biblioteca importan `services/reclassify.py`; ambos archivos aún no están versionados. Confirmar los primeros sin los segundos haría que el backend fallara al importar los módulos, después de aplicar las migraciones.

### 8.4 Estado efímero del contenedor

Un redespliegue reinicia el disco del contenedor. Se pierden:

| Contenido | Ubicación | Efecto |
|---|---|---|
| Adjuntos temporales del chat | `/tmp/bovapp_uploads` (TTL 1 hora) | Un adjunto subido justo antes del redespliegue deja de estar disponible |
| Documentos generados por Sia | `/tmp/bovapp_generated` (TTL 24 horas) | Se pierde solo la caché: el endpoint de descarga de [documents.py](../Backend/src/bovapp/api/documents.py) regenera el archivo a partir de la llamada a herramienta guardada en el mensaje, con algunos segundos de latencia adicional |
| Vistas previas de presentaciones | `/tmp/bovapp_slide_previews` (TTL 24 horas) | Se reconstruyen desde el mensaje guardado en la base de datos |

Los datos persistentes (base de datos y archivos en R2 o en el volumen) no se ven afectados.

---

## 9. Despliegue de la web

### 9.1 Build

El comando de build es `npm run build`, que ejecuta `tsc -b` y luego `vite build`. La configuración de TypeScript es estricta (`strict`, `noUnusedLocals`, `noUnusedParameters`), por lo que un import o una variable sin uso rompe el build. Es la única verificación estática del frontend; no hay ESLint ni pruebas. Antes de publicar conviene ejecutar `npm run build` en local.

El proyecto de Vercel debe usar `Frontend/` como directorio raíz y `dist/` como salida (convención de Vite). Esa configuración, así como el dominio de la web, reside en el panel de Vercel; no existe `.vercel/` en el repositorio.

### 9.2 `vercel.json`

[Frontend/vercel.json](../Frontend/vercel.json) define dos reescrituras:

| Origen | Destino | Propósito |
|---|---|---|
| `/api/:path*` | `https://api.example.com/api/:path*` | Proxy de la API; hace que la API sea del mismo origen que la web y que los enlaces públicos `/api/share/<token>` funcionen con el dominio de la web |
| `/((?!api/\|assets/\|worklets/\|favicon\|robots\|sitemap).*)` | `/index.html` | Respaldo de la SPA para el enrutamiento del lado del cliente |

La exclusión de `worklets/` es necesaria porque `public/worklets/pcm-recorder-processor.js`, el AudioWorklet que captura audio PCM para el dictado ([useStt.ts](../Frontend/src/lib/useStt.ts)), debe servirse como archivo real y no como `index.html`.

### 9.3 Configuración dependiente de la plataforma

- `VITE_API_URL` debe contener la URL del backend para que el chat y el dictado de la web abran sus WebSockets.
- `APP_CORS_ORIGINS` y `AUTH_COOKIE_DOMAIN` en el backend deben ser coherentes con el dominio de la web (sección 3.2).
- Cambiar el dominio de la API exige actualizar `vercel.json` (y volver a desplegar la web), `VITE_API_URL` y `BovApiConfig.BASE_URL` en Android (y distribuir un APK nuevo).

---

## 10. Build e instalación del APK

### 10.1 Configuración de build

| Elemento | Valor | Fuente |
|---|---|---|
| Gradle (wrapper) | 8.12 | `gradle/wrapper/gradle-wrapper.properties` |
| JDK del daemon de Gradle | 21 (toolchain resuelto con foojay) | `gradle/gradle-daemon-jvm.properties`, [settings.gradle.kts](../Bovapp/settings.gradle.kts) |
| Android Gradle Plugin / Kotlin / KSP | 8.9.1 / 2.1.20 / 2.1.20-1.0.32 | [libs.versions.toml](../Bovapp/gradle/libs.versions.toml) |
| `compileSdk` / `targetSdk` / `minSdk` | 36 / 36 / 26 | [build.gradle.kts](../Bovapp/app/build.gradle.kts) |
| Destino de bytecode | Java 17 | Mismo archivo |
| `applicationId` | `com.bova.Bovapp` | Mismo archivo |
| `versionCode` / `versionName` | 1 / "1.0" | Mismo archivo |
| ABIs incluidas | `arm64-v8a`, `armeabi-v7a` | Mismo archivo |
| Memoria del daemon | `-Xmx4096m` | `gradle.properties` |

### 10.2 Comandos

En Windows con Git Bash, cuando `JAVA_HOME` no está definido, puede usarse el JDK que incluye Android Studio:

```bash
cd Bovapp
export JAVA_HOME="/c/Program Files/Android/Android Studio/jbr"
./gradlew :app:assembleDebug
```

| Tarea | Comando | Resultado |
|---|---|---|
| APK debug | `./gradlew :app:assembleDebug` | `Bovapp/app/build/outputs/apk/debug/app-debug.apk` |
| Solo compilar Kotlin | `./gradlew :app:compileDebugKotlin` | Verificación rápida sin empaquetar |
| Pruebas unitarias JVM | `./gradlew :app:testDebugUnitTest` | Ver [Pruebas y aseguramiento de la calidad](13-pruebas-y-calidad.md) |
| Build sin red | Agregar `--offline` | Requiere cachés de Gradle ya pobladas |

No conviene ejecutar dos procesos de Gradle a la vez sobre el mismo proyecto.

**Primer build con red.** Además de descargar dependencias, el script [download-tflite.gradle.kts](../Bovapp/app/download-tflite.gradle.kts), enganchado a `preBuild`, descarga el modelo `fairscan-segmentation-model.tflite` (v1.2.0) desde las releases de GitHub y lo empaqueta como asset. Ningún archivo de `app/src/main` hace referencia a ese modelo: es un resto del escáner propio que fue reemplazado por Google ML Kit Document Scanner. Lo mismo ocurre con el repositorio JitPack declarado en `settings.gradle.kts` para OpenCV. Ambos añaden peso al APK y una dependencia de red en el build sin aportar funcionalidad; su retiro se registra en [Decisiones técnicas, limitaciones y trabajo futuro](14-decisiones-y-limitaciones.md).

### 10.3 Firma y variantes

- La variante `release` no define `signingConfig` y tiene `isMinifyEnabled = false`. Un `assembleRelease` produciría un APK sin firmar que no puede instalarse.
- La variante que se construye e instala es `debug`, firmada con la clave de depuración que las herramientas de Android generan en cada equipo (`~/.android/debug.keystore`). En las salidas de build solo existe `app-debug.apk`.
- Un APK debug es depurable y [NetworkModule.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/di/NetworkModule.kt) activa en ese caso el registro HTTP detallado en Logcat.
- No se encontró configuración de publicación en Google Play.

### 10.4 Instalación

Con el teléfono conectado por USB y la depuración activada:

```bash
adb install -r Bovapp/app/build/outputs/apk/debug/app-debug.apk
```

La opción `-r` reinstala sobre la versión existente conservando los datos de la app. Como alternativa, se copia el APK al teléfono y se instala desde el gestor de archivos, autorizando la instalación de orígenes desconocidos.

Precauciones:

- **Firma consistente.** Android solo permite actualizar una app con un APK firmado con la misma clave. Si el APK se construye en otra computadora (con otra clave de depuración), la instalación sobre la existente falla y exige desinstalar primero, lo que borra los datos locales: la sesión guardada y los PDF de "Mis escaneos" que no se hayan subido. Conviene construir siempre en la misma máquina o definir una clave de firma propia y respaldarla.
- **Versión.** `versionCode` y `versionName` nunca se han incrementado, por lo que no es posible distinguir desde el teléfono qué build está instalado. Se recomienda incrementarlos en cada entrega.
- **Configuración de producción.** Antes de construir, confirmar que `BASE_URL` apunta a `https://api.example.com/` y que no quedó el atributo de tráfico en claro de las pruebas locales.

### 10.5 Resguardo del código Android

`Bovapp/` está excluida de git y no tiene repositorio propio: el código de la app existe únicamente en la computadora de desarrollo. Mientras no se versione, debe incluirse en los respaldos del equipo; esta situación se registra como riesgo en [Decisiones técnicas, limitaciones y trabajo futuro](14-decisiones-y-limitaciones.md).

---

## 11. Respaldos de la base de datos

### 11.1 Script `scripts/backup_db.ps1`

[scripts/backup_db.ps1](../scripts/backup_db.ps1) es un script de PowerShell de ejecución manual que genera un volcado de la base de producción. [scripts/INSTURCCIONES.txt](../scripts/INSTURCCIONES.txt) indica ejecutarlo desde la raíz del repositorio:

```powershell
.\scripts\backup_db.ps1
```

Funcionamiento:

1. **URL de conexión.** Prioridad: parámetro `-DatabaseUrl`, variable de entorno `DATABASE_URL` y, por último, la línea `DATABASE_URL=...` del archivo `scripts/.env.backup`. La plantilla [scripts/.env.backup.example](../scripts/.env.backup.example) indica obtener la URL desde Railway, en Postgres, opción Connect, "Postgres Connection URL". Si no encuentra la URL, termina con un mensaje que enumera las tres opciones.
2. **Localización de `pg_dump`.** Primero en el `PATH`; si no está, en `C:\Program Files\PostgreSQL\<versión>\bin\` o `C:\Program Files (x86)\PostgreSQL\...`. La intención declarada es tomar la versión más alta, pero los directorios se ordenan por nombre como texto (`Sort-Object Name -Descending`), no numéricamente; con varias versiones instaladas conviene tener la deseada en el `PATH`. El encabezado del script sugiere instalar las herramientas cliente con Scoop, Chocolatey o el instalador oficial.
3. **Volcado.** `pg_dump <url> -F c -Z 9 --no-owner --no-acl -f scripts/backups/bovapp_<yyyy-MM-dd_HH-mm-ss>.dump`: formato personalizado (permite restauración selectiva), compresión máxima y sin propietarios ni permisos, para poder restaurarlo en otra base. Si falla, borra el archivo parcial y termina con error.
4. **Rotación.** Conserva los `-KeepLast` volcados más recientes por fecha de modificación (14 por defecto) y borra el resto.

`scripts/.env.backup` y `scripts/backups/` están ignorados por git. Si la política de ejecución de PowerShell impide correr scripts locales, puede invocarse con `powershell -ExecutionPolicy Bypass -File .\scripts\backup_db.ps1`, que afecta solo a esa ejecución.

La versión de `pg_dump` debe ser igual o superior a la versión mayor del servidor de producción; `pg_dump` se niega a volcar desde un servidor más nuevo. La versión del servidor de producción no consta en el repositorio.

### 11.2 Restauración

El propio script documenta la restauración:

```bash
pg_restore --clean --if-exists -d "<url_destino>" <archivo.dump>
```

Para probar migraciones o reproducir un problema con datos reales en el entorno local:

```bash
docker compose up -d postgres
pg_restore --clean --if-exists --no-owner -d "postgresql://<usuario>:<contraseña>@localhost:5434/<base>" scripts/backups/bovapp_<fecha>.dump
docker compose up -d api
```

Al arrancar, `api` aplica las migraciones que falten entre la versión del volcado y la del código. La base local contendrá datos reales del negocio y debe tratarse con el mismo cuidado que producción.

Restaurar sobre la base de producción reemplaza su contenido por el del volcado; los cambios posteriores al respaldo se pierden. Es la última opción de reversión (sección 13.5).

### 11.3 Qué no cubre el respaldo

| Contenido | Situación |
|---|---|
| Archivos de usuario (facturas, documentos, logo, hoja membretada, vistas previas) | Viven en R2 o en el volumen; el script no los respalda. Un volcado restaurado sin sus archivos deja registros que apuntan a objetos inexistentes |
| Archivos temporales de `/tmp` | Efímeros por diseño (sección 8.4) |
| Datos locales de la app Android (sesión, escaneos no subidos) | Solo existen en cada teléfono |
| Código de la app Android | Fuera de git (sección 10.5) |

### 11.4 Recomendaciones

- No existe respaldo automático programado en el repositorio (ni tarea programada, ni cron, ni configuración de la plataforma). Se recomienda ejecutarlo con una frecuencia fija y, de forma obligatoria, antes de cada despliegue que incluya migraciones.
- Copiar periódicamente la carpeta `scripts/backups/` fuera de la computadora de desarrollo; la rotación la mantiene acotada.
- Verificar de vez en cuando que un volcado se restaura correctamente en la base local.
- Evaluar un respaldo o versionado del bucket de R2 para los archivos de usuario.

---

## 12. Monitoreo y registros

### 12.1 Comprobación de salud

`GET /health` devuelve `{"status": "ok"}` sin tocar la base de datos. Sirve para que la plataforma detecte que el proceso responde; una base caída o una clave de proveedor inválida no se reflejan en ella.

### 12.2 Registros del backend

El único canal de observación son las salidas estándar y de error del contenedor. En producción se consultan desde el panel de la plataforma; en desarrollo, con `docker compose logs -f api`.

- [main.py](../Backend/src/bovapp/main.py) adjunta al logger `bovapp` un `StreamHandler` hacia `stdout` con nivel INFO, formato `[%(asctime)s] [%(levelname)s] %(name)s: %(message)s` (hora `HH:MM:SS`) y `propagate=False`, para que la configuración de Uvicorn no lo anule. Todos los módulos usan `logging.getLogger(__name__)` bajo ese espacio.
- Uvicorn añade sus propios registros de arranque y de acceso.
- Alembic registra en INFO, por la salida de error, la aplicación de cada revisión ([alembic.ini](../Backend/alembic.ini)).
- Con `APP_DEBUG=true` el motor de SQLAlchemy registra cada sentencia SQL; en producción esto genera volumen innecesario y expone datos en los registros.

Mensajes útiles para diagnóstico:

| Mensaje (fragmento) | Origen | Significado |
|---|---|---|
| `Running database migrations...` y `Migrations applied.` (precedidos de un símbolo) | `entrypoint.sh` | Inicio y fin de las migraciones en producción |
| `Object storage: Cloudflare R2` u `Object storage: disco local` | `object_storage.py` | Almacenamiento activo; confirma la configuración efectiva |
| `Bootstrap admin creado` / `Bootstrap admin saltado` / `ya existe un superadmin` | `main.py` | Resultado del arranque del superadministrador |
| `Limpieza de borradores de facturas activa` | `main.py` | La tarea periódica se lanzó |
| `Scheduler de notificaciones activo: cada 6 h.` | `main.py` | La tarea de avisos se lanzó |
| `Notificaciones reconciliadas: users=... created=... updated=... deleted=...` | `notifications_scheduler.py` | Resultado de una pasada con cambios |
| `Falla en el scheduler de notificaciones` / `Falla en la limpieza de borradores de facturas` | Tareas periódicas | Error tolerado; la tarea sigue en la siguiente vuelta |
| `quick_mode ronda=...`, `quick_mode completitud: ...`, `quick_mode recuperación: ... (Nms)` | [agent.py](../Backend/src/bovapp/services/agent.py) | Traza del modo rápido de voz: herramientas por ronda, montos no registrados y duración de la ronda de recuperación |
| `agente: falló el LLM` | `agent.py` | Error del proveedor de IA tras los reintentos |

Como en producción hay dos workers, las líneas que emite el `lifespan` y las de las tareas periódicas aparecen duplicadas; las de `entrypoint.sh`, no.


### 12.3 Tareas en segundo plano

| Tarea | Frecuencia | Configuración | Efecto |
|---|---|---|---|
| Limpieza de borradores de factura | Al arrancar y cada `INVOICE_DRAFT_CLEANUP_INTERVAL_MINUTES` (mínimo 60 s) | `INVOICE_DRAFT_TTL_HOURS`, `INVOICE_DRAFT_CLEANUP_INTERVAL_MINUTES` | Borra facturas no guardadas más antiguas que el TTL |
| Scheduler de notificaciones | Al arrancar y cada 6 horas | Fijo en `main.py` | Por cada usuario, intenta extraer con DeepSeek la fecha de vencimiento de hasta 10 documentos que no la tienen y reconcilia los avisos de vencimiento (ventana de 45 días) |

Ambas tareas capturan sus excepciones, las registran como advertencia y continúan. El detalle funcional está en la sección 8 de [Documentación técnica del backend](06-backend.md).

### 12.4 Límites y tiempos útiles para el diagnóstico

| Parámetro | Valor | Ubicación |
|---|---|---|
| Tiempo máximo del cliente OpenAI / DeepSeek | 60 s / 120 s | [llm_clients.py](../Backend/src/bovapp/services/llm_clients.py) |
| Reintentos de los clientes LLM | Hasta 2 ante errores de conexión y HTTP 429, 500, 502, 503 y 504; uno solo ante un tiempo agotado; los demás códigos de error no se reintentan | Mismo archivo |
| Iteraciones del agente / historial | 12 / 30 mensajes | [agent.py](../Backend/src/bovapp/services/agent.py) |
| Tiempo de la ronda de recuperación en voz | 6 s | `_RECOVERY_TIMEOUT_S` en `agent.py` |
| Tamaño máximo de factura / documento | 15 MB / 15 MB | `api/invoices.py`, `services/documents_storage.py` |
| Adjunto del chat | 10 MB | `services/pdf_uploads.py` |
| Logo / hoja membretada | 2 MB / 5 MB | `api/business.py` |
| Texto por petición de síntesis de voz | 2000 caracteres | `api/tts.py` |
| Tiempos del cliente Android (conexión / lectura) | 30 s / 60 s | [BovApiConfig.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/api/BovApiConfig.kt) |

### 12.5 Registros de los clientes

- **Web:** solo la consola del navegador; no hay recolección remota de errores.
- **Android:** logcat. En builds depurables el interceptor HTTP registra cuerpos completos (sección 10.3).

### 12.6 Lo que no existe

No se encontraron en el código herramientas de monitoreo de aplicaciones (Sentry u otras), métricas (Prometheus, OpenTelemetry), alertas, identificadores de petición ni limitación de tasa. El consumo y los errores de OpenAI, DeepSeek y ElevenLabs solo pueden seguirse desde los paneles de cada proveedor. La detección de fallos depende de los registros y de los reportes de los usuarios.

---

## 13. Procedimiento recomendado de despliegue

### 13.1 Principio: backend primero, APK después

El backend es único para la web y para Android, y cada cliente se actualiza de forma distinta:

- La web se actualiza para todos los usuarios en cuanto Vercel publica el build.
- La app Android se actualiza a mano, teléfono por teléfono, y apunta siempre a la URL fija de producción.

De ahí se desprenden dos reglas:

1. **El backend se despliega antes que el APK.** Una app nueva que llama a un endpoint aún inexistente recibe el 404 genérico de FastAPI (`"Not Found"`), que la app traduce al mensaje "Esta función necesita la última versión del servidor." (`MSG_OLD_SERVER` en [ApiResult.kt](../Bovapp/app/src/main/java/com/bova/Bovapp/data/api/ApiResult.kt)).
2. **El backend nuevo debe seguir sirviendo al APK ya instalado.** Los cambios en la API y en el esquema deben ser aditivos: endpoints y campos nuevos sí; eliminar o renombrar campos que la app instalada usa, no, hasta que todos los teléfonos tengan la versión nueva.

Para la web la regla es análoga: como es previsible que el build de la web termine antes que la imagen del backend (que instala LibreOffice y Chromium), un frontend que depende de endpoints nuevos puede quedar publicado unos minutos antes que ellos. Si el cambio lo exige, se sube primero el commit del backend, se espera a que esté en servicio y luego se sube el de la web.

### 13.2 Lista de verificación previa

- `git status` limpio respecto a lo que se va a publicar: ningún módulo sin versionar importado por código versionado (sección 8.3).
- Pruebas del backend ejecutadas y en verde ([Pruebas y aseguramiento de la calidad](13-pruebas-y-calidad.md)).
- `npm run build` del frontend sin errores.
- Compilación de Android sin errores y `BASE_URL` de producción.
- Si hay migraciones: revisadas, probadas sobre una copia restaurada y compatibles con la versión anterior del backend.
- Si cambia una validación de datos que ya existen (como la de "Mi empresa" del 7 de octubre de 2026, sección 7.3), consultar en producción qué filas dejarían de pasarla.
- Variables de entorno nuevas, si las hay, ya definidas en la plataforma antes del despliegue.
- Respaldo de la base de datos recién generado.

### 13.3 Pasos

```mermaid
flowchart TD
    a["Cambios listos y verificados en local"] --> b{"¿Incluye migraciones?"}
    b -->|"Sí"| c["Respaldo con backup_db.ps1 y prueba de la migración sobre la copia restaurada"]
    b -->|"No"| d["Respaldo rutinario con backup_db.ps1"]
    c --> e["Push de los cambios del backend a main"]
    d --> e
    e --> f["Revisar registros: migraciones aplicadas, almacenamiento activo, servidor en marcha"]
    f --> g{"¿Arranque correcto y /health responde?"}
    g -->|"No"| h["Diagnosticar en registros, corregir o revertir"]
    g -->|"Sí"| i["Push o despliegue de la web y verificación en el navegador"]
    i --> j["Build del APK con la URL de producción"]
    j --> k["Instalación en cada teléfono con adb install -r"]
    k --> l["Pruebas de humo en web y Android"]
```

1. **Respaldar** la base de producción con `.\scripts\backup_db.ps1`.
2. **Publicar el backend** (push a `main`, según el flujo inferido en la sección 8.3).
3. **Verificar el arranque** en los registros de la plataforma: fin de migraciones, línea `Object storage: ...` con el almacenamiento esperado, ausencia de errores de importación y respuesta de `/health`.
4. **Publicar la web** y verificar el build en Vercel.
5. **Construir el APK** (`./gradlew :app:assembleDebug`) con la configuración de producción y, de preferencia, con `versionCode` incrementado.
6. **Instalar** en cada teléfono con `adb install -r` o copiando el archivo.
7. **Pruebas de humo** (sección 13.4).

### 13.4 Verificación posterior

| Área | Prueba mínima |
|---|---|
| Sesión | Inicio de sesión en la web y en Android |
| Calendario | Abrir el mes actual de un bus y marcar o consultar un día |
| Movimientos | Registrar y borrar un gasto de prueba |
| Sia en la web | Una consulta simple por chat (valida el WebSocket directo y DeepSeek) |
| Voz en Android | Un dictado corto con confirmación "Listo" (valida transcripción, modo rápido y síntesis) |
| Archivos | Abrir una factura o un documento existente (valida el almacenamiento persistente) |
| Avisos | Revisar que el panel de avisos cargue |

### 13.5 Reversión

| Situación | Acción |
|---|---|
| El backend nuevo falla sin haber migrado | Revertir el commit (`git revert`) y volver a publicar, o redesplegar la versión anterior desde el panel de la plataforma si lo permite |
| La migración falló a medio camino | El contenedor nuevo no queda en servicio. Corregir la migración y volver a desplegar; si dejó cambios parciales, evaluar la restauración del respaldo |
| La migración se aplicó pero el código nuevo tiene errores | Revertir el código solo si la versión anterior tolera el esquema nuevo (por eso se exigen cambios aditivos); `alembic downgrade` no revierte valores de ENUM |
| Corrupción o pérdida de datos | Restaurar el respaldo previo con `pg_restore` (sección 11.2), asumiendo la pérdida de los cambios posteriores |
| APK defectuoso | Reinstalar el APK anterior con `adb install -r -d` (permite bajar de versión con la misma firma). Conviene conservar el último APK estable |
| Web defectuosa | Revertir el commit o volver al despliegue anterior desde el panel de Vercel |

---

## 14. Problemas frecuentes

| Síntoma | Causa probable | Solución |
|---|---|---|
| La API local no arranca: error de autenticación de PostgreSQL | La contraseña de `Backend/.env` no coincide con la que inicializó el volumen `postgres_data` | Alinear `POSTGRES_PASSWORD` con la del contenedor; si el volumen ya se creó con otra, usar esa o recrear el volumen con `docker compose down -v` (borra la base local) |
| El contenedor se reinicia en bucle tras un despliegue | Falló `alembic upgrade head` o la importación de un módulo | Revisar los registros; corregir la migración o incluir el módulo faltante en el commit |
| Error `STORAGE_BACKEND=r2 pero falta config R2...` al arrancar | Variables `R2_*` incompletas | Definir bucket, credenciales y `R2_ENDPOINT_URL` o `R2_ACCOUNT_ID` |
| En local el inicio de sesión web no persiste | `AUTH_COOKIE_SECURE=true` sobre HTTP | Usar `false` en local |
| En producción la web funciona pero el chat o el dictado no conectan | `VITE_API_URL` ausente o incorrecta, o la cookie no llega al dominio de la API | Revisar `VITE_API_URL` y reconstruir la web; revisar `AUTH_COOKIE_DOMAIN` (sección 3.2) |
| El build de Vercel falla sin cambios funcionales | Import o variable sin uso detectado por `tsc -b` | Ejecutar `npm run build` en local y corregir |
| Rutas de la web devuelven 404 al recargar | Falta el respaldo de SPA | Verificar la segunda reescritura de `vercel.json` |
| El dictado web no inicia | El AudioWorklet se sirve como `index.html` | Verificar la exclusión de `worklets/` en `vercel.json` |
| El emulador no conecta con el backend local | URL de producción, tráfico en claro bloqueado o ABI no incluida | Seguir la sección 5.5 |
| `ZoneInfoNotFoundError` al correr el backend en Windows | Falta la base de zonas horarias | `pip install tzdata` |
| Las vistas previas de documentos Office fallan fuera de Docker | `soffice` no está en el `PATH` | Instalar LibreOffice y agregarlo al `PATH` |
| La exportación a PPTX editable falla | Sin salida a jsDelivr o cambio incompatible en `dom-to-pptx@latest` | Verificar la conectividad; considerar fijar la versión |
| La instalación del APK falla por firma | El APK se firmó con otra clave de depuración | Construir en la misma máquina o desinstalar (se pierden los datos locales de la app) |
| `pg_dump` rechaza la conexión por versión | Cliente más antiguo que el servidor | Instalar herramientas cliente de una versión igual o superior |
| Respuestas de IA con error y la gestión manual funciona | Clave inválida, saldo agotado o caída del proveedor | Revisar los registros (`agente: falló el LLM`) y el panel del proveedor |

---

## 15. Limitaciones operativas conocidas

Resumen de los puntos de este documento que afectan la operación; el análisis y las propuestas están en [Decisiones técnicas, limitaciones y trabajo futuro](14-decisiones-y-limitaciones.md).

- Configuración de hosting fuera del repositorio (Railway y Vercel) y sin integración continua.
- Respaldo de base de datos manual; los archivos de usuario no se respaldan.
- Código de la app Android fuera de git y distribución por APK debug sin versión incrementada.
- Tareas periódicas duplicadas por los dos workers de Uvicorn.
- Comprobación de salud superficial y ausencia de monitoreo, métricas y alertas.
- Capas de la imagen Docker que se invalidan con cualquier cambio de código.
- Plantilla `.env.example` desalineada con `config.py`.
- Redis declarado en el compose y en las dependencias sin uso en el código.
- Dependencia de red en tiempo de ejecución hacia jsDelivr (con versión no fijada) y Google Fonts, y en tiempo de build hacia GitHub y JitPack por restos del escáner eliminado.
