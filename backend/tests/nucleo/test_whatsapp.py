"""Enlace de WhatsApp para la cuenta de cobro."""
from datetime import date
from urllib.parse import parse_qs, urlsplit

import pytest

from nucleo.whatsapp import enlace, es_celular, mensaje_de_cuenta

DIA = date(2026, 11, 5)


@pytest.mark.parametrize(
    ("numero", "sirve"),
    [("3001234567", True), ("6044441234", False), ("4441234", False), ("13001234567", False)],
)
def test_solo_un_celular_colombiano_abre_chat(numero, sirve):
    assert es_celular(numero) is sirve


def test_el_enlace_lleva_el_indicativo_y_conserva_el_mensaje():
    mensaje = "Total: $ 180.000 & más\n¿Sí? #1"
    partes = urlsplit(enlace(mensaje, "3001234567"))
    assert (partes.netloc, partes.path) == ("wa.me", "/573001234567")
    assert parse_qs(partes.query) == {"text": [mensaje]}


def test_sin_numero_se_elige_el_contacto_en_whatsapp():
    assert enlace("Hola").startswith("https://wa.me/?text=")


def test_el_mensaje_dice_numero_empresa_fecha_total_y_a_donde_pagar():
    datos = {"numero": "CC-001", "empresa": "Grúas del Valle", "total": "$ 180.000", "desde": DIA}
    mensaje = mensaje_de_cuenta(**datos, hasta=DIA, pagar_a="Nequi 300")
    for parte in ("CC-001", "Grúas del Valle", "servicio del 05/11/2026", "$ 180.000", "Nequi 300"):
        assert parte in mensaje
    varios = mensaje_de_cuenta(**datos, hasta=date(2026, 11, 15))
    assert "del 05/11/2026 al 15/11/2026" in varios
    assert "Pagar a" not in varios
