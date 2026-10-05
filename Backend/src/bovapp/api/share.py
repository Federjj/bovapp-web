"""Compartir presentaciones por link público de solo-lectura (Fase 15).

Modelo de seguridad (ver también models/shared_link.py):
  - El link lleva un token capability de 256 bits (`secrets.token_urlsafe(32)`).
    Imposible de adivinar/enumerar. 404 genérico si es inválido o revocado.
  - Los endpoints públicos (`GET /{token}` y `/{token}/slides/{n}`) NO usan auth
    ni cookies: solo reconstruyen y sirven ESE preview del dueño. Nunca tocan la
    sesión del visitante ni aceptan template/data por la URL.
  - Aislamiento del contenido: el visor mete cada slide en un <iframe sandbox>
    (allow-scripts, SIN allow-same-origin → origen opaco, no puede leer cookies
    ni el DOM del visor). CSP estricta + `noindex` + `Cache-Control: no-store`.
  - Revocable: `POST /{token}/revoke` marca `revoked_at` y el link deja de servir
    al instante.

Crear/revocar exige sesión (eres el dueño); ver NO (ese es el punto del link).
"""
from __future__ import annotations

import html
import logging
import secrets
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.api.slide_previews import load_preview_for_user
from bovapp.db import get_db
from bovapp.models import SHARE_RESOURCE_TYPES, SharedLink, User
from bovapp.services.auth import get_current_user, require_csrf

logger = logging.getLogger(__name__)

router = APIRouter()


# ─────────────────────────── Schemas ───────────────────────────

class CreateShareRequest(BaseModel):
    resource_type: Literal["slide_preview"]
    resource_ref: str  # el preview_id


class ShareOut(BaseModel):
    token: str
    resource_type: str
    resource_ref: str
    # Path público relativo. El frontend antepone su origin
    # (`${window.location.origin}${share_path}`) → link absoluto para compartir.
    share_path: str
    created_at: datetime
    revoked: bool


def _to_out(link: SharedLink) -> ShareOut:
    return ShareOut(
        token=link.token,
        resource_type=link.resource_type,
        resource_ref=link.resource_id,
        share_path=f"/api/share/{link.token}",
        created_at=link.created_at,
        revoked=link.revoked_at is not None,
    )


# ─────────────────────── Endpoints autenticados ───────────────────────

@router.post("", response_model=ShareOut, dependencies=[Depends(require_csrf)])
async def create_share(
    payload: CreateShareRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> ShareOut:
    """Crea (o reutiliza) un link público para un recurso del usuario.

    Idempotente: si ya hay un link ACTIVO para ese recurso, lo devuelve en vez
    de crear otro. Valida que el usuario sea dueño del recurso.
    """
    if payload.resource_type not in SHARE_RESOURCE_TYPES:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"Tipo de recurso no soportado: {payload.resource_type}",
        )

    # Ownership: reconstruir el preview con el user de la sesión. Si devuelve
    # None, o no existe o no es suyo → no puede compartirlo.
    preview = await load_preview_for_user(payload.resource_ref, user, db)
    if preview is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "No encontré esa presentación (o no es tuya).",
        )

    # ¿Ya hay un link activo para este recurso? Reusar.
    existing = (
        await db.execute(
            select(SharedLink).where(
                SharedLink.user_id == user.id,
                SharedLink.resource_type == payload.resource_type,
                SharedLink.resource_id == payload.resource_ref,
                SharedLink.revoked_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return _to_out(existing)

    link = SharedLink(
        token=secrets.token_urlsafe(32),
        user_id=user.id,
        resource_type=payload.resource_type,
        resource_id=payload.resource_ref,
    )
    db.add(link)
    await db.commit()
    await db.refresh(link)
    logger.info(
        "Share creado por user=%s para %s:%s",
        user.id, payload.resource_type, payload.resource_ref,
    )
    return _to_out(link)


@router.post(
    "/{token}/revoke",
    response_model=ShareOut,
    dependencies=[Depends(require_csrf)],
)
async def revoke_share(
    token: str,
    user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> ShareOut:
    """Deja de compartir: marca el link como revocado. Solo el dueño."""
    link = (
        await db.execute(select(SharedLink).where(SharedLink.token == token))
    ).scalar_one_or_none()
    if link is None or link.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Link no encontrado")
    if link.revoked_at is None:
        link.revoked_at = datetime.now(tz=timezone.utc).replace(tzinfo=None)
        await db.commit()
        await db.refresh(link)
    return _to_out(link)


# ─────────────────────── Endpoints públicos (sin auth) ───────────────────────

async def _load_active_link(token: str, db: AsyncSession) -> SharedLink:
    """Carga un link ACTIVO por token o levanta 404 genérico. No revela si el
    token no existe vs. está revocado (misma respuesta) para no dar señal."""
    link = (
        await db.execute(select(SharedLink).where(SharedLink.token == token))
    ).scalar_one_or_none()
    if link is None or link.revoked_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Este link no está disponible.")
    return link


async def _load_owner(link: SharedLink, db: AsyncSession) -> User:
    owner = (
        await db.execute(select(User).where(User.id == link.user_id))
    ).scalar_one_or_none()
    if owner is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Este link no está disponible.")
    return owner


_PUBLIC_HEADERS = {
    "Cache-Control": "no-store",
    "X-Robots-Tag": "noindex, nofollow",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}


@router.get("/{token}", response_class=HTMLResponse)
async def view_share(token: str, db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """Visor público: página de solo-lectura con el carrusel de la presentación.

    Cada slide se carga en un <iframe sandbox> desde `/{token}/slides/{n}`.
    """
    link = await _load_active_link(token, db)
    owner = await _load_owner(link, db)

    preview = await load_preview_for_user(link.resource_id, owner, db)
    if preview is None:
        # El recurso ya no existe (ej. se borró la conversación). Link muerto.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Esta presentación ya no está disponible.")

    # Telemetría best-effort — nunca rompe la vista.
    try:
        link.view_count = (link.view_count or 0) + 1
        link.last_viewed_at = datetime.now(tz=timezone.utc).replace(tzinfo=None)
        await db.commit()
    except Exception:  # noqa: BLE001
        await db.rollback()

    nonce = secrets.token_urlsafe(16)
    body = _render_viewer_html(
        token=token,
        base_name=preview.base_name,
        slides_count=preview.slides_count,
        nonce=nonce,
    )
    csp = (
        "default-src 'none'; "
        "frame-src 'self'; "
        "img-src data:; "
        "style-src 'unsafe-inline'; "
        f"script-src 'nonce-{nonce}'; "
        "base-uri 'none'; "
        "form-action 'none'"
    )
    return HTMLResponse(
        content=body,
        headers={**_PUBLIC_HEADERS, "Content-Security-Policy": csp},
    )


@router.get("/{token}/slides/{index}", response_class=HTMLResponse)
async def view_share_slide(
    token: str, index: int, db: AsyncSession = Depends(get_db)
) -> HTMLResponse:
    """HTML de un slide para el <iframe> del visor. Se sirve con sandbox desde
    el visor, así que su origen efectivo es opaco (no puede leer cookies)."""
    link = await _load_active_link(token, db)
    owner = await _load_owner(link, db)
    preview = await load_preview_for_user(link.resource_id, owner, db)
    if preview is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No disponible.")

    matches = [s for s in preview.slides if s.index == index]
    if not matches:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Slide no existe.")

    # Los templates usan `.slide { min-height: 720px }` → algunos crecen más
    # alto que 720 (tablas largas, etc.). El visor está aislado (sandbox, origen
    # opaco) y NO puede medir el alto del slide desde afuera, así que inyectamos
    # un script que reporta el alto real del `.slide` por postMessage. El visor
    # ajusta el marco a ese alto → cada slide se ve completo, sin scrolls.
    slide_html = _inject_measure_script(matches[0].html, index)

    # CSP del slide: permite EXACTAMENTE lo que usan los templates para verse
    # igual que el preview interno — inline styles/scripts, el chart.js embebido
    # como data: (`embed_assets=True`), imágenes data:, y las Google Fonts que
    # los .j2 cargan por <link>. Lo que NO permite: `connect-src`/`img-src`
    # externos (heredan de default-src 'none') → un slide no puede filtrar datos
    # por fetch/XHR/beacon. Además el <iframe sandbox="allow-scripts"> (sin
    # allow-same-origin) lo aísla en un origen opaco: sin cookies ni acceso al
    # visor. Defensa en profundidad — el contenido es el reporte del propio dueño.
    slide_csp = (
        "default-src 'none'; "
        "img-src data:; "
        "style-src 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src https://fonts.gstatic.com data:; "
        "script-src 'unsafe-inline' data:; "
        "base-uri 'none'; "
        "form-action 'none'"
    )
    return HTMLResponse(
        content=slide_html,
        headers={
            **_PUBLIC_HEADERS,
            "X-Frame-Options": "SAMEORIGIN",
            "Content-Security-Policy": slide_csp,
        },
    )


def _inject_measure_script(slide_html: str, index: int) -> str:
    """Inserta un <script> que mide el alto real del slide y lo reporta al visor
    padre por postMessage. Concatenamos (no f-string) para no pelear con las
    llaves del objeto JS."""
    js = (
        "<script>(function(){"
        "function r(){"
        "var s=document.querySelector('.slide');"
        "var h=s?Math.ceil(s.getBoundingClientRect().height)"
        ":document.documentElement.scrollHeight;"
        "try{parent.postMessage({__bovapp:true,index:" + str(int(index)) + ",height:h},'*');}"
        "catch(e){}"
        "}"
        "window.addEventListener('load',r);window.addEventListener('resize',r);"
        "setTimeout(r,150);setTimeout(r,600);setTimeout(r,1500);"
        "})();</script>"
    )
    if "</body>" in slide_html:
        return slide_html.replace("</body>", js + "</body>", 1)
    return slide_html + js


def _render_viewer_html(
    *, token: str, base_name: str, slides_count: int, nonce: str
) -> str:
    """Arma la página del visor: carrusel minimal con los N slides en iframes
    sandbox + navegación (flechas, teclado, contador). Todo server-side."""
    safe_title = html.escape(base_name or "Presentación")
    base = f"/api/share/{html.escape(token)}"
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>{safe_title}</title>
<style>
  :root {{ color-scheme: light dark; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
          background: #0f1419; color: #e6edf3; height: 100dvh; display: flex; flex-direction: column; }}
  header {{ display: flex; align-items: center; gap: 10px; padding: 12px 16px;
            background: rgba(255,255,255,.04); border-bottom: 1px solid rgba(255,255,255,.08); }}
  header .brand {{ font-weight: 800; letter-spacing: -.02em; }}
  header .brand span {{ color: #2dd4bf; }}
  header .title {{ font-size: 14px; color: #9aa7b2; overflow: hidden; text-overflow: ellipsis;
                   white-space: nowrap; flex: 1; }}
  /* overflow:auto + margin:auto en el marco → lo centra cuando entra, y deja
     hacer scroll a todos los bordes cuando el zoom lo hace más grande. */
  .stage {{ flex: 1; display: flex; overflow: auto; padding: 16px; min-height: 0; }}
  /* El JS fija width Y height para que el slide ACTUAL entre COMPLETO en
     pantalla (escala = min(ajuste-ancho, ajuste-alto)) × zoom. No todos miden
     720px de alto — el alto real de cada slide lo reporta el propio slide. */
  .frame-wrap {{ position: relative; margin: auto; flex: none; background: #fff;
                 border-radius: 12px; overflow: hidden;
                 box-shadow: 0 12px 40px rgba(0,0,0,.5);
                 transition: width .18s ease, height .18s ease; }}
  /* El slide mide 1280x720 FIJO. Lo renderizamos a ese tamaño y lo
     escalamos con transform para que quepa en el .frame-wrap sin scrolls
     (mismo enfoque que el preview interno del chat). El scale lo calcula el JS. */
  iframe {{ position: absolute; top: 0; left: 0; width: 1280px;
            border: 0; background: #fff; transform-origin: top left; }}
  iframe[hidden] {{ display: none; }}
  .controls {{ display: flex; align-items: center; justify-content: center; gap: 12px;
               flex-wrap: wrap; padding: 12px 16px 20px; }}
  button {{ font: inherit; color: #e6edf3; background: rgba(255,255,255,.08);
            border: 1px solid rgba(255,255,255,.12); border-radius: 10px;
            padding: 8px 16px; cursor: pointer; transition: background .15s; }}
  button:hover:not(:disabled) {{ background: rgba(255,255,255,.16); }}
  button:disabled {{ opacity: .4; cursor: default; }}
  .counter {{ font-variant-numeric: tabular-nums; color: #9aa7b2; min-width: 60px; text-align: center; }}
  /* Cluster de zoom: −  100%  + . El % es un botón: click = ajustar a pantalla. */
  .zoom {{ display: inline-flex; align-items: center; gap: 4px; }}
  .zoom button {{ padding: 8px 12px; min-width: 40px; text-align: center; }}
  .zoom .lvl {{ min-width: 60px; font-variant-numeric: tabular-nums; }}
  footer {{ text-align: center; padding: 0 16px 16px; font-size: 11px; color: #5c6773; }}
  /* Pantallas de poco alto (móvil en horizontal): achicamos el chrome para que
     el slide gane espacio y se vea grande. */
  @media (max-height: 520px) {{
    header {{ padding: 6px 12px; }}
    header .brand, header .title {{ font-size: 12px; }}
    .stage {{ padding: 6px 8px; }}
    .controls {{ padding: 6px 10px 8px; gap: 8px; }}
    .controls button {{ padding: 6px 12px; }}
    .zoom button {{ padding: 6px 10px; min-width: 36px; }}
    footer {{ display: none; }}
  }}
</style>
</head>
<body>
<header>
  <span class="brand">bov<span>App</span></span>
  <span class="title">{safe_title}</span>
</header>
<div class="stage">
  <div class="frame-wrap" id="wrap"></div>
</div>
<div class="controls">
  <button id="prev" aria-label="Anterior">‹ Anterior</button>
  <span class="counter" id="counter">1 / {slides_count}</span>
  <button id="next" aria-label="Siguiente">Siguiente ›</button>
  <span class="zoom">
    <button id="zoom-out" aria-label="Alejar" title="Alejar (tecla −)">−</button>
    <button id="zoom-lvl" class="lvl" title="Ajustar a pantalla (tecla 0)">100%</button>
    <button id="zoom-in" aria-label="Acercar" title="Acercar (tecla +)">+</button>
  </span>
</div>
<footer>Presentación compartida vía BovApp · solo lectura</footer>
<script nonce="{nonce}">
(function () {{
  var N = {slides_count};
  var base = {base!r};
  var SLIDE_W = 1280;
  var DEFAULT_H = 720;
  var MAX_W = 1100;   // ancho máximo del slide en pantalla (no gigante en 4K)
  var i = 0;
  var wrap = document.getElementById('wrap');
  var stage = document.querySelector('.stage');
  var frames = [];
  var heights = {{}};   // index -> alto natural del slide (px), reportado por él
  function natH(idx) {{ return heights[idx] || DEFAULT_H; }}
  // Escala para que el slide idx entre COMPLETO en el área visible:
  // el MENOR entre ajustar-por-ancho y ajustar-por-alto (letterbox).
  // En pantallas chicas (móvil, sobre todo en horizontal) el poco alto hacía
  // que "entrar completo" achicara el slide y quedara ilegible. Ahí priorizamos
  // LEGIBILIDAD: llenamos el ANCHO y dejamos scroll vertical si el slide es más
  // alto que la pantalla. En desktop mantenemos "entra completo".
  function isCompact() {{ return window.innerHeight <= 520 || window.innerWidth <= 700; }}
  function scaleFor(idx) {{
    var pad = isCompact() ? 12 : 32;
    var availW = Math.max(120, (stage.clientWidth || SLIDE_W) - pad);
    var availH = Math.max(120, (stage.clientHeight || DEFAULT_H) - pad);
    if (isCompact()) return availW / SLIDE_W;
    var maxW = Math.min(availW, MAX_W);
    return Math.min(maxW / SLIDE_W, availH / natH(idx));
  }}
  // Zoom del usuario: 1 = ajustado a pantalla; hasta 4x para leer de cerca.
  var zoom = 1;
  var MIN_ZOOM = 1, MAX_ZOOM = 4, ZOOM_STEP = 1.25;
  // Ajusta el marco + el iframe ACTUAL al tamaño escalado × zoom. Con zoom=1
  // entra completo (centrado); con zoom>1 crece y el stage deja hacer scroll.
  function fit() {{
    var s = scaleFor(i) * zoom;
    wrap.style.width = Math.round(SLIDE_W * s) + 'px';
    wrap.style.height = Math.round(natH(i) * s) + 'px';
    var f = frames[i];
    if (f) {{ f.style.height = natH(i) + 'px'; f.style.transform = 'scale(' + s + ')'; }}
    document.getElementById('zoom-lvl').textContent = Math.round(zoom * 100) + '%';
    document.getElementById('zoom-out').disabled = zoom <= MIN_ZOOM + 0.001;
    document.getElementById('zoom-in').disabled = zoom >= MAX_ZOOM - 0.001;
  }}
  function setZoom(z) {{ zoom = Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, z)); fit(); }}
  // Creamos los iframes de forma perezosa: el actual y sus vecinos.
  function ensure(idx) {{
    if (idx < 0 || idx >= N || frames[idx]) return;
    var f = document.createElement('iframe');
    f.src = base + '/slides/' + idx;
    // Sandbox: permitimos scripts (para charts) pero NO same-origin →
    // el slide corre en un origen opaco, aislado del visor.
    f.setAttribute('sandbox', 'allow-scripts');
    f.setAttribute('loading', 'lazy');
    f.hidden = idx !== i;
    wrap.appendChild(f);
    frames[idx] = f;
  }}
  function show(idx) {{
    if (idx < 0 || idx >= N) return;
    i = idx;
    zoom = 1;   // cada slide arranca ajustado a pantalla
    ensure(i); ensure(i - 1); ensure(i + 1);
    frames.forEach(function (f, k) {{ if (f) f.hidden = k !== i; }});
    document.getElementById('counter').textContent = (i + 1) + ' / ' + N;
    document.getElementById('prev').disabled = i === 0;
    document.getElementById('next').disabled = i === N - 1;
    fit();
  }}
  // Cada slide reporta su alto real; si es el actual, re-ajustamos al toque.
  window.addEventListener('message', function (e) {{
    var d = e.data;
    if (!d || d.__bovapp !== true || typeof d.index !== 'number') return;
    var h = Math.max(360, Math.min(d.height || DEFAULT_H, 4000));
    if (heights[d.index] === h) return;
    heights[d.index] = h;
    if (d.index === i) fit();
  }});
  document.getElementById('prev').addEventListener('click', function () {{ show(i - 1); }});
  document.getElementById('next').addEventListener('click', function () {{ show(i + 1); }});
  document.getElementById('zoom-in').addEventListener('click', function () {{ setZoom(zoom * ZOOM_STEP); }});
  document.getElementById('zoom-out').addEventListener('click', function () {{ setZoom(zoom / ZOOM_STEP); }});
  document.getElementById('zoom-lvl').addEventListener('click', function () {{ setZoom(1); }});
  document.addEventListener('keydown', function (e) {{
    if (e.key === 'ArrowLeft') show(i - 1);
    else if (e.key === 'ArrowRight') show(i + 1);
    else if (e.key === '+' || e.key === '=') setZoom(zoom * ZOOM_STEP);
    else if (e.key === '-' || e.key === '_') setZoom(zoom / ZOOM_STEP);
    else if (e.key === '0') setZoom(1);
  }});
  window.addEventListener('resize', fit);
  show(0);
}})();
</script>
</body>
</html>"""
