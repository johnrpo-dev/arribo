"""Cambiar el vehículo de un servicio desde el panel (reglas en `nucleo/cambio_vehiculo.py`).

Todo va en una sola transacción: el servicio (y su regreso, que lleva el mismo vehículo) pasa al
vehículo nuevo; si el anterior queda pendiente, nace un servicio por asignar en la misma solicitud;
la novedad abierta queda resuelta; se guarda el `CambioVehiculo` y se avisa al conductor.
"""
from django.db import transaction

from clientes.models import TipoCliente
from nucleo.cambio_vehiculo import (
    CambioDeVehiculoNoPermitido,
    VehiculoAnterior,
    verificar_cambio_de_vehiculo,
)
from nucleo.estados import TERMINALES, Estado, Resolucion
from nucleo.identificacion import validar_identificacion

from . import operaciones, registro
from .models import CambioVehiculo, EstadoRegistro, Servicio, Vehiculo
from .registro import DatosVehiculo, Duplicado
from .senales import vehiculo_cambiado

VALORES_TERMINALES = [estado.value for estado in TERMINALES]


def cambiar_vehiculo(
    servicio, datos: DatosVehiculo, *, actor, motivo: str, anterior: str, vehiculo_visto: int
) -> CambioVehiculo:
    """Pone en el servicio el vehículo de `datos`. `anterior` dice qué pasa con el que no salió y
    `vehiculo_visto` es la llave del que mostraba la pantalla: si otra persona ya lo cambió, no se
    cambia otra vez.

    Lanza CambioDeVehiculoNoPermitido o IdentificacionIncompleta, y no queda nada guardado.
    """
    anterior = VehiculoAnterior(anterior)
    with transaction.atomic():
        actual = operaciones._bloquear(servicio)
        solicitud = actual.solicitud
        if solicitud.estado_registro != EstadoRegistro.ABIERTA:
            raise CambioDeVehiculoNoPermitido(
                "Solo se cambia el vehículo de un servicio de una solicitud abierta."
            )
        verificar_cambio_de_vehiculo(
            actual.como_nucleo(), es_regreso=actual.regreso_de_id is not None, motivo=motivo
        )
        sale = actual.vehiculo
        if sale.pk != vehiculo_visto:
            raise CambioDeVehiculoNoPermitido(
                f"Otra persona ya cambió el vehículo de este servicio: ahora es {sale}. Revise."
            )
        if _es_el_mismo(sale, datos):
            raise CambioDeVehiculoNoPermitido("Ese es el vehículo que ya tiene el servicio.")
        entra = registro._vehiculo(datos)
        if entra.pk == sale.pk:
            raise CambioDeVehiculoNoPermitido("Ese es el vehículo que ya tiene el servicio.")
        validar_identificacion(entra.placa, entra.vin, solicitud.tipo, entra.numero_bodega)
        _exigir_que_no_este(entra, actual)
        if solicitud.pagador.tipo == TipoCliente.ASEGURADORA and not datos.referencia_externa:
            raise CambioDeVehiculoNoPermitido(
                "Paga una aseguradora: escriba la referencia externa del vehículo que sale."
            )

        referencia_anterior = actual.referencia_externa
        regreso = (
            Servicio.objects.select_for_update()
            .filter(regreso_de=actual)
            .exclude(estado__in=VALORES_TERMINALES)
            .first()
        )
        cambiados = [actual, regreso] if regreso else [actual]
        for cambiado in cambiados:
            cambiado.vehiculo = entra
            cambiado.referencia_externa = datos.referencia_externa
            # Su conductor todavía no ha visto este vehículo.
            cambiado.visto_por_conductor_en = None
            cambiado.save(
                update_fields=["vehiculo", "referencia_externa", "visto_por_conductor_en"]
            )
        pendiente = None
        if anterior == VehiculoAnterior.QUEDA_PENDIENTE:
            pendiente = Servicio.objects.create(
                solicitud=solicitud, vehiculo=sale, referencia_externa=referencia_anterior
            )
            if regreso:
                Servicio.objects.create(
                    solicitud=solicitud,
                    vehiculo=sale,
                    referencia_externa=referencia_anterior,
                    regreso_de=pendiente,
                )
        cambio = CambioVehiculo.objects.create(
            servicio=actual,
            anterior=sale,
            nuevo=entra,
            referencia_anterior=referencia_anterior,
            servicio_pendiente=pendiente,
            motivo=motivo.strip(),
            actor=actor,
        )
        if actual.estado == Estado.NOVEDAD:
            operaciones.resolver_novedad(
                actual, Resolucion.REANUDAR, actor=actor, motivo=f"Se cambió el vehículo por {entra}."
            )
        for cambiado in cambiados:
            if cambiado.conductor_id is not None:
                vehiculo_cambiado.send(sender=Servicio, servicio=cambiado)
    operaciones._refrescar(servicio)
    return cambio


def _es_el_mismo(sale: Vehiculo, datos: DatosVehiculo) -> bool:
    """Un número de bodega solo no identifica un vehículo guardado (no es único): se compara aquí
    para no crear otro igual al que ya tiene el servicio."""
    return not (datos.placa or datos.vin) and datos.numero_bodega == sale.numero_bodega != ""


def _exigir_que_no_este(vehiculo: Vehiculo, servicio: Servicio) -> None:
    otro = (
        Servicio.objects.filter(
            solicitud_id=servicio.solicitud_id, vehiculo=vehiculo, regreso_de__isnull=True
        )
        .exclude(pk=servicio.pk)
        .exclude(estado__in=VALORES_TERMINALES)
        .first()
    )
    if otro is not None:
        raise CambioDeVehiculoNoPermitido(
            f"{vehiculo} ya está en esta solicitud: es el servicio N.º {otro.pk}. Asigne ese "
            "servicio al conductor y deje este para otro viaje."
        )


def advertencias(servicio: Servicio, datos: DatosVehiculo) -> list[Duplicado]:
    """Lo que conviene revisar antes de guardar, sin bloquear: el vehículo que entra tiene un
    servicio activo en otra solicitud, o su número de bodega ya está en esta."""
    avisos = registro.duplicados_activos([datos], excluir_solicitud=servicio.solicitud_id)
    if datos.numero_bodega:
        repetido = (
            Servicio.objects.filter(
                solicitud_id=servicio.solicitud_id,
                vehiculo__numero_bodega=datos.numero_bodega,
                regreso_de__isnull=True,
            )
            .exclude(pk=servicio.pk)
            .exclude(estado__in=VALORES_TERMINALES)
            .first()
        )
        if repetido is not None:
            avisos.append(
                Duplicado(
                    f"El número de bodega {datos.numero_bodega}",
                    servicio.solicitud_id,
                    repetido.get_estado_display(),
                )
            )
    return avisos
