"""Largos máximos del perfil del negocio y mensajes de validación en español.

Origen: guardar en "Mi empresa" una cuenta bancaria de 54 caracteres
respondía 500 porque la columna era VARCHAR(40) y la API no validaba el largo.
Cubre, sin base de datos:

- `BusinessProfileUpdate` admite en cada texto exactamente el largo de su
  columna (y `cuenta_bancaria` ahora es VARCHAR(120)) y, en lo que también
  sale en las preliminares (razón social, dirección, ciudad y provincia), no
  más de lo que entra en el PDF;
- `EmisorActualizar` (`PUT /api/preliminares/emisor`) nunca admite más que la
  columna donde se guarda cada campo, y lo mismo que "Mi empresa" en los
  campos compartidos;
- ningún texto admite el carácter nulo ni otros caracteres de control
  (PostgreSQL no guarda el nulo: respondía 500);
- `normalizar_cci`: 20 dígitos, con o sin espacios y guiones; "---" es un
  error, no un borrado;
- los textos de `bovapp.api.validacion` para los 422;
- `es_texto_demasiado_largo` / `es_caracter_no_valido` de `main.py`, que
  deciden si un error de la base se responde como 422 o sigue siendo 500;
- `emisor_para_pdf`: un dato guardado que no entra en el PDF se explica con
  el nombre que ve el usuario;
- la cadena de migraciones: una sola cabeza, la nueva.
"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import asyncpg
import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from annotated_types import MaxLen
from pydantic import ValidationError
from sqlalchemy import String, Text
from sqlalchemy.dialects.postgresql.asyncpg import AsyncAdapt_asyncpg_dbapi
from sqlalchemy.exc import DBAPIError

from bovapp.api.business import (
    CAMPOS_DEL_EMISOR,
    NOMBRES_CAMPOS,
    BusinessProfileUpdate,
    largo_columna,
    largo_maximo,
    normalizar_cci,
    tope_preliminar,
)
from bovapp.api.validacion import explicar_error, mensaje_validacion
from bovapp.main import (
    MENSAJE_CARACTER_NO_VALIDO,
    MENSAJE_TEXTO_DEMASIADO_LARGO,
    es_caracter_no_valido,
    es_texto_demasiado_largo,
    mensaje_dato_no_guardable,
)
from bovapp.models import BusinessProfile, FacturacionEmisor
from bovapp.schemas.preliminar import EmisorActualizar
from bovapp.services.preliminares import Emisor
from bovapp.services.preliminares_bovapp import (
    _CAMPOS_CONFIG,
    _CAMPOS_PERFIL,
    DatosEmisor,
    ErrorPreliminar,
    emisor_para_pdf,
)

BACKEND = Path(__file__).resolve().parents[2]

# Campos con reglas propias (dígitos exactos o una lista de opciones).
_CAMPOS_ESPECIALES = {"ruc", "rep_dni", "cci", "regimen_tributario"}


def _columnas_de_texto_editables() -> dict[str, int | None]:
    """Columnas de texto de `business_profiles` que edita el PUT, con su largo."""
    columnas = BusinessProfile.__table__.c
    return {
        campo: (columnas[campo].type.length if isinstance(columnas[campo].type, String) else None)
        for campo in BusinessProfileUpdate.model_fields
        if campo not in _CAMPOS_ESPECIALES
    }


# ───────────────────────────── columnas y esquema ─────────────────────────────


def test_cuenta_bancaria_admite_120_caracteres_y_el_cci_20():
    assert largo_columna("cuenta_bancaria") == 120
    assert largo_columna("cci") == 20
    assert largo_columna("ruc") == 11
    assert largo_columna("rep_dni") == 8


def test_todos_los_campos_del_put_existen_en_la_tabla_y_tienen_nombre():
    columnas = set(BusinessProfile.__table__.c.keys())
    for campo in BusinessProfileUpdate.model_fields:
        assert campo in columnas, campo
        assert campo in NOMBRES_CAMPOS, campo


@pytest.mark.parametrize("campo", sorted(_columnas_de_texto_editables()))
def test_cada_texto_admite_exactamente_su_largo_maximo(campo):
    columna = _columnas_de_texto_editables()[campo]
    if campo in CAMPOS_DEL_EMISOR:
        # También sale en la preliminar: el menor entre la columna y el PDF.
        topes = [tope_preliminar(CAMPOS_DEL_EMISOR[campo])]
        if columna is not None:
            topes.append(columna)
        esperado = min(topes)
    else:
        assert columna is not None, f"{campo} es TEXT y no sale en la preliminar: ¿tope?"
        esperado = columna
    if columna is None:
        assert isinstance(BusinessProfile.__table__.c[campo].type, Text)
    assert largo_maximo(campo) == esperado
    assert getattr(BusinessProfileUpdate(**{campo: "x" * esperado}), campo) == "x" * esperado
    with pytest.raises(ValidationError) as info:
        BusinessProfileUpdate(**{campo: "x" * (esperado + 1)})
    error = info.value.errors()[0]
    assert error["type"] == "string_too_long"
    assert error["ctx"]["max_length"] == esperado


def test_lo_que_sale_en_la_preliminar_admite_lo_mismo_en_las_dos_pantallas():
    """Antes "Mi empresa" admitía razón social de 255, ciudad y provincia de 120 y
    dirección de 500, y después /calcular fallaba con 422 ("máximo 200")."""
    assert {c: largo_maximo(c) for c in CAMPOS_DEL_EMISOR} == {
        "razon_social": 200, "direccion": 250, "ciudad": 80, "provincia": 80,
    }

    def tope_esquema(modelo, campo: str) -> int:  # noqa: ANN001
        return next(m.max_length for m in modelo.model_fields[campo].metadata
                    if isinstance(m, MaxLen))

    for campo_perfil, campo_emisor in CAMPOS_DEL_EMISOR.items():
        # "Mis datos de facturación" (EmisorActualizar) = PDF (Emisor) = "Mi empresa".
        assert tope_esquema(EmisorActualizar, campo_emisor) == tope_esquema(Emisor, campo_emisor)
        assert tope_esquema(EmisorActualizar, campo_emisor) == largo_maximo(campo_perfil)
        assert _CAMPOS_PERFIL[campo_emisor] == campo_perfil


def test_vacio_y_solo_espacios_son_null_y_se_quitan_los_espacios():
    datos = BusinessProfileUpdate(
        razon_social="  EJEMPLO S.A.C. ", ciudad="", provincia="   ", regimen_tributario=""
    )
    assert datos.razon_social == "EJEMPLO S.A.C."
    assert datos.ciudad is None
    assert datos.provincia is None
    assert datos.regimen_tributario is None
    # Lo enviado vacío cuenta como enviado: borra el valor en el parche.
    assert datos.model_dump(exclude_unset=True)["ciudad"] is None


@pytest.mark.parametrize(
    ("campo", "valor", "mensaje"),
    [
        ("ruc", "123", "El RUC debe tener 11 dígitos (tiene 3)"),
        ("ruc", "20512345678X", "El RUC solo lleva números (11 dígitos)"),
        ("rep_dni", "123456789", "El DNI debe tener 8 dígitos (tiene 9)"),
        ("cci", "099-100-000123456789", "El CCI debe tener 20 dígitos (tiene 18)"),
    ],
)
def test_digitos_exactos_con_mensaje_claro(campo, valor, mensaje):
    with pytest.raises(ValidationError) as info:
        BusinessProfileUpdate(**{campo: valor})
    assert str(info.value.errors()[0]["ctx"]["error"]) == mensaje


# ───────────────────────────── emisor de preliminares ─────────────────────────────


def _largo_de(tabla, columna: str) -> int | None:  # noqa: ANN001
    tipo = tabla.__table__.c[columna].type
    return tipo.length if isinstance(tipo, String) else None


@pytest.mark.parametrize(
    ("campo", "tabla", "columna"),
    [(c, BusinessProfile, col) for c, col in _CAMPOS_PERFIL.items()]
    + [(c, FacturacionEmisor, c) for c in _CAMPOS_CONFIG],
)
def test_emisor_nunca_admite_mas_que_su_columna(campo, tabla, columna):
    """`PUT /api/preliminares/emisor` no puede provocar el 500 por largo."""
    largo = _largo_de(tabla, columna)
    if largo is None:  # TEXT: sin límite en la base
        return
    with pytest.raises(ValidationError):
        EmisorActualizar(**{campo: "1" * (largo + 1)})


def test_emisor_vacio_es_null():
    datos = EmisorActualizar(razon_social="", ruc="  ", distrito="Trujillo ")
    assert datos.razon_social is None
    assert datos.ruc is None
    assert datos.distrito == "Trujillo"


def _emisor_largo(**cambios: str) -> DatosEmisor:
    datos = {
        "razon_social": "TRANSPORTES EJEMPLO E.I.R.L.",
        "ruc": "20999999991",
        "direccion": "AV. LOS PINOS 123",
    }
    return DatosEmisor(**{**datos, **cambios})


def test_emisor_guardado_que_no_entra_en_el_pdf_se_explica_con_los_nombres_de_la_pantalla():
    """Un perfil guardado antes de los topes nuevos (razón social de 230, ciudad de 110)."""
    with pytest.raises(ErrorPreliminar) as info:
        emisor_para_pdf(_emisor_largo(razon_social="R" * 230, distrito="C" * 110))
    mensaje = info.value.mensaje
    assert mensaje == (
        "Hay datos de tu empresa que no entran en la preliminar: la razón social tiene 230 "
        "caracteres (máximo 200); el distrito (la ciudad en 'Mi empresa') tiene 110 "
        "caracteres (máximo 80). Corrígelos en 'Mi empresa' o en 'Mis datos de facturación'."
    )
    assert "razon_social" not in mensaje
    assert info.value.codigo == 422
    assert info.value.instruccion


def test_emisor_que_entra_en_el_pdf_no_da_error():
    assert emisor_para_pdf(_emisor_largo(razon_social="R" * 200)).razon_social == "R" * 200


# ───────────────────────────── caracteres de control ─────────────────────────────


@pytest.mark.parametrize("texto", ["NUL\x00X", "A\x01B", "fin\x7f", "\x1bESC"])
@pytest.mark.parametrize("campo", ["cuenta_bancaria", "razon_social", "ciudad", "telefono"])
def test_perfil_rechaza_el_caracter_nulo_y_otros_de_control(campo, texto):
    """PostgreSQL no guarda U+0000: sin esta revisión, el PUT respondía 500."""
    with pytest.raises(ValidationError) as info:
        BusinessProfileUpdate(**{campo: texto})
    assert str(info.value.errors()[0]["ctx"]["error"]) == (
        f"{NOMBRES_CAMPOS[campo]}: tiene caracteres no válidos"
    )


def test_perfil_admite_tabulacion_y_saltos_de_linea():
    assert BusinessProfileUpdate(direccion="AV. EJEMPLO 1\nINT. 2\tB").direccion == (
        "AV. EJEMPLO 1\nINT. 2\tB"
    )


@pytest.mark.parametrize("campo", ["razon_social", "urbanizacion", "establecimiento", "distrito"])
def test_emisor_rechaza_el_caracter_nulo(campo):
    with pytest.raises(ValidationError) as info:
        EmisorActualizar(**{campo: "A\x00B"})
    assert str(info.value.errors()[0]["ctx"]["error"]) == "tiene caracteres no válidos"


# ───────────────────────────── CCI ─────────────────────────────


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        (None, None),
        ("", None),
        ("   ", None),
        ("00219112345678901234", "00219112345678901234"),
        ("002-191-123456789012-34", "00219112345678901234"),
        ("002 191 123456789012 34", "00219112345678901234"),
        ("002\t191-123456789012--34", "00219112345678901234"),
    ],
)
def test_normalizar_cci_guarda_solo_los_digitos(texto, esperado):
    assert normalizar_cci(texto) == esperado


@pytest.mark.parametrize(
    ("texto", "mensaje"),
    [
        ("099-100-000123456789", "El CCI debe tener 20 dígitos (tiene 18)"),
        ("1" * 21, "El CCI debe tener 20 dígitos (tiene 21)"),
        ("002.191.123456789012.34", "El CCI solo lleva números"),
        # Dígitos que no son 0-9 (p. ej. superíndices) no cuentan como dígitos.
        ("0021911234567890123²", "El CCI solo lleva números"),
        # Algo escrito sin ningún dígito no borra el CCI guardado sin avisar.
        ("---", "El CCI solo lleva números"),
        (" - ", "El CCI solo lleva números"),
    ],
)
def test_normalizar_cci_rechaza_lo_que_no_son_20_digitos(texto, mensaje):
    with pytest.raises(ValueError, match=mensaje.replace("(", r"\(").replace(")", r"\)")):
        normalizar_cci(texto)


# ───────────────────────────── textos de los 422 ─────────────────────────────


NOMBRES = {"cuenta_bancaria": "Cuenta bancaria", "cci": "CCI"}


def test_texto_demasiado_largo_dice_campo_maximo_y_largo():
    error = {
        "type": "string_too_long",
        "loc": ("body", "cuenta_bancaria"),
        "input": " " + "9" * 130 + " ",
        "ctx": {"max_length": 120},
    }
    assert explicar_error(error, NOMBRES) == "Cuenta bancaria: máximo 120 caracteres (tiene 130)"


def test_error_de_validador_se_usa_tal_cual_sin_el_prefijo_en_ingles():
    error = {
        "type": "value_error",
        "loc": ("body", "cci"),
        "msg": "Value error, El CCI debe tener 20 dígitos (tiene 18)",
        "ctx": {"error": ValueError("El CCI debe tener 20 dígitos (tiene 18)")},
    }
    assert explicar_error(error, NOMBRES) == "El CCI debe tener 20 dígitos (tiene 18)"
    sin_ctx = {"type": "value_error", "loc": ("body", "cci"), "msg": error["msg"]}
    assert explicar_error(sin_ctx, NOMBRES) == "El CCI debe tener 20 dígitos (tiene 18)"


def test_campo_sin_nombre_usa_su_clave_y_tipo_desconocido_no_sale_en_ingles():
    error = {"type": "algo_nuevo", "loc": ("body", "otro"), "msg": "Some English text"}
    assert explicar_error(error, NOMBRES) == "otro: dato no válido"


@pytest.mark.parametrize(
    ("error", "frase"),
    [
        ({"type": "missing", "loc": ("body",)}, "Faltan los datos de la solicitud"),
        ({"type": "missing", "loc": ("body", "cci")}, "CCI: es obligatorio"),
        (
            {"type": "model_attributes_type", "loc": ("body",)},
            "Los datos enviados no tienen el formato esperado",
        ),
        ({"type": "json_invalid", "loc": ("body", 7)}, "Los datos enviados no son un JSON válido"),
        ({"type": "string_type", "loc": ("body", "cci")}, "CCI: debe ser un texto"),
    ],
)
def test_errores_sin_campo_o_de_tipo_salen_en_espanol(error, frase):
    assert explicar_error(error, NOMBRES) == frase


def test_mensaje_validacion_une_frases_sin_repetir():
    largo = {
        "type": "string_too_long",
        "loc": ("body", "cuenta_bancaria"),
        "input": "9" * 121,
        "ctx": {"max_length": 120},
    }
    assert mensaje_validacion([largo, largo], NOMBRES) == (
        "Cuenta bancaria: máximo 120 caracteres (tiene 121)."
    )
    assert mensaje_validacion([], NOMBRES) == "Los datos enviados no son válidos."


# ───────────────────── ¿texto demasiado largo en la base? ─────────────────────


def _dbapi_error(excepcion_pg: Exception) -> DBAPIError:
    """Como lo arma SQLAlchemy con asyncpg: DBAPIError -> adaptado -> asyncpg."""
    dbapi = AsyncAdapt_asyncpg_dbapi(asyncpg)
    traduccion = dbapi._asyncpg_error_translate
    clase = next(traduccion[c] for c in type(excepcion_pg).__mro__ if c in traduccion)
    adaptado = clase(excepcion_pg.args[0], excepcion_pg)
    adaptado.__cause__ = excepcion_pg
    return DBAPIError.instance("UPDATE t SET c=$1", ("x",), adaptado, dbapi.Error)


def test_detecta_el_error_de_asyncpg_por_texto_demasiado_largo():
    error = _dbapi_error(
        asyncpg.exceptions.StringDataRightTruncationError(
            "value too long for type character varying(40)"
        )
    )
    assert es_texto_demasiado_largo(error)


def test_detecta_el_sqlstate_22001_de_otro_driver():
    # psycopg expone `pgcode`/`sqlstate` en la excepción del driver.
    orig = SimpleNamespace(pgcode="22001", sqlstate=None, __cause__=None)
    assert es_texto_demasiado_largo(DBAPIError("UPDATE t", {}, orig))  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "excepcion_pg",
    [
        asyncpg.exceptions.NumericValueOutOfRangeError("value out of range"),
        asyncpg.exceptions.UniqueViolationError("duplicate key value"),
        asyncpg.exceptions.InvalidTextRepresentationError("invalid input syntax"),
    ],
)
def test_otros_errores_de_la_base_no_se_confunden(excepcion_pg):
    assert not es_texto_demasiado_largo(_dbapi_error(excepcion_pg))


def test_error_sin_excepcion_del_driver_no_es_texto_largo():
    assert not es_texto_demasiado_largo(DBAPIError("UPDATE t", {}, None))  # type: ignore[arg-type]
    assert mensaje_dato_no_guardable(DBAPIError("UPDATE t", {}, None)) is None  # type: ignore[arg-type]


def test_detecta_el_caracter_nulo_de_asyncpg():
    """SQLSTATE 22021: un texto con U+0000 (PostgreSQL no lo guarda)."""
    error = _dbapi_error(
        asyncpg.exceptions.CharacterNotInRepertoireError(
            'invalid byte sequence for encoding "UTF8": 0x00'
        )
    )
    assert es_caracter_no_valido(error)
    assert not es_texto_demasiado_largo(error)
    assert mensaje_dato_no_guardable(error) == MENSAJE_CARACTER_NO_VALIDO


def test_mensaje_segun_el_error_de_la_base():
    largo = _dbapi_error(asyncpg.exceptions.StringDataRightTruncationError("value too long"))
    assert mensaje_dato_no_guardable(largo) == MENSAJE_TEXTO_DEMASIADO_LARGO
    orig = SimpleNamespace(pgcode="22021", sqlstate=None, __cause__=None)
    assert mensaje_dato_no_guardable(DBAPIError("UPDATE t", {}, orig)) == (  # type: ignore[arg-type]
        MENSAJE_CARACTER_NO_VALIDO
    )
    otro = _dbapi_error(asyncpg.exceptions.NumericValueOutOfRangeError("value out of range"))
    assert mensaje_dato_no_guardable(otro) is None


# ───────────────────────────── migraciones ─────────────────────────────


def test_la_cabeza_de_las_migraciones_es_la_de_cuenta_bancaria():
    config = Config()  # sin alembic.ini: solo hace falta la carpeta de versiones
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    scripts = ScriptDirectory.from_config(config)
    assert scripts.get_heads() == ["e8c2f4a6b971"]
    nueva = scripts.get_revision("e8c2f4a6b971")
    assert nueva.down_revision == "b6d4f2a8c913"
    assert len(list(scripts.walk_revisions())) == 21
