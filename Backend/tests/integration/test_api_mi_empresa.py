"""Pruebas de integración de "Mi empresa" (`PUT /api/business/profile`).

Origen: en producción, guardar una cuenta bancaria "<banco> <número>" de 54
caracteres respondía 500 (`StringDataRightTruncationError`: la columna era
VARCHAR(40)). Cubre:

- la cuenta bancaria larga (hasta 120 caracteres) se guarda;
- cada texto admite como máximo el largo de su columna (y lo que entra en el
  PDF de la preliminar en razón social, dirección, ciudad y provincia) y, si
  se pasa, el 422 dice en español qué campo y cuál es el máximo; lo que
  "Mi empresa" acepta siempre sirve para generar la preliminar;
- textos sin espacios en los extremos y vacío = null; el carácter nulo da
  422, no 500;
- CCI: acepta espacios y guiones, exige 20 DÍGITOS y guarda solo los dígitos
  ("---" es un error, no un borrado); RUC de 11 dígitos y DNI de 8;
- un CCI viejo inválido guardado no impide guardar lo demás si no se envía
  (la web manda solo lo que cambió);
- otros 422 (JSON roto, régimen inválido, varios errores) también en español;
- la defensa general de `main.py`: un error de PostgreSQL por texto
  demasiado largo o con el carácter nulo responde 422 con un mensaje claro (y
  se registra sin los valores); cualquier otro error de la base sigue siendo
  500.

SQLite no limita el largo de los VARCHAR, así que el error real de PostgreSQL
se simula con la misma cadena de excepciones que arma SQLAlchemy con asyncpg
(`DBAPIError` -> error adaptado con `sqlstate` -> la excepción de asyncpg).
Con `BOVAPP_TEST_DATABASE_URL` (PostgreSQL real) corre además una prueba que
provoca el error de verdad.
"""
from __future__ import annotations

import logging
import os

import asyncpg
import pytest
from sqlalchemy import update
from sqlalchemy.dialects.postgresql.asyncpg import AsyncAdapt_asyncpg_dbapi
from sqlalchemy.exc import DBAPIError

from bovapp.api import business
from bovapp.main import MENSAJE_CARACTER_NO_VALIDO, MENSAJE_TEXTO_DEMASIADO_LARGO
from bovapp.models import BusinessProfile

PERFIL = "/api/business/profile"

# Dato ficticio con la forma del que falló en producción: banco + número (54).
CUENTA_LARGA = "BANCO DE EJEMPLO DEL NORTE DEL PERU 0191-12345678-0-89"

# (campo, nombre en el mensaje, largo máximo). Razón social, dirección, ciudad
# y provincia también salen en la preliminar: su tope es el del PDF.
LIMITES = [
    ("razon_social", "Razón social", 200),
    ("giro_negocio", "Giro del negocio", 255),
    ("direccion", "Dirección", 250),
    ("ciudad", "Ciudad", 80),
    ("provincia", "Provincia", 80),
    ("telefono", "Teléfono", 40),
    ("email", "Email", 255),
    ("rep_primer_nombre", "Primer nombre del representante", 80),
    ("rep_segundo_nombre", "Segundo nombre del representante", 80),
    ("rep_tercer_nombre", "Tercer nombre del representante", 80),
    ("rep_apellido_paterno", "Apellido paterno del representante", 80),
    ("rep_apellido_materno", "Apellido materno del representante", 80),
    ("rep_cargo", "Cargo del representante", 120),
    ("cuenta_bancaria", "Cuenta bancaria", 120),
]


def _detalle(resp) -> str:  # noqa: ANN001
    assert resp.status_code == 422, resp.text
    detalle = resp.json()["detail"]
    assert isinstance(detalle, str), detalle
    return detalle


# ───────────────────────────── cuenta bancaria ─────────────────────────────


async def test_cuenta_bancaria_de_54_caracteres_se_guarda(usuario_a):
    assert len(CUENTA_LARGA) == 54
    resp = await usuario_a.put(PERFIL, json={"cuenta_bancaria": CUENTA_LARGA})
    assert resp.status_code == 200, resp.text
    assert resp.json()["cuenta_bancaria"] == CUENTA_LARGA
    assert (await usuario_a.get(PERFIL)).json()["cuenta_bancaria"] == CUENTA_LARGA


async def test_cuenta_bancaria_de_121_caracteres_da_422_en_espanol(usuario_a):
    resp = await usuario_a.put(PERFIL, json={"cuenta_bancaria": "9" * 121})
    assert _detalle(resp) == "Cuenta bancaria: máximo 120 caracteres (tiene 121)."
    assert (await usuario_a.get(PERFIL)).json()["cuenta_bancaria"] is None


@pytest.mark.parametrize(("campo", "nombre", "maximo"), LIMITES)
async def test_cada_texto_admite_el_largo_de_su_columna(usuario_a, campo, nombre, maximo):
    justo = "A" * maximo
    resp = await usuario_a.put(PERFIL, json={campo: justo})
    assert resp.status_code == 200, resp.text
    assert resp.json()[campo] == justo

    resp = await usuario_a.put(PERFIL, json={campo: "B" * (maximo + 1)})
    assert _detalle(resp) == f"{nombre}: máximo {maximo} caracteres (tiene {maximo + 1})."
    # Nada se guardó: sigue el valor anterior.
    assert (await usuario_a.get(PERFIL)).json()[campo] == justo


async def test_el_largo_se_cuenta_sin_los_espacios_de_los_extremos(usuario_a):
    valor = "  " + "C" * 120 + "   "
    resp = await usuario_a.put(PERFIL, json={"cuenta_bancaria": valor})
    assert resp.status_code == 200, resp.text
    assert resp.json()["cuenta_bancaria"] == "C" * 120


async def test_textos_se_guardan_sin_espacios_y_vacio_es_null(usuario_a):
    resp = await usuario_a.put(
        PERFIL,
        json={"razon_social": "  TRANSPORTES EJEMPLO E.I.R.L.  ", "ciudad": "Trujillo"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["razon_social"] == "TRANSPORTES EJEMPLO E.I.R.L."

    resp = await usuario_a.put(
        PERFIL, json={"ciudad": "", "razon_social": "   ", "regimen_tributario": ""}
    )
    assert resp.status_code == 200, resp.text
    cuerpo = resp.json()
    assert cuerpo["ciudad"] is None
    assert cuerpo["razon_social"] is None
    assert cuerpo["regimen_tributario"] is None


async def test_parche_parcial_no_toca_lo_que_no_se_envia(usuario_a):
    await usuario_a.put(PERFIL, json={"telefono": "944 555 666", "ciudad": "Trujillo"})
    resp = await usuario_a.put(PERFIL, json={"ciudad": "Chiclayo"})
    assert resp.status_code == 200
    assert resp.json()["telefono"] == "944 555 666"
    assert resp.json()["ciudad"] == "Chiclayo"


# ───────────────────────────── CCI, RUC y DNI ─────────────────────────────


@pytest.mark.parametrize(
    ("entrada", "guardado"),
    [
        ("00219112345678901234", "00219112345678901234"),
        ("002-191-123456789012-34", "00219112345678901234"),
        ("002 191 123456789012 34", "00219112345678901234"),
        ("  002 - 191 - 123456789012 - 34  ", "00219112345678901234"),
    ],
)
async def test_cci_acepta_espacios_y_guiones_y_guarda_solo_los_digitos(
    usuario_a, entrada, guardado
):
    resp = await usuario_a.put(PERFIL, json={"cci": entrada})
    assert resp.status_code == 200, resp.text
    assert resp.json()["cci"] == guardado


@pytest.mark.parametrize(
    ("entrada", "mensaje"),
    [
        # 20 caracteres pero 18 dígitos: antes pasaba como válido.
        ("099-100-000123456789", "El CCI debe tener 20 dígitos (tiene 18)."),
        ("1234567890123456789", "El CCI debe tener 20 dígitos (tiene 19)."),
        ("123456789012345678901", "El CCI debe tener 20 dígitos (tiene 21)."),
        (
            "0021911234567890123A",
            "El CCI solo lleva números (20 dígitos), con o sin espacios o guiones.",
        ),
    ],
)
async def test_cci_sin_20_digitos_da_422_en_espanol(usuario_a, entrada, mensaje):
    resp = await usuario_a.put(PERFIL, json={"cci": entrada})
    assert _detalle(resp) == mensaje


@pytest.mark.parametrize("vacio", ["", "   ", None])
async def test_cci_vacio_borra_el_valor(usuario_a, vacio):
    await usuario_a.put(PERFIL, json={"cci": "00219112345678901234"})
    resp = await usuario_a.put(PERFIL, json={"cci": vacio})
    assert resp.status_code == 200, resp.text
    assert resp.json()["cci"] is None


@pytest.mark.parametrize("sin_digitos", ["---", " - ", "- -"])
async def test_cci_sin_digitos_da_422_y_no_borra_el_guardado(usuario_a, sin_digitos):
    """Antes "---" respondía 200 y dejaba el CCI en null sin avisar."""
    await usuario_a.put(PERFIL, json={"cci": "00219112345678901234"})
    resp = await usuario_a.put(PERFIL, json={"cci": sin_digitos})
    assert _detalle(resp) == (
        "El CCI solo lleva números (20 dígitos), con o sin espacios o guiones."
    )
    assert (await usuario_a.get(PERFIL)).json()["cci"] == "00219112345678901234"


async def test_cci_viejo_invalido_no_impide_guardar_lo_demas(usuario_a, db):
    """Perfil guardado con un CCI que aceptaba la validación anterior
    (20 caracteres, 18 dígitos). La web manda solo lo que cambió: guardar la
    cuenta bancaria funciona sin tocar el CCI; reenviarlo da el 422 claro."""
    await usuario_a.put(PERFIL, json={"razon_social": "TRANSPORTES EJEMPLO E.I.R.L."})
    await db.execute(update(BusinessProfile).values(cci="099-100-000123456789"))
    await db.commit()

    resp = await usuario_a.put(PERFIL, json={"cuenta_bancaria": CUENTA_LARGA})
    assert resp.status_code == 200, resp.text
    assert resp.json()["cuenta_bancaria"] == CUENTA_LARGA
    assert resp.json()["cci"] == "099-100-000123456789"

    resp = await usuario_a.put(PERFIL, json={"cci": "099-100-000123456789"})
    assert _detalle(resp) == "El CCI debe tener 20 dígitos (tiene 18)."
    resp = await usuario_a.put(PERFIL, json={"cci": "002-191-123456789012-34"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["cci"] == "00219112345678901234"


@pytest.mark.parametrize(
    ("cuerpo", "mensaje"),
    [
        ({"ruc": "2051234567"}, "El RUC debe tener 11 dígitos (tiene 10)."),
        ({"ruc": "205123456789"}, "El RUC debe tener 11 dígitos (tiene 12)."),
        ({"ruc": "2051234567A"}, "El RUC solo lleva números (11 dígitos)."),
        ({"rep_dni": "1234567"}, "El DNI debe tener 8 dígitos (tiene 7)."),
        ({"rep_dni": "1234-567"}, "El DNI solo lleva números (8 dígitos)."),
    ],
)
async def test_ruc_y_dni_invalidos_dan_422_en_espanol(usuario_a, cuerpo, mensaje):
    resp = await usuario_a.put(PERFIL, json=cuerpo)
    assert _detalle(resp) == mensaje


async def test_ruc_y_dni_validos_se_guardan_sin_espacios(usuario_a):
    resp = await usuario_a.put(PERFIL, json={"ruc": " 20512345678 ", "rep_dni": "12345678"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["ruc"] == "20512345678"
    assert resp.json()["rep_dni"] == "12345678"


# ───────────────────────────── otros 422 ─────────────────────────────


async def test_varios_errores_salen_juntos_en_un_solo_texto(usuario_a):
    resp = await usuario_a.put(
        PERFIL, json={"cuenta_bancaria": "9" * 130, "cci": "099-100-000123456789"}
    )
    assert _detalle(resp) == (
        "Cuenta bancaria: máximo 120 caracteres (tiene 130). "
        "El CCI debe tener 20 dígitos (tiene 18)."
    )


async def test_regimen_invalido_da_422_en_espanol(usuario_a):
    resp = await usuario_a.put(PERFIL, json={"regimen_tributario": "Especial"})
    assert _detalle(resp) == "Régimen tributario: no es una opción válida."


async def test_json_roto_da_422_en_espanol(usuario_a):
    resp = await usuario_a.put(
        PERFIL, content=b'{"cci": ', headers={"Content-Type": "application/json"}
    )
    assert _detalle(resp) == "Los datos enviados no son un JSON válido."


async def test_texto_con_tipo_incorrecto_da_422_en_espanol(usuario_a):
    resp = await usuario_a.put(PERFIL, json={"telefono": 944555666})
    assert _detalle(resp) == "Teléfono: debe ser un texto."


@pytest.mark.parametrize(
    ("kwargs", "mensaje"),
    [
        ({}, "Faltan los datos de la solicitud."),
        (
            {"json": ["no", "es", "un", "objeto"]},
            "Los datos enviados no tienen el formato esperado.",
        ),
    ],
)
async def test_cuerpo_ausente_o_que_no_es_objeto_da_422_en_espanol(usuario_a, kwargs, mensaje):
    resp = await usuario_a.put(PERFIL, **kwargs)
    assert _detalle(resp) == mensaje


# ───────────── emisor de preliminares (también escribe en el perfil) ─────────────


@pytest.mark.parametrize(
    ("campo", "largo"),
    [("razon_social", 201), ("direccion", 251), ("distrito", 81), ("provincia", 81)],
)
async def test_emisor_con_texto_largo_da_422_y_no_toca_el_perfil(usuario_a, campo, largo):
    resp = await usuario_a.put("/api/preliminares/emisor", json={campo: "X" * largo})
    assert resp.status_code == 422, resp.text
    perfil = (await usuario_a.get(PERFIL)).json()
    columna = "ciudad" if campo == "distrito" else campo
    assert perfil[columna] is None


async def test_lo_que_acepta_mi_empresa_sirve_para_la_preliminar(usuario_a):
    """Con cada dato compartido en su máximo, /calcular funciona (antes "Mi empresa"
    admitía razón social de 255 y ciudad de 120, y /calcular daba 422)."""
    resp = await usuario_a.put(PERFIL, json={
        "razon_social": "R" * 200, "ruc": "20999999991", "direccion": "D" * 250,
        "ciudad": "C" * 80, "provincia": "P" * 80,
    })
    assert resp.status_code == 200, resp.text
    emisor = (await usuario_a.get("/api/preliminares/emisor")).json()
    assert emisor["faltantes"] == []
    assert len(emisor["distrito"]) == 80
    resp = await usuario_a.post("/api/preliminares/calcular", json={
        "cliente": {
            "ruc": "20888888882", "razon_social": "CLIENTE DE PRUEBA S.A.C.",
            "direccion": "JR. EJEMPLO 456",
        },
        "items": [{"descripcion": "SERVICIO DE TRANSPORTE", "valor_unitario": "100.00"}],
    })
    assert resp.status_code == 200, resp.text
    assert resp.json()["entrada"]["emisor"]["razon_social"] == "R" * 200

    resp = await usuario_a.put(PERFIL, json={"razon_social": "R" * 201, "ciudad": "C" * 81})
    assert _detalle(resp) == (
        "Razón social: máximo 200 caracteres (tiene 201). Ciudad: máximo 80 caracteres (tiene 81)."
    )


async def test_perfil_viejo_demasiado_largo_explica_que_corregir(usuario_a, db):
    """Un perfil guardado antes de los topes del PDF: /calcular dice qué dato y
    dónde corregirlo, con los nombres de la pantalla (no "razon_social")."""
    await usuario_a.put(PERFIL, json={
        "razon_social": "TRANSPORTES EJEMPLO E.I.R.L.", "ruc": "20999999991",
        "direccion": "AV. LOS PINOS 123",
    })
    await db.execute(update(BusinessProfile).values(razon_social="R" * 230, ciudad="C" * 110))
    await db.commit()
    resp = await usuario_a.post("/api/preliminares/calcular", json={
        "cliente": {
            "ruc": "20888888882", "razon_social": "CLIENTE DE PRUEBA S.A.C.",
            "direccion": "JR. EJEMPLO 456",
        },
        "items": [{"descripcion": "SERVICIO DE TRANSPORTE", "valor_unitario": "100.00"}],
    })
    assert _detalle(resp) == (
        "Hay datos de tu empresa que no entran en la preliminar: la razón social tiene 230 "
        "caracteres (máximo 200); el distrito (la ciudad en 'Mi empresa') tiene 110 "
        "caracteres (máximo 80). Corrígelos en 'Mi empresa' o en 'Mis datos de facturación'."
    )
    # Y se corrige desde "Mi empresa" mandando solo ese dato.
    resp = await usuario_a.put(PERFIL, json={"razon_social": "TRANSPORTES EJEMPLO E.I.R.L."})
    assert resp.status_code == 200, resp.text


# ───────────────────────────── carácter nulo ─────────────────────────────


@pytest.mark.parametrize(
    ("campo", "nombre"),
    [("cuenta_bancaria", "Cuenta bancaria"), ("razon_social", "Razón social"), ("cci", "CCI")],
)
async def test_caracter_nulo_en_mi_empresa_da_422_no_500(usuario_a, campo, nombre):
    """PostgreSQL no guarda U+0000 (SQLSTATE 22021): antes respondía 500."""
    resp = await usuario_a.put(PERFIL, json={campo: "NUL\u0000X"})
    assert _detalle(resp) == f"{nombre}: tiene caracteres no válidos."
    assert (await usuario_a.get(PERFIL)).json()[campo] is None


async def test_caracter_nulo_en_mis_datos_de_facturacion_da_422_no_500(usuario_a):
    resp = await usuario_a.put(
        "/api/preliminares/emisor", json={"urbanizacion": "A\u0000B", "razon_social": "OK S.A.C."}
    )
    assert resp.status_code == 422, resp.text
    errores = resp.json()["detail"]
    assert [e["loc"] for e in errores] == [["body", "urbanizacion"]]
    assert errores[0]["msg"] == "Value error, tiene caracteres no válidos"
    assert (await usuario_a.get(PERFIL)).json()["razon_social"] is None


async def test_emisor_vacio_borra_el_valor_del_perfil(usuario_a):
    await usuario_a.put(PERFIL, json={"ciudad": "Trujillo", "razon_social": "EJEMPLO S.A.C."})
    resp = await usuario_a.put(
        "/api/preliminares/emisor", json={"distrito": "", "razon_social": "  "}
    )
    assert resp.status_code == 200, resp.text
    perfil = (await usuario_a.get(PERFIL)).json()
    assert perfil["ciudad"] is None
    assert perfil["razon_social"] is None


# ───────────────────── defensa general: texto demasiado largo ─────────────────────


def _error_asyncpg(excepcion_pg: Exception) -> DBAPIError:
    """El `DBAPIError` que lanza SQLAlchemy cuando asyncpg falla con `excepcion_pg`."""
    dbapi = AsyncAdapt_asyncpg_dbapi(asyncpg)
    traduccion = dbapi._asyncpg_error_translate
    clase = next(traduccion[c] for c in type(excepcion_pg).__mro__ if c in traduccion)
    try:
        try:
            raise excepcion_pg
        except Exception as original:
            raise clase(original.args[0], original) from original
    except Exception as adaptado:
        return DBAPIError.instance(
            "UPDATE business_profiles SET cuenta_bancaria=$1::VARCHAR WHERE id = $2",
            ("BANCO SECRETO 123", 1),
            adaptado,
            dbapi.Error,
        )


def _que_falle_al_guardar(monkeypatch, error: DBAPIError) -> None:  # noqa: ANN001
    async def _falla(db, user):  # noqa: ANN001, ARG001
        raise error

    monkeypatch.setattr(business, "_get_or_create_profile", _falla)


class _Recolector(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.mensajes: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.mensajes.append(record.getMessage())


@pytest.fixture
def log_main():
    """Mensajes del logger `bovapp.main` (el logger "bovapp" no propaga a la raíz)."""
    recolector = _Recolector()
    logger = logging.getLogger("bovapp.main")
    logger.addHandler(recolector)
    try:
        yield recolector.mensajes
    finally:
        logger.removeHandler(recolector)


async def test_texto_demasiado_largo_en_la_base_responde_422_claro(
    usuario_a, monkeypatch, log_main
):
    error = _error_asyncpg(
        asyncpg.exceptions.StringDataRightTruncationError(
            "value too long for type character varying(40)"
        )
    )
    _que_falle_al_guardar(monkeypatch, error)

    resp = await usuario_a.put(PERFIL, json={"ciudad": "Trujillo"})
    assert resp.status_code == 422
    assert resp.json() == {"detail": MENSAJE_TEXTO_DEMASIADO_LARGO}
    assert MENSAJE_TEXTO_DEMASIADO_LARGO == (
        "Uno de los datos es demasiado largo para guardarse. Acórtalo e inténtalo de nuevo."
    )
    # Se registra el detalle (ruta, error y sentencia), sin los valores.
    registro = "\n".join(log_main)
    assert "PUT /api/business/profile" in registro
    assert "value too long for type character varying(40)" in registro
    assert "UPDATE business_profiles SET cuenta_bancaria" in registro
    assert "BANCO SECRETO" not in registro

    # Pasado el error, la app sigue funcionando y guarda normal.
    monkeypatch.undo()
    resp = await usuario_a.put(PERFIL, json={"ciudad": "Trujillo"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["ciudad"] == "Trujillo"


async def test_caracter_nulo_en_la_base_responde_422_claro(usuario_a, monkeypatch, log_main):
    """Defensa general (otras rutas sin la revisión del esquema, p. ej. buses)."""
    error = _error_asyncpg(
        asyncpg.exceptions.CharacterNotInRepertoireError(
            'invalid byte sequence for encoding "UTF8": 0x00'
        )
    )
    _que_falle_al_guardar(monkeypatch, error)
    resp = await usuario_a.put(PERFIL, json={"ciudad": "Trujillo"})
    assert resp.status_code == 422
    assert resp.json() == {"detail": MENSAJE_CARACTER_NO_VALIDO}
    registro = "\n".join(log_main)
    assert "PUT /api/business/profile" in registro
    assert "0x00" in registro
    assert "BANCO SECRETO" not in registro


@pytest.mark.parametrize(
    "excepcion_pg",
    [
        # Otro error de datos (número fuera de rango, SQLSTATE 22003).
        asyncpg.exceptions.NumericValueOutOfRangeError("value out of range"),
        # Una violación de unicidad (IntegrityError, SQLSTATE 23505).
        asyncpg.exceptions.UniqueViolationError("duplicate key value"),
        # La base no responde.
        asyncpg.exceptions.ConnectionDoesNotExistError("connection was closed"),
    ],
)
async def test_otros_errores_de_la_base_siguen_siendo_500(
    usuario_a, sesion_tolerante, monkeypatch, excepcion_pg
):
    error = _error_asyncpg(excepcion_pg)
    _que_falle_al_guardar(monkeypatch, error)

    # Sin capturar: el error llega tal cual (no se oculta ni se convierte).
    with pytest.raises(DBAPIError) as info:
        await usuario_a.put(PERFIL, json={"ciudad": "Trujillo"})
    assert info.value is error

    # Como lo ve un cliente real: 500.
    tolerante = sesion_tolerante(usuario_a)
    resp = await tolerante.put(PERFIL, json={"ciudad": "Trujillo"})
    assert resp.status_code == 500


@pytest.mark.skipif(
    not os.environ.get("BOVAPP_TEST_DATABASE_URL", "").strip(),
    reason="Solo con PostgreSQL real (BOVAPP_TEST_DATABASE_URL): SQLite no limita los VARCHAR.",
)
async def test_postgres_real_texto_demasiado_largo_responde_422_sin_guardar_nada(
    usuario_a, monkeypatch
):
    """El error de verdad: un valor que no entra en VARCHAR(20) llega a la base."""
    await usuario_a.put(PERFIL, json={"razon_social": "TRANSPORTES EJEMPLO E.I.R.L."})
    original = business._get_or_create_profile

    async def _con_cci_demasiado_largo(db, user):  # noqa: ANN001
        perfil = await original(db, user)
        perfil.cci = "9" * 25  # se salta la validación de la API a propósito
        return perfil

    monkeypatch.setattr(business, "_get_or_create_profile", _con_cci_demasiado_largo)
    resp = await usuario_a.put(PERFIL, json={"razon_social": "OTRA RAZON SOCIAL S.A.C."})
    assert resp.status_code == 422
    assert resp.json() == {"detail": MENSAJE_TEXTO_DEMASIADO_LARGO}

    # Se deshizo todo: ni la razón social ni el CCI cambiaron, y la app sigue bien.
    monkeypatch.undo()
    perfil = (await usuario_a.get(PERFIL)).json()
    assert perfil["razon_social"] == "TRANSPORTES EJEMPLO E.I.R.L."
    assert perfil["cci"] is None
    resp = await usuario_a.put(PERFIL, json={"cuenta_bancaria": CUENTA_LARGA})
    assert resp.status_code == 200, resp.text
    assert resp.json()["cuenta_bancaria"] == CUENTA_LARGA


@pytest.mark.skipif(
    not os.environ.get("BOVAPP_TEST_DATABASE_URL", "").strip(),
    reason="Solo con PostgreSQL real (BOVAPP_TEST_DATABASE_URL): SQLite guarda U+0000.",
)
async def test_postgres_real_caracter_nulo_en_otra_ruta_responde_422(usuario_a):
    """El error de verdad (SQLSTATE 22021) en una ruta sin la revisión del esquema."""
    resp = await usuario_a.post("/api/buses", json={"placa": "ABC-123", "alias": "uno"})
    assert resp.status_code == 201, resp.text
    bus = resp.json()
    resp = await usuario_a.patch(f"/api/buses/{bus['id']}", json={"modelo": "M\u0000X"})
    assert resp.status_code == 422
    assert resp.json() == {"detail": MENSAJE_CARACTER_NO_VALIDO}
    resp = await usuario_a.patch(f"/api/buses/{bus['id']}", json={"modelo": "MODELO EJEMPLO"})
    assert resp.status_code == 200, resp.text
