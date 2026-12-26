"""Reglas de la cuenta de cobro."""
from decimal import Decimal

import pytest

from nucleo.cobro import CobroInvalido
from nucleo.cuenta_cobro import faltan_del_emisor, numero_de_cuenta, verificar_emision
from nucleo.relacion import EstadoRelacion, Relacion, anular_cuenta


@pytest.mark.parametrize(("n", "numero"), [(1, "CC-001"), (42, "CC-042"), (1234, "CC-1234")])
def test_el_numero_lleva_prefijo_y_tres_cifras_al_menos(n, numero):
    assert numero_de_cuenta(n) == numero


def test_el_consecutivo_empieza_en_uno():
    with pytest.raises(CobroInvalido):
        numero_de_cuenta(0)


def test_no_sale_sin_nombre_ni_documento_de_quien_cobra():
    assert faltan_del_emisor(" ", "") == ["el nombre", "el NIT o la cédula"]
    with pytest.raises(CobroInvalido, match="Falta el nombre y el NIT"):
        verificar_emision("", "", Decimal(0))


def test_no_lleva_iva():
    verificar_emision("Grúas", "900", Decimal(0))
    with pytest.raises(CobroInvalido, match="IVA"):
        verificar_emision("Grúas", "900", Decimal(19))


def test_anular_la_cuenta_de_una_relacion_exige_motivo_y_guarda_el_numero():
    facturada = Relacion(EstadoRelacion.FACTURADA, "CC-007")
    with pytest.raises(CobroInvalido, match="motivo"):
        anular_cuenta(facturada, " ")
    anulada = anular_cuenta(facturada, "Valor errado")
    assert anulada.estado == EstadoRelacion.DESCARTADA
    assert anulada.numero_factura is None
    assert anulada.motivo_descarte == "Cuenta de cobro CC-007 anulada: Valor errado"


@pytest.mark.parametrize(
    "estado", [EstadoRelacion.ARMADA, EstadoRelacion.PAGADA, EstadoRelacion.DESCARTADA]
)
def test_solo_se_anula_una_cuenta_emitida_y_sin_pagar(estado):
    with pytest.raises(CobroInvalido):
        anular_cuenta(Relacion(estado, "CC-007"), "motivo")
