"""Cambiar el vehículo de un servicio: el pedido no estaba listo (sin alistar en el concesionario, por
ejemplo) y sale otro en su lugar.

Reglas (decisión del dueño, 2026-12-27):
- Lo hace la oficina, con motivo, y solo antes de Recogido: después, el vehículo ya va en la grúa.
  Con una novedad abierta también, si el servicio venía de antes de Recogido.
- El servicio sigue: mismo conductor, mismo puesto en la ronda, mismo cobro.
- Un regreso no se cambia solo: lleva el mismo vehículo de su ida y cambia con ella.
- Quien lo cambia dice qué pasa con el que no salió: queda pendiente para otro viaje o ya no va.
"""
from enum import StrEnum

from nucleo.estados import Estado, Servicio

CAMBIABLE_DESDE = frozenset({Estado.PENDIENTE_ASIGNAR, Estado.ASIGNADO, Estado.EN_CAMINO})


class CambioDeVehiculoNoPermitido(Exception):
    pass


class VehiculoAnterior(StrEnum):
    """Qué pasa con el vehículo que no salió."""

    QUEDA_PENDIENTE = "queda_pendiente"
    YA_NO_VA = "ya_no_va"


def puede_cambiar_vehiculo(servicio: Servicio, *, es_regreso: bool) -> bool:
    """¿El estado del servicio todavía deja cambiarle el vehículo?"""
    estado = servicio.estado_previo if servicio.estado == Estado.NOVEDAD else servicio.estado
    return not es_regreso and estado in CAMBIABLE_DESDE


def verificar_cambio_de_vehiculo(servicio: Servicio, *, es_regreso: bool, motivo: str | None):
    if es_regreso:
        raise CambioDeVehiculoNoPermitido(
            "El regreso lleva el mismo vehículo de su ida: cámbielo en la ida."
        )
    if not puede_cambiar_vehiculo(servicio, es_regreso=es_regreso):
        raise CambioDeVehiculoNoPermitido(
            "El vehículo solo se cambia antes de Recogido y este servicio ya pasó de ahí."
        )
    if not (motivo or "").strip():
        raise CambioDeVehiculoNoPermitido("Escriba por qué se cambia el vehículo.")
