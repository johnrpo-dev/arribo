"""Cédula o NIT: cómo se lee lo digitado y cómo se muestra (decisión del dueño, 22/12/2026)."""
import re

import pytest

from nucleo.identificacion import (
    PATRON_DOCUMENTO,
    DocumentoInvalido,
    digito_verificacion,
    documento_visible,
    normalizar_documento,
)


# NIT públicos conocidos, con el dígito de verificación que les asigna la DIAN.
@pytest.mark.parametrize(
    ("nit", "digito"), [("899999068", "1"), ("890903938", "8"), ("800197268", "4")]
)
def test_digito_de_verificacion_de_nit_conocidos(nit, digito):
    assert digito_verificacion(nit) == digito


@pytest.mark.parametrize(
    "digitado", ["900123456", "900.123.456", "900.123.456-8", " 900 123 456 - 8 ", "9001234568", "900123456-"]
)
def test_el_mismo_nit_escrito_de_varias_formas_es_el_mismo_numero(digitado):
    assert normalizar_documento(digitado) == "900123456"


@pytest.mark.parametrize(
    ("digitado", "numero"),
    [("1.037.612.345", "1037612345"), ("43.123.456", "43123456"), ("98765", "98765")],
)
def test_una_cedula_se_guarda_completa(digitado, numero):
    assert normalizar_documento(digitado) == numero


def test_el_rut_de_una_persona_es_su_cedula_con_digito_de_verificacion():
    cedula = "1037612345"
    assert normalizar_documento(f"{cedula}-{digito_verificacion(cedula)}") == cedula


@pytest.mark.parametrize("digitado", ["900.123.456-7", "9001234567"])
def test_un_digito_de_verificacion_que_no_corresponde_se_rechaza(digitado):
    with pytest.raises(DocumentoInvalido, match="El dígito de verificación de 900123456 es 8, no 7"):
        normalizar_documento(digitado)


@pytest.mark.parametrize("digitado", ["", None, "ABC123", "900-123-456", "-8", "900123456-88"])
def test_lo_que_no_es_un_numero_se_rechaza(digitado):
    with pytest.raises(DocumentoInvalido, match="solo con números"):
        normalizar_documento(digitado)


@pytest.mark.parametrize("digitado", ["1234", "12345678901", "00000"])
def test_largo_fuera_de_rango_se_rechaza(digitado):
    with pytest.raises(DocumentoInvalido, match="entre 5 y 10 dígitos"):
        normalizar_documento(digitado)


def test_lo_normalizado_cumple_el_patron_de_la_base():
    for texto in ("900.123.456-8", "98765", "1037612345"):
        assert re.fullmatch(PATRON_DOCUMENTO, normalizar_documento(texto))


def test_se_muestra_el_nit_con_digito_y_la_cedula_sola():
    assert documento_visible("900123456") == "900123456-8"
    assert documento_visible("1037612345") == "1037612345"
    assert documento_visible("") == ""
