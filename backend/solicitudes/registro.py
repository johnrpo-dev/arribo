"""Registro de una solicitud desde el formulario del panel.

- `registrar_solicitud` crea en una sola transacción el cliente nuevo (si lo hay), los contactos,
  los vehículos, la solicitud y un servicio por vehículo.
- `completar_borrador` guarda lo digitado sobre un borrador (solo borradores) con el mismo
  formulario: actualiza datos y vehículos, agrega los nuevos y cancela, con motivo, los que se
  quitan (nada se borra).
- Al quedar abierta, un evento con regreso recibe por cada vehículo su servicio de regreso,
  enlazado al de ida (`Servicio.regreso_de`); el regreso va del destino al origen.
- `cerrar_no_concretada` cierra con motivo una solicitud que nunca se asignó.
- `duplicados_activos` encuentra servicios activos de los mismos vehículos en otras solicitudes
  (es una advertencia: no bloquea).

Toda escritura corre en una transacción: si algo falla a mitad, no queda nada guardado. Las reglas
son de `nucleo/registro.py`; aquí solo se cargan los datos, se pregunta al núcleo y se guarda.
"""
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from django.db import transaction
from django.db.models import Q

from clientes.models import Cliente, Contacto, TelefonoCliente, TipoCliente
from nucleo.estados import TERMINALES, Estado
from nucleo.registro import (
    CierreNoPermitido,
    Faltante,
    crea_regreso,
    faltantes_para_abrir,
    verificar_cierre_no_concretada,
)
from nucleo.tipos import TipoServicio

from . import operaciones
from .models import EstadoRegistro, EventoEstado, Servicio, Solicitud, Vehiculo

# Filas del historial reciente que se muestran al encontrar al cliente.
FILAS_HISTORIAL = 5
MOTIVO_QUITADO = "Se quitó el vehículo al completar el borrador."


@dataclass(frozen=True)
class ClienteNuevo:
    nombre: str
    tipo: str
    telefono: str  # ya normalizado
    documento: str = ""  # cédula o NIT, ya normalizado; vacío si no la dio


@dataclass(frozen=True)
class DatosContacto:
    nombre: str
    telefono: str  # ya normalizado


@dataclass(frozen=True)
class DatosVehiculo:
    placa: str  # ya normalizada
    vin: str  # ya normalizado y válido
    numero_bodega: str = ""  # ya normalizado y válido; no identifica un vehículo guardado
    marca: str = ""
    linea: str = ""
    color: str = ""
    referencia_externa: str = ""
    servicio_id: int | None = None  # el servicio del borrador que esta fila edita
    quitar: bool = False  # solo con servicio_id: cancelar ese servicio

    @property
    def tiene_datos(self) -> bool:
        return any(
            (getattr(self, campo) or "").strip()
            for campo in ("placa", "vin", "numero_bodega", "marca", "linea", "color")
        )


@dataclass(frozen=True)
class DatosRegistro:
    """Lo que trae el formulario ya validado. `solicitante` o `cliente_nuevo`, uno de los dos."""

    tipo: str
    solicitante: Cliente | None = None
    cliente_nuevo: ClienteNuevo | None = None
    pagador: Cliente | None = None  # None = paga el solicitante
    # Lo digitado para un cliente ya guardado: se le agrega si no lo tenía.
    documento: str = ""
    telefono: str = ""
    documento_pagador: str = ""
    origen: str = ""
    destino: str = ""
    contacto_origen: DatosContacto | None = None
    contacto_destino: DatosContacto | None = None
    vehiculos: tuple[DatosVehiculo, ...] = ()
    programada_para: datetime | None = None
    tiene_regreso: bool | None = None  # solo se guarda en un evento
    fecha_regreso: datetime | None = None


class VehiculoEnConflicto(ValueError):
    """La placa y el VIN digitados no pueden ser del mismo vehículo guardado."""

    def __init__(self, campo, mensaje):
        super().__init__(mensaje)
        self.campo = campo


class DocumentoEnConflicto(ValueError):
    """El cliente elegido ya tiene otra cédula o NIT."""


class SolicitudNoEditable(ValueError):
    """Solo un borrador se completa con el formulario de registro."""


def vehiculo_existente(placa: str, vin: str) -> Vehiculo | None:
    """El vehículo ya guardado con esa placa o ese VIN, o None si es nuevo.

    La placa y el VIN son únicos: si apuntan a vehículos distintos, o el vehículo guardado tiene
    otra placa u otro VIN, se lanza VehiculoEnConflicto con el campo al que corresponde el error.
    """
    por_placa = Vehiculo.objects.filter(placa=placa).first() if placa else None
    por_vin = Vehiculo.objects.filter(vin=vin).first() if vin else None
    if por_placa and por_vin and por_placa.pk != por_vin.pk:
        raise VehiculoEnConflicto("vin", f"Ese VIN ya es del vehículo {por_vin}.")
    if por_placa and vin and por_placa.vin and por_placa.vin != vin:
        raise VehiculoEnConflicto(
            "vin", f"El vehículo con placa {placa} ya tiene otro VIN: {por_placa.vin}."
        )
    if por_vin and placa and por_vin.placa and por_vin.placa != placa:
        raise VehiculoEnConflicto(
            "placa", f"El vehículo con ese VIN ya tiene otra placa: {por_vin.placa}."
        )
    return por_placa or por_vin


def historial_reciente(cliente) -> list[Solicitud]:
    """Últimas solicitudes que pidió el cliente, la más reciente primero."""
    return list(
        Solicitud.objects.filter(solicitante=cliente).order_by("-creada_en")[:FILAS_HISTORIAL]
    )


def servicios_de_ida(solicitud: Solicitud):
    """Un servicio por vehículo: sin los de regreso ni los cancelados (vehículos quitados)."""
    return solicitud.servicios.filter(regreso_de__isnull=True).exclude(
        estado=Estado.CANCELADO.value
    )


def faltantes_de(solicitud: Solicitud) -> list[Faltante]:
    """Lo que le falta a una solicitud guardada para quedar abierta.

    Lee los servicios con `servicios.all()` y los clientes por su relación, así que aprovecha lo
    precargado (`prefetch_related("servicios")`, `select_related("solicitante", "pagador")`): el
    tablero lo pide para varios borradores sin una consulta por cada uno.
    """
    idas = [
        s
        for s in solicitud.servicios.all()
        if s.regreso_de_id is None and s.estado != Estado.CANCELADO.value
    ]
    return faltantes_para_abrir(
        tiene_solicitante=solicitud.solicitante_id is not None,
        tipo=solicitud.tipo,
        origen=solicitud.origen,
        destino=solicitud.destino,
        vehiculos=len(idas),
        tiene_regreso=solicitud.tiene_regreso,
        paga_aseguradora=solicitud.pagador_id is not None
        and solicitud.pagador.tipo == TipoCliente.ASEGURADORA,
        vehiculos_sin_referencia=sum(1 for s in idas if not s.referencia_externa),
        solicitante_con_documento=bool(solicitud.solicitante_id and solicitud.solicitante.documento),
        pagador_con_documento=solicitud.pagador_id in (None, solicitud.solicitante_id)
        or bool(solicitud.pagador.documento),
    )


def faltantes_de_datos(datos: DatosRegistro) -> list[Faltante]:
    """Lo que le faltaría a lo digitado para quedar abierta, antes de guardar. Misma regla que
    `faltantes_de` (`nucleo.registro.faltantes_para_abrir`), leída del formulario: paga el
    solicitante si no hay otro pagador, y los vehículos marcados para quitar no cuentan."""
    idas = [v for v in datos.vehiculos if not v.quitar]
    if datos.pagador is not None:
        tipo_pagador = datos.pagador.tipo
    elif datos.solicitante is not None:
        tipo_pagador = datos.solicitante.tipo
    else:
        tipo_pagador = datos.cliente_nuevo.tipo if datos.cliente_nuevo else None
    solicitante = datos.solicitante or datos.cliente_nuevo
    paga_otro = datos.pagador is not None and datos.pagador != datos.solicitante
    return faltantes_para_abrir(
        tiene_solicitante=datos.solicitante is not None or datos.cliente_nuevo is not None,
        tipo=datos.tipo,
        origen=datos.origen,
        destino=datos.destino,
        vehiculos=len(idas),
        tiene_regreso=datos.tiene_regreso,
        paga_aseguradora=tipo_pagador == TipoCliente.ASEGURADORA,
        vehiculos_sin_referencia=sum(1 for v in idas if not v.referencia_externa),
        solicitante_con_documento=bool(solicitante and (solicitante.documento or datos.documento)),
        pagador_con_documento=not paga_otro
        or bool(datos.pagador.documento or datos.documento_pagador),
    )


# --- Duplicados --------------------------------------------------------------------------------


@dataclass(frozen=True)
class Duplicado:
    """Un vehículo digitado que ya tiene un servicio activo en otra solicitud."""

    identificacion: str  # placa o VIN
    solicitud_id: int
    estado: str  # etiqueta del estado del servicio

    @property
    def clave(self) -> str:
        return f"{self.identificacion}@{self.solicitud_id}"


def duplicados_activos(
    vehiculos: Iterable[DatosVehiculo], *, excluir_solicitud: int | None = None
) -> list[Duplicado]:
    """Servicios activos (no terminales) de los mismos vehículos, por placa o VIN, en otras
    solicitudes que no estén cerradas como no concretadas. Solo advierte: no bloquea."""
    vehiculos = [v for v in vehiculos if not v.quitar]
    placas = {v.placa for v in vehiculos if v.placa}
    vins = {v.vin for v in vehiculos if v.vin}
    if not placas and not vins:
        return []
    servicios = (
        Servicio.objects.filter(Q(vehiculo__placa__in=placas) | Q(vehiculo__vin__in=vins))
        .exclude(estado__in=[estado.value for estado in TERMINALES])
        .exclude(solicitud__estado_registro=EstadoRegistro.NO_CONCRETADA)
        .select_related("vehiculo")
        .order_by("solicitud_id", "pk")
    )
    if excluir_solicitud is not None:
        servicios = servicios.exclude(solicitud_id=excluir_solicitud)
    duplicados = {}
    for servicio in servicios:
        placa, vin = servicio.vehiculo.placa, servicio.vehiculo.vin
        identificacion = placa if placa in placas else vin
        duplicado = Duplicado(identificacion, servicio.solicitud_id, servicio.get_estado_display())
        duplicados.setdefault(duplicado.clave, duplicado)
    return list(duplicados.values())


# --- Registrar y completar ---------------------------------------------------------------------


def registrar_solicitud(
    datos: DatosRegistro, *, usuario, abrir: bool = True
) -> tuple[Solicitud, list[Faltante]]:
    """Guarda la solicitud. Queda abierta si `abrir` y no le falta nada; si no, borrador.

    Devuelve la solicitud y lo que le falta para quedar abierta (vacío si nada). Cada vehículo
    tiene su servicio pendiente de asignar también en un borrador, para no perder lo digitado: un
    servicio de un borrador no se puede asignar (`operaciones.asignar` lo impide).
    """
    with transaction.atomic():
        solicitante = _solicitante(datos)
        solicitud = Solicitud(creada_por=usuario, estado_registro=EstadoRegistro.BORRADOR)
        _cargar(solicitud, datos, solicitante)
        solicitud.save()
        _guardar_vehiculos(solicitud, datos.vehiculos, usuario=usuario)
        faltantes = _abrir_si_completa(solicitud, abrir)
    return solicitud, faltantes


def completar_borrador(
    solicitud: Solicitud, datos: DatosRegistro, *, usuario, abrir: bool = True
) -> tuple[Solicitud, list[Faltante]]:
    """Guarda lo digitado sobre un borrador; queda abierta si `abrir` y ya no le falta nada.

    Solo borradores (SolicitudNoEditable si no): una solicitud abierta no se edita aquí. La fila
    de la solicitud queda bloqueada hasta el final, para que dos personas no la completen a la vez.
    """
    with transaction.atomic():
        bloqueada = Solicitud.objects.select_for_update().get(pk=solicitud.pk)
        if bloqueada.estado_registro != EstadoRegistro.BORRADOR:
            raise SolicitudNoEditable("Solo un borrador se completa; esta solicitud ya no lo es.")
        anterior = bloqueada.solicitante
        solicitante = _solicitante(datos)
        _cargar(bloqueada, datos, solicitante)
        bloqueada.save()
        _desactivar_provisional(anterior)
        _guardar_vehiculos(bloqueada, datos.vehiculos, usuario=usuario)
        faltantes = _abrir_si_completa(bloqueada, abrir)
    return bloqueada, faltantes


def _cargar(solicitud: Solicitud, datos: DatosRegistro, solicitante: Cliente) -> None:
    """Pasa lo digitado a la solicitud (sin guardar). El regreso solo se guarda en un evento."""
    es_evento = datos.tipo == TipoServicio.EVENTO
    solicitud.solicitante = solicitante
    solicitud.pagador = (
        _completar_cliente(datos.pagador, documento=datos.documento_pagador)
        if datos.pagador is not None and datos.pagador != solicitante
        else solicitante
    )
    solicitud.tipo = datos.tipo
    solicitud.origen = datos.origen.strip()
    solicitud.destino = datos.destino.strip()
    solicitud.contacto_origen = _contacto(
        datos.contacto_origen or _quien_pide(solicitante, datos.telefono)
    )
    solicitud.contacto_destino = _contacto(datos.contacto_destino)
    solicitud.programada_para = datos.programada_para
    solicitud.tiene_regreso = datos.tiene_regreso if es_evento else None
    solicitud.fecha_regreso = datos.fecha_regreso if es_evento and datos.tiene_regreso else None


def _guardar_vehiculos(solicitud: Solicitud, vehiculos: Iterable[DatosVehiculo], *, usuario):
    """Un servicio por vehículo: edita los del borrador, crea los nuevos y cancela los quitados."""
    del_borrador = {s.pk: s for s in servicios_de_ida(solicitud).select_for_update()}
    for datos in vehiculos:
        if datos.servicio_id is not None:
            servicio = del_borrador.get(datos.servicio_id)
            if servicio is None:
                raise ValueError(f"El servicio {datos.servicio_id} no es de esta solicitud.")
            if datos.quitar:
                operaciones.cambiar_estado(
                    servicio, Estado.CANCELADO, actor=usuario, motivo=MOTIVO_QUITADO
                )
                continue
            servicio.vehiculo = _vehiculo_del_servicio(servicio, datos)
            servicio.referencia_externa = datos.referencia_externa.strip()
            servicio.save(update_fields=["vehiculo", "referencia_externa"])
        elif datos.tiene_datos and not datos.quitar:
            _crear_servicio(solicitud, _vehiculo(datos), datos.referencia_externa.strip())


def abrir_borrador(solicitud: Solicitud) -> tuple[Solicitud, list[Faltante]]:
    """Abre un borrador que ya tiene todo, sin volver a pasar por el formulario.

    Devuelve la solicitud y lo que le falta (si falta algo, sigue en borrador). Solo borradores
    (SolicitudNoEditable si no); la fila queda bloqueada para que dos personas no la abran a la vez.
    """
    with transaction.atomic():
        bloqueada = Solicitud.objects.select_for_update().get(pk=solicitud.pk)
        if bloqueada.estado_registro != EstadoRegistro.BORRADOR:
            raise SolicitudNoEditable("Solo un borrador se abre; esta solicitud ya no lo es.")
        faltantes = _abrir_si_completa(bloqueada, True)
    return bloqueada, faltantes


def _abrir_si_completa(solicitud: Solicitud, abrir: bool) -> list[Faltante]:
    """Si `abrir` y no falta nada, la deja abierta y, en un evento con regreso, crea por cada
    vehículo su servicio de regreso enlazado al de ida."""
    faltantes = faltantes_de(solicitud)
    if abrir and not faltantes:
        solicitud.estado_registro = EstadoRegistro.ABIERTA
        solicitud.save(update_fields=["estado_registro"])
        if crea_regreso(solicitud.tipo, solicitud.tiene_regreso):
            for ida in servicios_de_ida(solicitud):
                Servicio.objects.create(
                    solicitud=solicitud,
                    vehiculo_id=ida.vehiculo_id,
                    referencia_externa=ida.referencia_externa,
                    regreso_de=ida,
                )
    return faltantes


# --- No concretada -----------------------------------------------------------------------------


def puede_cerrarse_no_concretada(solicitud: Solicitud) -> bool:
    """Para mostrar u ocultar la opción en el detalle (la regla es del núcleo)."""
    try:
        _verificar_cierre(solicitud, motivo="consulta")
    except CierreNoPermitido:
        return False
    return True


def cerrar_no_concretada(solicitud: Solicitud, *, motivo: str, detalle: str = "") -> Solicitud:
    """Cierra como no concretada una solicitud (borrador o abierta) que nunca se asignó.

    Bloquea la solicitud y las filas de sus servicios: una asignación simultánea espera y, al
    seguir, ve la solicitud cerrada (`operaciones.asignar` vuelve a leerla); o, si asignó primero,
    el cierre ve el servicio asignado y se rechaza. Lanza `nucleo.registro.CierreNoPermitido`.
    Los servicios no se cancelan: "no concretada" es de la solicitud y es distinto de "Cancelado".
    """
    with transaction.atomic():
        bloqueada = Solicitud.objects.select_for_update().get(pk=solicitud.pk)
        list(Servicio.objects.select_for_update().filter(solicitud=bloqueada))
        _verificar_cierre(bloqueada, motivo=motivo)
        bloqueada.estado_registro = EstadoRegistro.NO_CONCRETADA
        bloqueada.motivo_no_concretada = motivo
        bloqueada.detalle_no_concretada = detalle.strip()
        bloqueada.save(
            update_fields=["estado_registro", "motivo_no_concretada", "detalle_no_concretada"]
        )
    solicitud.refresh_from_db()
    return solicitud


def _verificar_cierre(solicitud: Solicitud, *, motivo: str) -> None:
    servicios = Servicio.objects.filter(solicitud=solicitud)
    verificar_cierre_no_concretada(
        ya_no_concretada=solicitud.estado_registro == EstadoRegistro.NO_CONCRETADA,
        estados=[Estado(e) for e in servicios.values_list("estado", flat=True)],
        alguno_fue_asignado=EventoEstado.objects.filter(
            servicio__solicitud=solicitud, destino=Estado.ASIGNADO.value
        ).exists(),
        motivo=motivo,
    )


# --- Apoyo -------------------------------------------------------------------------------------


def _solicitante(datos: DatosRegistro) -> Cliente:
    if datos.solicitante is None:
        return _crear_cliente(datos.cliente_nuevo)
    return _completar_cliente(
        datos.solicitante, documento=datos.documento, telefono=datos.telefono
    )


def _crear_cliente(nuevo: ClienteNuevo) -> Cliente:
    cliente = Cliente.objects.create(
        nombre=nuevo.nombre.strip(), tipo=nuevo.tipo, documento=nuevo.documento
    )
    TelefonoCliente.objects.create(cliente=cliente, numero=nuevo.telefono)
    return cliente


def _completar_cliente(cliente: Cliente, *, documento: str = "", telefono: str = "") -> Cliente:
    """Le agrega a un cliente guardado la cédula o NIT que no tenía y un teléfono nuevo. Nunca
    cambia una cédula o NIT que ya tenía (DocumentoEnConflicto)."""
    if documento and documento != cliente.documento:
        cliente = Cliente.objects.select_for_update().get(pk=cliente.pk)
        if cliente.documento and cliente.documento != documento:
            raise DocumentoEnConflicto(
                f"{cliente} ya tiene otra cédula o NIT: {cliente.documento_visible}."
            )
        cliente.documento = documento
        cliente.save(update_fields=["documento"])
    if telefono:
        TelefonoCliente.objects.get_or_create(cliente=cliente, numero=telefono)
    return cliente


def _desactivar_provisional(cliente: Cliente) -> None:
    """Un borrador sin cédula o NIT guarda un cliente provisional. Si al completarlo resulta ser uno
    ya registrado, el provisional queda sin solicitudes: se desactiva para que no se ofrezca más."""
    if cliente.documento or Cliente.objects.filter(pk=cliente.pk).exclude(documento="").exists():
        return
    if not Solicitud.objects.filter(Q(solicitante=cliente) | Q(pagador=cliente)).exists():
        Cliente.objects.filter(pk=cliente.pk).update(activo=False)


def _quien_pide(solicitante: Cliente, telefono: str) -> DatosContacto | None:
    """Sin quien entrega, el conductor llama a quien pidió el servicio (decisión del dueño,
    2026-12-26): al teléfono de esta llamada o, si no se escribió, al primero que tiene guardado."""
    if not telefono:
        telefono = solicitante.telefonos.order_by("pk").values_list("numero", flat=True).first()
    if not telefono:
        return None
    return DatosContacto(_nombre_de_contacto(solicitante), telefono)


def _nombre_de_contacto(solicitante: Cliente) -> str:
    return solicitante.nombre[: Contacto._meta.get_field("nombre").max_length].strip()


def entrega_quien_pide(solicitud: Solicitud) -> bool:
    """¿El contacto del origen es quien pidió el servicio? Al completar un borrador no se muestra
    como escrito: si cambian el cliente o el teléfono, el conductor llamaría al anterior."""
    contacto, solicitante = solicitud.contacto_origen, solicitud.solicitante
    return (
        contacto is not None
        and contacto.nombre.casefold() == _nombre_de_contacto(solicitante).casefold()
        and solicitante.telefonos.filter(numero=contacto.telefono).exists()
    )


def _contacto(datos: DatosContacto | None) -> Contacto | None:
    """El contacto ya guardado con ese nombre y teléfono, o uno nuevo."""
    if datos is None:
        return None
    nombre = datos.nombre.strip()
    existente = Contacto.objects.filter(telefono=datos.telefono, nombre__iexact=nombre).first()
    return existente or Contacto.objects.create(nombre=nombre, telefono=datos.telefono)


def _vehiculo(datos: DatosVehiculo) -> Vehiculo:
    """El vehículo guardado (completando lo que le faltaba) o uno nuevo."""
    vehiculo = vehiculo_existente(datos.placa, datos.vin)
    if vehiculo is None:
        return Vehiculo.objects.create(
            placa=datos.placa,
            vin=datos.vin,
            numero_bodega=datos.numero_bodega,
            marca=datos.marca.strip(),
            linea=datos.linea.strip(),
            color=datos.color.strip(),
        )
    cambios = []
    for campo in ("placa", "vin", "numero_bodega", "marca", "linea", "color"):
        nuevo = getattr(datos, campo).strip()
        if nuevo and not getattr(vehiculo, campo):
            setattr(vehiculo, campo, nuevo)
            cambios.append(campo)
    if cambios:
        vehiculo.save(update_fields=cambios)
    return vehiculo


def _vehiculo_del_servicio(servicio: Servicio, datos: DatosVehiculo) -> Vehiculo:
    """El vehículo de una fila que edita un servicio del borrador.

    Con placa o VIN, el vehículo de esa placa o VIN (guardado o nuevo). Sin ninguno de los dos,
    si el vehículo actual tampoco los tiene, se corrigen ahí número de bodega, marca, línea y
    color: un vehículo sin placa ni VIN solo se alcanza por este servicio (el número de bodega no
    es único), y así no se crea otro en cada edición.
    """
    actual = servicio.vehiculo
    if datos.placa or datos.vin or actual.placa or actual.vin:
        return _vehiculo(datos)
    actual.numero_bodega, actual.marca, actual.linea, actual.color = (
        datos.numero_bodega,
        datos.marca.strip(),
        datos.linea.strip(),
        datos.color.strip(),
    )
    actual.save(update_fields=["numero_bodega", "marca", "linea", "color"])
    return actual


def _crear_servicio(solicitud: Solicitud, vehiculo: Vehiculo, referencia: str = "") -> Servicio:
    return Servicio.objects.create(
        solicitud=solicitud, vehiculo=vehiculo, referencia_externa=referencia
    )
