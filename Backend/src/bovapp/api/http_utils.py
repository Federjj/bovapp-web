"""Utilidades HTTP compartidas para los endpoints de la API."""
from __future__ import annotations

import unicodedata
from urllib.parse import quote


def content_disposition(filename: str, *, inline: bool = False) -> str:
    """Arma un header `Content-Disposition` seguro (RFC 6266).

    Los headers HTTP se codifican en **latin-1**, que NO admite muchos
    caracteres (tildes en forma NFD como `\\u0301`, emojis, etc.). Si el nombre
    del archivo los tiene y se interpola crudo en el header, Starlette tira
    `UnicodeEncodeError` y el endpoint devuelve **500** (bug real: preview de
    un documento llamado "Revisión Técnica.pdf").

    La solución estándar es dar DOS nombres:
      - `filename="..."`: fallback ASCII (para clientes viejos).
      - `filename*=UTF-8''...`: el nombre real UTF-8 percent-encoded, que los
        browsers modernos prefieren.
    Ambas partes quedan ASCII-puras, así que el header siempre codifica a
    latin-1 sin romperse.
    """
    disp = "inline" if inline else "attachment"
    raw = (filename or "").strip() or "archivo"
    # Fallback ASCII: normaliza a NFKD y descarta lo no-ASCII (tildes,
    # combinantes) + comillas/backslashes que romperían el token quoted.
    ascii_name = (
        unicodedata.normalize("NFKD", raw)
        .encode("ascii", "ignore")
        .decode("ascii")
        .replace('"', "")
        .replace("\\", "")
        .strip()
    ) or "archivo"
    encoded = quote(raw, safe="")
    return f"{disp}; filename=\"{ascii_name}\"; filename*=UTF-8''{encoded}"
