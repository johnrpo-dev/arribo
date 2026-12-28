"""Cuándo se puede cambiar el vehículo de un servicio (`nucleo/cambio_vehiculo.py`)."""
import pytest

from nucleo.cambio_vehiculo import (
    CambioDeVehiculoNoPermitido,
    puede_cambiar_vehiculo,
    verificar_cambio_de_vehiculo,
)
from nucleo.estados import Estado, Servicio

E = Estado
ANTES_DE_RECOGER = [
    Servicio(E.PENDIENTE_ASIGNAR),
    Servicio(E.ASIGNADO),
    Servicio(E.EN_CAMINO),
    Servicio(E.NOVEDAD, E.ASIGNADO),
    Servicio(E.NOVEDAD, E.EN_CAMINO),
]
YA_NO = [
    Servicio(E.RECOGIDO),
    Servicio(E.NOVEDAD, E.RECOGIDO),
    Servicio(E.ENTREGADO),
    Servicio(E.CANCELADO),
]


@pytest.mark.parametrize("servicio", ANTES_DE_RECOGER)
def test_antes_de_recogido_se_cambia_con_motivo(servicio):
    assert puede_cambiar_vehiculo(servicio, es_regreso=False)
    verificar_cambio_de_vehiculo(servicio, es_regreso=False, motivo="No estaba alistado")


@pytest.mark.parametrize("servicio", YA_NO)
def test_desde_recogido_ya_no_se_cambia(servicio):
    assert not puede_cambiar_vehiculo(servicio, es_regreso=False)
    with pytest.raises(CambioDeVehiculoNoPermitido, match="antes de Recogido"):
        verificar_cambio_de_vehiculo(servicio, es_regreso=False, motivo="No estaba alistado")


@pytest.mark.parametrize("motivo", [None, "", "   "])
def test_cambiar_exige_motivo(motivo):
    with pytest.raises(CambioDeVehiculoNoPermitido, match="por qué"):
        verificar_cambio_de_vehiculo(Servicio(E.ASIGNADO), es_regreso=False, motivo=motivo)


def test_el_regreso_no_se_cambia_solo():
    assert not puede_cambiar_vehiculo(Servicio(E.ASIGNADO), es_regreso=True)
    with pytest.raises(CambioDeVehiculoNoPermitido, match="en la ida"):
        verificar_cambio_de_vehiculo(Servicio(E.ASIGNADO), es_regreso=True, motivo="x")
