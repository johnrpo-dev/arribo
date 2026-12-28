"""Operaciones sobre servicios: la única forma de cambiar su estado, su conductor o su grúa.

Cada función corre en su propia transacción, bloquea la fila del servicio (`select_for_update`) y
deja exactamente un EventoEstado por cambio. Las reglas son las de `nucleo/`: aquí solo se cargan
los datos, se llama al núcleo y se guarda lo que decide.

- Panel: `asignar`, `reasignar`, `cambiar_estado`, `resolver_novedad`, y `mover_en_ronda` (el
  orden en que el conductor atiende sus servicios; no es un cambio de estado). Si una regla no se cumple,
  lanzan la excepción del núcleo (TransicionInvalida, CapacidadExcedida, InicioExcedido,
  IdentificacionIncompleta) o una de este módulo, y no queda ni evento ni cambio.
- App del conductor: `aplicar_evento_del_conductor`, `aplicar_lote_del_conductor` y
  `sincronizar_lote_del_conductor` (la que usa la API; las tres pasan por `_aplicar_evento`). Nunca
  rechazan lo que el conductor hizo: si no encaja, el evento se guarda como conflicto con su
  motivo, el servicio sigue igual y se avisa con `senales.evento_del_conductor_guardado` (`alertas`
  abre la alerta a logística). Solo se rechaza lo que no se puede guardar: un id ya usado con
  otro contenido o un servicio que no existe. Un Recogido puede traer la placa o el VIN que el
  conductor digitó (1a-13b): completan el vehículo y lo que no encaje queda por revisar. Un
  Recogido con la grúa llena o un En camino con tantos servicios iniciados sin finalizar como
  puestos se aplican igual (el hecho físico manda), quedan marcados en el evento y abren alerta.

Cuando un servicio queda Entregado (desde el panel o la app) se envía `senales.servicio_entregado`
en la misma transacción; `cobros` la escucha para crear la línea de cobro sin que esta app lo importe.
Al asignar o reasignar se envía `senales.servicio_asignado`, también en la transacción; `api` la
escucha para encolar los avisos push a los conductores (1a-14).
"""
import logging
import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

from configuracion.models import configuracion_vigente
from flota.models import Conductor, Grua, grua_vigente
from nucleo.capacidad import (
    CapacidadExcedida,
    InicioExcedido,
    verificar_inicio,
    verificar_recogida,
)
from nucleo.estados import (
    TERMINALES,
    Estado,
    Resolucion,
    TransicionInvalida,
    a_bordo,
    en_curso,
    transicionar,
)
from nucleo.estados import Servicio as ServicioNucleo
from nucleo.estados import reasignar as reasignar_en_nucleo
from nucleo.estados import resolver_novedad as resolver_novedad_en_nucleo
from nucleo.evidencia import se_enlaza
from nucleo.identificacion import (
    CampoIdentificacion,
    DatoPorRevisar,
    IdentificacionIncompleta,
    MomentoIdentificacion,
    Revision,
    completar_identificacion,
    identificacion_exigida,
    normalizar_placa,
    normalizar_vin,
    validar_identificacion,
    validar_identificacion_al_recoger,
)
from nucleo.ronda import MovimientoInvalido, numerar, siguiente_orden
from nucleo.ronda import mover as mover_en_nucleo
from nucleo.sincronizacion import Evento, Motivo, Resultado, decidir, es_reenvio, ordenar

from .disponibilidad import motivos_de_bloqueo
from .models import (
    ETIQUETAS_ESTADO,
    VALORES_EN_RONDA,
    CambioVehiculo,
    EstadoRegistro,
    EventoEstado,
    Evidencia,
    OrigenEvento,
    ResultadoEvento,
    Servicio,
    Solicitud,
    Vehiculo,
)
from .senales import (
    evento_del_conductor_guardado,
    evento_del_conductor_rechazado,
    servicio_asignado,
    servicio_entregado,
)

registro = logging.getLogger(__name__)


class ConductorBloqueado(Exception):
    """El conductor no puede recibir asignaciones nuevas (ver `disponibilidad.motivos_de_bloqueo`)."""


class SinGruaVigente(ConductorBloqueado):
    """El conductor no tiene una grúa asignada en este momento."""


class SolicitudNoAsignable(Exception):
    """La solicitud es un borrador o no se concretó: sus servicios no se asignan."""


class MismoConductor(Exception):
    """Se intentó reasignar un servicio al conductor que ya lo tiene."""


def identificacion_exigida_al_asignar() -> bool:
    """¿Se exige placa o VIN ya al asignar? Lo decide la opción "Momento en que se exige placa o
    VIN" de la configuración (por defecto "Al recoger"); la regla es `identificacion_exigida`."""
    return identificacion_exigida(
        configuracion_vigente().momento_placa_vin, MomentoIdentificacion.AL_ASIGNAR
    )


# --- Panel -------------------------------------------------------------------------------------


def asignar(servicio, conductor, *, actor, motivo=None) -> EventoEstado:
    """Pendiente de asignar → Asignado. La grúa sale de la asignación vigente del conductor y
    queda guardada en el servicio (si después el conductor cambia de grúa, el servicio no cambia).
    El servicio entra al final de la ronda del conductor. Un conductor bloqueado (sin grúa, grúa
    fuera de servicio o inactiva, conductor inactivo) no recibe asignaciones.
    """
    with transaction.atomic():
        bloqueado = _bloquear(servicio)
        nuevo = transicionar(bloqueado.como_nucleo(), Estado.ASIGNADO)
        _exigir_solicitud_asignable(bloqueado)
        if identificacion_exigida_al_asignar():
            _exigir_identificacion(bloqueado)
        _pasar_al_conductor(bloqueado, conductor)
        evento = _guardar_desde_el_panel(bloqueado, nuevo, actor=actor, motivo=motivo)
        servicio_asignado.send(sender=Servicio, servicio=bloqueado, conductor_anterior=None)
    _refrescar(servicio)
    return evento


def reasignar(servicio, conductor, *, actor, motivo=None) -> EventoEstado:
    """Pasar el servicio a otro conductor antes de recoger el vehículo (queda Asignado, con la
    grúa vigente del nuevo conductor y al final de su ronda). Los dos conductores reciben aviso
    push: el nuevo, de que lo tiene; el anterior, de que ya no es suyo."""
    with transaction.atomic():
        bloqueado = _bloquear(servicio)
        nuevo = reasignar_en_nucleo(bloqueado.como_nucleo())
        if bloqueado.conductor_id == _pk(conductor):
            raise MismoConductor("El servicio ya es de ese conductor: elija otro para reasignar.")
        anterior = bloqueado.conductor
        _pasar_al_conductor(bloqueado, conductor)
        evento = _guardar_desde_el_panel(bloqueado, nuevo, actor=actor, motivo=motivo)
        servicio_asignado.send(sender=Servicio, servicio=bloqueado, conductor_anterior=anterior)
    _refrescar(servicio)
    return evento


def mover_en_ronda(servicio, direccion) -> list[int]:
    """Sube o baja el servicio un puesto en la ronda de su conductor y la numera de nuevo 1, 2,
    3... Devuelve la ronda (llaves de los servicios) en el orden nuevo. El orden no es un cambio de
    estado: no deja evento."""
    with transaction.atomic():
        actual = Servicio.objects.filter(pk=_pk(servicio)).values("conductor_id", "estado").get()
        if actual["conductor_id"] is None or actual["estado"] not in VALORES_EN_RONDA:
            raise MovimientoInvalido("El servicio no está en la ronda de ningún conductor.")
        # Mismo orden de bloqueo que asignar y reasignar: primero el conductor.
        Conductor.objects.select_for_update().get(pk=actual["conductor_id"])
        ronda = list(
            _ronda(actual["conductor_id"]).select_for_update().values_list("pk", flat=True)
        )
        nueva = mover_en_nucleo(ronda, _pk(servicio), direccion)
        _numerar(nueva)
    return nueva


def ronda_de(conductor) -> list[Servicio]:
    """Los servicios no terminales del conductor en el orden en que los atiende."""
    return list(_ronda(_pk(conductor)).select_related("vehiculo", "solicitud"))


def consulta_ronda(conductor):
    """Como `ronda_de`, pero sin evaluar: quien la usa agrega sus `select_related` (la API)."""
    return _ronda(_pk(conductor))


def marcar_vistos(conductor, servicio_ids: Iterable[int]) -> int:
    """La app del conductor descargó estos servicios (su lista o un detalle): los que siguen en su
    ronda y no estaban vistos quedan vistos ahora. Devuelve cuántos se marcaron.

    No es un cambio de estado (no deja evento) y no bloquea filas: es un solo UPDATE que vuelve a
    exigir el conductor. Si el servicio se reasignó mientras tanto, PostgreSQL revisa la condición
    sobre la fila ya reasignada y no lo marca a nombre del conductor que lo perdió.
    """
    ids = list(servicio_ids)
    if not ids:
        return 0
    return Servicio.objects.filter(
        pk__in=ids,
        conductor_id=_pk(conductor),
        estado__in=VALORES_EN_RONDA,
        visto_por_conductor_en__isnull=True,
    ).update(visto_por_conductor_en=timezone.now())


def cambiar_estado(servicio, destino, *, actor, motivo=None, nombre_quien=None) -> EventoEstado:
    """Cambio de estado hecho desde el panel: cancelar o abrir una novedad (con motivo), o marcar
    en camino, recogido o entregado en nombre del conductor.

    Recogido exige la placa o el VIN del vehículo y que la grúa tenga un puesto libre. En camino
    exige que el conductor no tenga ya tantos servicios iniciados sin finalizar como puestos tiene
    la grúa (InicioExcedido, con los que debe terminar).
    """
    destino = Estado(destino)
    if destino == Estado.ASIGNADO:
        raise TransicionInvalida("Para asignar un servicio se usa asignar(), que exige conductor.")
    with transaction.atomic():
        bloqueado = _bloquear(servicio)
        nuevo = transicionar(bloqueado.como_nucleo(), destino, motivo=motivo)
        if destino == Estado.EN_CAMINO:
            _verificar_inicio(bloqueado)
        if destino == Estado.RECOGIDO:
            _exigir_identificacion(bloqueado)
            _verificar_capacidad(bloqueado)
        evento = _guardar_desde_el_panel(
            bloqueado, nuevo, actor=actor, motivo=motivo, nombre_quien=nombre_quien
        )
    _refrescar(servicio)
    return evento


def resolver_novedad(servicio, resolucion, *, actor, motivo=None) -> EventoEstado:
    """Salir de una novedad: reanudar (vuelve al estado previo), reasignar (vuelve a la cola, sin
    conductor ni grúa) o cancelar (con motivo)."""
    resolucion = Resolucion(resolucion)
    with transaction.atomic():
        bloqueado = _bloquear(servicio)
        nuevo = resolver_novedad_en_nucleo(bloqueado.como_nucleo(), resolucion, motivo=motivo)
        evento = _guardar_desde_el_panel(bloqueado, nuevo, actor=actor, motivo=motivo)
    _refrescar(servicio)
    return evento


# --- App del conductor -------------------------------------------------------------------------


@dataclass(frozen=True)
class EventoDelConductor(Evento):
    """Un toque del conductor tal como llega de la app.

    Lo que el núcleo usa para decidir está en `nucleo.sincronizacion.Evento`; esto agrega lo que
    solo se guarda.
    """

    nombre_quien: str | None = None
    latitud: float | None = None
    longitud: float | None = None
    # Solo en un Recogido (1a-13b): lo que el conductor digitó porque el vehículo llegó sin ello,
    # normalizado. Vacío si no digitó nada o en otro destino.
    placa: str = ""
    vin: str = ""


@dataclass(frozen=True)
class Aplicacion:
    """Lo que pasó con un evento de la app.

    `resultado` es el que tuvo el evento la primera vez que llegó (aplicado o conflicto), tal como
    quedó guardado: un reenvío no se vuelve a evaluar, solo lleva `duplicado`. Rechazado y
    reintentar son de eventos que no se guardaron. `motivo` explica todo lo que no es aplicado.
    """

    id: str
    servicio_id: str
    resultado: Resultado
    motivo: Motivo | None = None
    duplicado: bool = False
    capacidad_excedida: bool = False
    inicio_excedido: bool = False

    @property
    def resumen(self) -> Resultado:
        """Aplicado, duplicado, conflicto, rechazado o reintentar, en una sola palabra."""
        return Resultado.DUPLICADO if self.duplicado else self.resultado


def aplicar_evento_del_conductor(
    *,
    id,
    servicio,
    conductor,
    destino,
    secuencia,
    hora_dispositivo,
    motivo=None,
    nombre_quien=None,
    latitud=None,
    longitud=None,
    placa=None,
    vin=None,
) -> Resultado:
    """Aplica un evento de la app una sola vez y devuelve aplicado, duplicado, conflicto o
    rechazado.

    `servicio` y `conductor` pueden ser instancias o llaves primarias. Un conflicto se guarda igual
    (con resultado "conflicto" y su motivo), no cambia el servicio y abre una alerta a logística.
    Si el evento no se puede guardar por una falla (por ejemplo, la línea de cobro), la excepción
    sube y no queda nada: el celular lo reenvía.
    """
    return _aplicar_evento(
        _preparar(
            id=id,
            servicio=servicio,
            conductor=conductor,
            destino=destino,
            secuencia=secuencia,
            hora_dispositivo=hora_dispositivo,
            motivo=motivo,
            nombre_quien=nombre_quien,
            latitud=latitud,
            longitud=longitud,
            placa=placa,
            vin=vin,
        )
    ).resumen


def aplicar_lote_del_conductor(eventos: Iterable[Mapping]) -> list[tuple[str, Resultado]]:
    """Aplica un lote en el orden de la secuencia del dispositivo, no en el de llegada ni el de la
    hora del celular. Cada evento va en su propia transacción. Devuelve (id, resultado) por evento,
    en el orden en que se aplicaron. Es `sincronizar_lote_del_conductor` sin el detalle.
    """
    preparados = [_preparar(**datos) for datos in eventos]
    aplicaciones = dict(zip(map(id, preparados), _aplicar_en_orden(preparados), strict=True))
    return [(e.id, aplicaciones[id(e)].resumen) for e in ordenar(preparados)]


def sincronizar_lote_del_conductor(eventos: Iterable[Mapping]) -> list[Aplicacion]:
    """Aplica un lote de la app y devuelve, en el mismo orden en que llegó, qué pasó con cada
    evento (lo que usa la API).

    - Se aplican por secuencia del dispositivo, no por orden de llegada ni por la hora del celular.
    - Cada evento va en su propia transacción, con todos sus efectos (el cambio de estado, la
      línea de cobro al quedar Entregado, la alerta, el enlace de sus fotos): o queda todo o nada.
    - Una falla al guardar un evento no tumba el lote: ese evento responde "reintentar" (no se
      guardó; el celular lo reenvía) y los demás siguen. Los eventos posteriores del mismo servicio
      en el lote tampoco se evalúan (dependen del que falló): también responden "reintentar".
    """
    return _aplicar_en_orden([_preparar(**datos) for datos in eventos])


def registrar_evento_rechazado(*, conductor, motivo, contenido, original=None) -> None:
    """Un evento de la app que no se puede guardar (id reutilizado con otro contenido, servicio
    que no existe, datos ilegibles): queda en el registro del servidor y se avisa con la señal
    `evento_del_conductor_rechazado`, que abre la alerta a logística."""
    if not isinstance(conductor, Conductor):
        conductor = Conductor.objects.get(pk=conductor)
    motivo = Motivo(motivo)
    registro.warning(
        "Evento de la app rechazado (%s), conductor %s: %s", motivo.value, conductor.pk, contenido
    )
    evento_del_conductor_rechazado.send(
        sender=EventoEstado,
        conductor=conductor,
        motivo=motivo,
        contenido=contenido,
        original=original,
    )


def _preparar(
    *,
    id,
    servicio,
    conductor,
    destino,
    secuencia,
    hora_dispositivo,
    motivo=None,
    nombre_quien=None,
    latitud=None,
    longitud=None,
    placa=None,
    vin=None,
) -> EventoDelConductor:
    destino = Estado(destino)
    recoge = destino == Estado.RECOGIDO
    return EventoDelConductor(
        id=str(uuid.UUID(str(id))),
        servicio_id=str(_pk(servicio)),
        conductor_id=str(_pk(conductor)),
        destino=destino,
        secuencia=int(secuencia),
        hora_dispositivo=hora_dispositivo,
        motivo=motivo,
        nombre_quien=nombre_quien,
        latitud=latitud,
        longitud=longitud,
        # Normalizadas como las guarda el vehículo; en otro destino se ignoran (contrato 1.1).
        placa=normalizar_placa(placa) if recoge else "",
        vin=normalizar_vin(vin) if recoge else "",
    )


def _aplicar_en_orden(preparados: list[EventoDelConductor]) -> list[Aplicacion]:
    """Aplica por secuencia y devuelve los resultados en el orden de `preparados`."""
    aplicaciones: dict[int, Aplicacion] = {}
    detenidos: set[str] = set()  # servicios con un evento de este lote que no se pudo guardar
    for evento in ordenar(preparados):
        if evento.servicio_id in detenidos:
            aplicaciones[id(evento)] = _sin_guardar(evento, Motivo.ESPERA_EVENTO_ANTERIOR)
            continue
        try:
            aplicaciones[id(evento)] = _aplicar_evento(evento)
        # La falla de un evento no tumba los demás del lote: su transacción ya se deshizo entera,
        # queda en el registro del servidor y el celular lo reenvía.
        except Exception:  # noqa: BLE001
            registro.exception("No se pudo guardar el evento %s de la app", evento.id)
            detenidos.add(evento.servicio_id)
            aplicaciones[id(evento)] = _sin_guardar(evento, Motivo.ERROR_DEL_SERVIDOR)
    return [aplicaciones[id(evento)] for evento in preparados]


def _sin_guardar(evento: EventoDelConductor, motivo: Motivo) -> Aplicacion:
    return Aplicacion(
        id=evento.id,
        servicio_id=evento.servicio_id,
        resultado=Resultado.REINTENTAR,
        motivo=motivo,
    )


def _ya_recibido(evento_id: uuid.UUID) -> bool:
    return EventoEstado.objects.filter(pk=evento_id).exists()


def _aplicar_evento(evento: EventoDelConductor) -> Aplicacion:
    """Idempotencia ante reenvíos y ante peticiones simultáneas con el mismo id:

    1. Si el id ya está guardado, es duplicado (el caso común: el celular reenvía el lote).
    2. Se bloquea la fila del servicio y se vuelve a mirar: dos peticiones con el mismo id sobre el
       mismo servicio quedan en fila, y la segunda ve el evento que la primera ya guardó.
    3. La garantía final es la llave primaria del evento (el id del celular): si dos peticiones
       llegan a guardarlo a la vez, la base deja entrar una sola; la otra se deshace entera, sin
       evento ni cambio de estado, y responde duplicado.

    Un duplicado responde lo que quedó guardado la primera vez (no se vuelve a evaluar). Si el id
    ya guardado llega con otro contenido, no es un reenvío: se rechaza sin tocar nada.

    El evento, el cambio de estado, la línea de cobro (al quedar Entregado), la placa o el VIN
    digitados que completan el vehículo (al quedar Recogido), el enlace de las fotos que lo
    esperaban y la alerta (conflicto, capacidad excedida, inicio excedido o identificación por
    revisar) van en una sola transacción.
    """
    evento_id = uuid.UUID(evento.id)
    if _ya_recibido(evento_id):
        return _repetido(evento)
    conductor = Conductor.objects.get(pk=evento.conductor_id)
    try:
        with transaction.atomic():
            try:
                servicio = _bloquear(evento.servicio_id)
            except Servicio.DoesNotExist:
                return _rechazar(evento, Motivo.SERVICIO_DESCONOCIDO, conductor=conductor)
            recibidos = {evento.id} if _ya_recibido(evento_id) else set()
            asignado = _texto_o_nada(servicio.conductor_id)
            decision = decidir(
                servicio.como_nucleo(),
                asignado,
                evento,
                recibidos,
                es_regreso=servicio.regreso_de_id is not None,
                ida_entregada=_ida_entregada(servicio),
            )
            if decision.resultado == Resultado.DUPLICADO:
                return _repetido(evento)
            resultado, motivo = decision.resultado, decision.motivo
            capacidad_excedida, montados, por_revisar = False, [], []
            inicio_excedido, sin_finalizar = False, []
            cambio_sin_ver = None
            if resultado == Resultado.APLICADO and evento.destino == Estado.EN_CAMINO:
                try:
                    _verificar_inicio(servicio)
                except InicioExcedido as excedido:
                    # El conductor ya salió por el vehículo: el hecho físico manda. La app lo
                    # bloquea antes; esto solo pasa con un celular desactualizado.
                    inicio_excedido = True
                    sin_finalizar = excedido.sin_finalizar
            if resultado == Resultado.APLICADO and evento.destino == Estado.RECOGIDO:
                try:
                    _exigir_identificacion_al_recoger(servicio, evento)
                except IdentificacionIncompleta:
                    resultado, motivo = Resultado.CONFLICTO, Motivo.IDENTIFICACION_INCOMPLETA
                else:
                    cambio_sin_ver = _cambio_sin_ver(servicio)
                    try:
                        _verificar_capacidad(servicio)
                    except CapacidadExcedida as excedida:
                        # El vehículo ya está montado: el hecho físico manda. La app lo bloquea
                        # antes; esto solo pasa con un celular desactualizado.
                        capacidad_excedida = True
                        montados = excedida.pendientes_de_entregar
            guardado = EventoEstado.objects.create(
                id=evento_id,
                servicio=servicio,
                destino=evento.destino.value,
                origen=OrigenEvento.APP,
                conductor=conductor,
                secuencia=evento.secuencia,
                hora_dispositivo=evento.hora_dispositivo,
                latitud=evento.latitud,
                longitud=evento.longitud,
                motivo=(evento.motivo or "").strip(),
                nombre_quien=(evento.nombre_quien or "").strip(),
                placa_digitada=evento.placa,
                vin_digitado=evento.vin,
                resultado=ResultadoEvento(resultado.value),
                motivo_conflicto=motivo.value if motivo else "",
                capacidad_excedida=capacidad_excedida,
                inicio_excedido=inicio_excedido,
            )
            if resultado == Resultado.APLICADO:
                _cambiar(servicio, decision.servicio)
                # Lo que digitó quien no vio el cambio es del vehículo anterior: no se le pone al
                # nuevo (queda en el evento y en la alerta).
                if evento.destino == Estado.RECOGIDO and cambio_sin_ver is None:
                    por_revisar = _completar_vehiculo(servicio, evento)
            _enlazar_evidencias_en_espera(guardado)
            evento_del_conductor_guardado.send(
                sender=EventoEstado,
                evento=guardado,
                montados=montados,
                sin_finalizar=sin_finalizar,
                identificacion_por_revisar=por_revisar,
                cambio_sin_ver=cambio_sin_ver,
            )
    except IntegrityError:
        # Otra petición guardó el mismo id mientras esta trabajaba: esta transacción ya se
        # deshizo completa (ni evento ni cambio de estado). Se confirma en la base que el evento
        # existe; si el error fue otro, no se esconde.
        if EventoEstado.objects.filter(pk=evento_id).exists():
            return _repetido(evento)
        raise
    return Aplicacion(
        id=evento.id,
        servicio_id=evento.servicio_id,
        resultado=resultado,
        motivo=motivo,
        capacidad_excedida=capacidad_excedida,
        inicio_excedido=inicio_excedido,
    )


def _ida_entregada(servicio: Servicio) -> bool:
    """¿La ida de este regreso ya está entregada? En una ida (sin enlace) no aplica: True."""
    if servicio.regreso_de_id is None:
        return True
    return Servicio.objects.filter(
        pk=servicio.regreso_de_id, estado=Estado.ENTREGADO.value
    ).exists()


def _cambio_sin_ver(servicio: Servicio) -> CambioVehiculo | None:
    """El último cambio de vehículo del servicio, si su conductor no lo había visto al marcar
    Recogido (sin señal, su celular mostraba el anterior): puede haber montado el que no era."""
    if servicio.visto_por_conductor_en is not None:
        return None
    return servicio.cambios_de_vehiculo.select_related("anterior", "nuevo").last()


def _repetido(evento: EventoDelConductor) -> Aplicacion:
    """El id ya está guardado. Si es el mismo toque (`nucleo.sincronizacion.es_reenvio`), es un
    duplicado y se responde lo que quedó guardado la primera vez; si trae otro contenido, se
    rechaza: ni se aplica ni pisa al guardado."""
    guardado = EventoEstado.objects.get(pk=uuid.UUID(evento.id))
    if not es_reenvio(_como_nucleo(guardado), evento):
        return _rechazar(evento, Motivo.ID_REUTILIZADO, original=guardado)
    return Aplicacion(
        id=evento.id,
        servicio_id=evento.servicio_id,
        resultado=Resultado(guardado.resultado),
        motivo=Motivo(guardado.motivo_conflicto) if guardado.motivo_conflicto else None,
        duplicado=True,
        capacidad_excedida=guardado.capacidad_excedida,
        inicio_excedido=guardado.inicio_excedido,
    )


def _como_nucleo(guardado: EventoEstado) -> Evento:
    return Evento(
        id=str(guardado.pk),
        servicio_id=str(guardado.servicio_id),
        conductor_id=_texto_o_nada(guardado.conductor_id),
        destino=Estado(guardado.destino),
        secuencia=guardado.secuencia,
        hora_dispositivo=guardado.hora_dispositivo,
        motivo=guardado.motivo,
    )


def _rechazar(evento: EventoDelConductor, motivo: Motivo, *, conductor=None, original=None):
    registrar_evento_rechazado(
        conductor=conductor or evento.conductor_id,
        motivo=motivo,
        contenido={
            "id": evento.id,
            "servicio_id": evento.servicio_id,
            "destino": evento.destino.value,
            "secuencia": evento.secuencia,
            "hora_dispositivo": str(evento.hora_dispositivo),
            "motivo": evento.motivo,
            "nombre_quien": evento.nombre_quien,
            "placa": evento.placa,
            "vin": evento.vin,
        },
        original=original,
    )
    return Aplicacion(
        id=evento.id, servicio_id=evento.servicio_id, resultado=Resultado.RECHAZADO, motivo=motivo
    )


def _enlazar_evidencias_en_espera(evento: EventoEstado) -> None:
    """Las fotos que subieron antes que su evento quedan enlazadas a él en cuanto llega, si les
    corresponde (`nucleo.evidencia.se_enlaza`). Va en la transacción del evento, con la fila del
    servicio bloqueada: la subida de la foto bloquea la misma fila, así que no se cruzan."""
    en_espera = Evidencia.objects.filter(evento_esperado=evento.pk, evento__isnull=True)
    for evidencia in en_espera:
        if se_enlaza(
            evidencia.como_nucleo(),
            servicio_del_evento=str(evento.servicio_id),
            conductor_del_evento=_texto_o_nada(evento.conductor_id),
            destino=Estado(evento.destino),
        ):
            evidencia.evento = evento
            evidencia.save(update_fields=["evento"])


# --- Apoyo -------------------------------------------------------------------------------------


def _pk(objeto):
    return getattr(objeto, "pk", objeto)


def _texto_o_nada(llave) -> str | None:
    return None if llave is None else str(llave)


def _bloquear(servicio) -> Servicio:
    """La fila del servicio, bloqueada hasta el fin de la transacción (solo esa fila)."""
    return (
        Servicio.objects.select_for_update(of=("self",))
        .select_related("solicitud", "vehiculo")
        .get(pk=_pk(servicio))
    )


def _refrescar(servicio):
    """Quien llamó con una instancia la ve ya con el estado nuevo."""
    if isinstance(servicio, Servicio):
        servicio.refresh_from_db()


def _exigir_solicitud_asignable(servicio):
    # Se lee de nuevo, ya con la fila del servicio bloqueada: si otra petición cerró la solicitud
    # como no concretada mientras se esperaba el bloqueo, aquí se ve (cerrarla bloquea también
    # las filas de sus servicios).
    registro = (
        Solicitud.objects.filter(pk=servicio.solicitud_id)
        .values_list("estado_registro", flat=True)
        .get()
    )
    if registro == EstadoRegistro.BORRADOR:
        raise SolicitudNoAsignable(
            "La solicitud es un borrador: complete los datos obligatorios antes de asignar."
        )
    if registro == EstadoRegistro.NO_CONCRETADA:
        raise SolicitudNoAsignable("La solicitud no se concretó: sus servicios no se asignan.")


def _exigir_identificacion(servicio):
    vehiculo = servicio.vehiculo
    validar_identificacion(
        vehiculo.placa, vehiculo.vin, servicio.solicitud.tipo, vehiculo.numero_bodega
    )


def _exigir_identificacion_al_recoger(servicio, evento: EventoDelConductor):
    """Recogido de la app: cuenta también la placa o el VIN que el conductor digitó. El número de
    bodega lo escribe la oficina; el conductor no lo digita."""
    vehiculo = servicio.vehiculo
    validar_identificacion_al_recoger(
        vehiculo.placa,
        vehiculo.vin,
        evento.placa,
        evento.vin,
        servicio.solicitud.tipo,
        vehiculo.numero_bodega,
    )


# La restricción de unicidad de la base que protege cada dato del vehículo.
_UNICIDAD = {
    CampoIdentificacion.PLACA: "vehiculo_placa_unica",
    CampoIdentificacion.VIN: "vehiculo_vin_unico",
}


def _completar_vehiculo(servicio: Servicio, evento: EventoDelConductor) -> list[DatoPorRevisar]:
    """Guarda en el vehículo la placa o el VIN que el conductor digitó y que le faltaban
    (`nucleo.identificacion.completar_identificacion`). Devuelve lo que logística debe revisar.

    Corre dentro de la transacción del evento, que nunca se tumba por esto:
    - La fila del vehículo se bloquea antes de leerla: se compara con lo que tiene ahora (si el
      panel le puso una placa mientras tanto, no se pisa: queda por revisar como distinta).
    - Si otro vehículo ya tiene ese dato (placa y VIN son únicos), no se guarda y queda por
      revisar. Se mira antes de guardar y, además, cada dato se guarda en su propio punto de
      restauración (savepoint): si otro evento simultáneo acaba de guardar el mismo dato en otro
      vehículo, la restricción de la base lo rechaza, se deshace solo ese cambio y el evento sigue.
    """
    if not (evento.placa or evento.vin):
        return []
    vehiculo_id = servicio.vehiculo_id
    vehiculo = Vehiculo.objects.select_for_update().get(pk=vehiculo_id)
    complemento = completar_identificacion(vehiculo.placa, vehiculo.vin, evento.placa, evento.vin)
    por_revisar = list(complemento.por_revisar)
    for campo in complemento.nuevos:
        dato = getattr(complemento, campo.value)
        otro = _vehiculo_con(campo, dato, excepto=vehiculo_id)
        if otro is None:
            try:
                with transaction.atomic():
                    Vehiculo.objects.filter(pk=vehiculo_id).update(**{campo.value: dato})
                continue
            except IntegrityError as error:
                if _restriccion(error) != _UNICIDAD[campo]:
                    raise
            otro = _vehiculo_con(campo, dato, excepto=vehiculo_id)
        por_revisar.append(
            DatoPorRevisar(
                campo, dato, Revision.DE_OTRO_VEHICULO, existente=str(otro or "otro vehículo")
            )
        )
    # Quien sigue en la transacción (la alerta) ve el vehículo como quedó.
    servicio.vehiculo.refresh_from_db(fields=["placa", "vin"])
    return por_revisar


def _vehiculo_con(campo: CampoIdentificacion, dato: str, *, excepto) -> Vehiculo | None:
    return Vehiculo.objects.filter(**{campo.value: dato}).exclude(pk=excepto).first()


def _restriccion(error: IntegrityError) -> str | None:
    """El nombre de la restricción de PostgreSQL que rechazó la escritura."""
    diagnostico = getattr(error.__cause__, "diag", None)
    return getattr(diagnostico, "constraint_name", None)


def _grua_vigente_o_error(conductor) -> Grua:
    grua = grua_vigente(conductor)
    if grua is None:
        nombre = conductor if isinstance(conductor, Conductor) else f"El conductor {conductor}"
        raise SinGruaVigente(
            f"{nombre} no tiene una grúa asignada en este momento. Asígnele una grúa en Flota "
            "antes de asignarle servicios."
        )
    return grua


def _pasar_al_conductor(servicio: Servicio, conductor):
    """Conductor, grúa vigente y puesto al final de la ronda, con la fila del conductor bloqueada
    (dos asignaciones simultáneas al mismo conductor toman puestos distintos)."""
    conductor = Conductor.objects.select_for_update().get(pk=_pk(conductor))
    grua = _grua_vigente_o_error(conductor)
    motivos = motivos_de_bloqueo(conductor, grua)
    if motivos:
        raise ConductorBloqueado(f"{conductor} no puede recibir servicios: {' '.join(motivos)}")
    servicio.conductor = conductor
    servicio.grua = grua
    servicio.visto_por_conductor_en = None  # el nuevo conductor todavía no lo ha visto
    servicio.orden_ronda = siguiente_orden(
        _ronda(conductor.pk).exclude(pk=servicio.pk).values_list("orden_ronda", flat=True)
    )


def _ronda(conductor_id):
    return Servicio.objects.filter(conductor_id=conductor_id, estado__in=VALORES_EN_RONDA).order_by(
        F("orden_ronda").asc(nulls_last=True), "pk"
    )


def _numerar(ronda: list[int]):
    """Fija los puestos 1, 2, 3... Primero se vacían, para no chocar con la restricción de puesto
    único mientras se renumera."""
    Servicio.objects.filter(pk__in=ronda).update(orden_ronda=None)
    for pk, puesto in numerar(ronda).items():
        Servicio.objects.filter(pk=pk).update(orden_ronda=puesto)


def _verificar_capacidad(servicio):
    """Antes de marcar Recogido: la grúa del servicio no lleva ya tantos vehículos como puestos.

    Se bloquea la grúa para que dos recogidas simultáneas en la misma grúa se cuenten una tras otra.
    """
    grua = Grua.objects.select_for_update().get(pk=servicio.grua_id)
    # Un servicio terminado nunca está a bordo; entre los demás, decide nucleo.estados.a_bordo.
    activos = (
        Servicio.objects.filter(grua=grua)
        .exclude(pk=servicio.pk)
        .exclude(estado__in=[estado.value for estado in TERMINALES])
        .select_related("vehiculo")
        .order_by("pk")
    )
    montados = [str(otro) for otro in activos if a_bordo(otro.como_nucleo())]
    verificar_recogida(grua.capacidad, montados)


def _verificar_inicio(servicio):
    """Antes de marcar En camino: el conductor del servicio no tiene ya tantos servicios iniciados
    sin finalizar (`nucleo.estados.en_curso`) como puestos tiene la grúa de este servicio. Se
    cuentan sus otros servicios, en cualquier grúa.

    Se bloquea el conductor (la regla es suya): dos En camino simultáneos del mismo conductor se
    cuentan uno tras otro aunque sean de grúas distintas. Después la grúa, como al recoger.
    """
    Conductor.objects.select_for_update().get(pk=servicio.conductor_id)
    grua = Grua.objects.select_for_update().get(pk=servicio.grua_id)
    activos = _ronda(servicio.conductor_id).exclude(pk=servicio.pk).select_related("vehiculo")
    iniciados = [
        f"{otro.vehiculo.identificacion} ({ETIQUETAS_ESTADO[Estado(otro.estado)]})"
        for otro in activos
        if en_curso(otro.como_nucleo())
    ]
    verificar_inicio(grua.capacidad, iniciados)


def _cambiar(servicio: Servicio, nuevo: ServicioNucleo, *, actor=None):
    """El punto único donde se guarda un cambio de estado (panel y app).

    Al quedar Entregado avisa con `servicio_entregado` dentro de la misma transacción: si un
    receptor falla (por ejemplo, la creación de la línea de cobro), todo se deshace.
    """
    queda_entregado = nuevo.estado == Estado.ENTREGADO and servicio.estado != Estado.ENTREGADO
    servicio.estado = nuevo.estado.value
    servicio.estado_previo = nuevo.estado_previo.value if nuevo.estado_previo else ""
    if nuevo.estado == Estado.PENDIENTE_ASIGNAR:
        servicio.conductor = None
        servicio.grua = None
        servicio.orden_ronda = None  # vuelve a la cola: deja la ronda
        servicio.visto_por_conductor_en = None
    servicio._guardar_cambio_operativo()
    if queda_entregado:
        servicio_entregado.send(sender=Servicio, servicio=servicio, actor=actor)


def _guardar_desde_el_panel(
    servicio: Servicio, nuevo: ServicioNucleo, *, actor, motivo=None, nombre_quien=None
) -> EventoEstado:
    _cambiar(servicio, nuevo, actor=actor)
    return EventoEstado.objects.create(
        servicio=servicio,
        destino=nuevo.estado.value,
        origen=OrigenEvento.PANEL,
        actor=actor,
        conductor_id=servicio.conductor_id,
        motivo=(motivo or "").strip(),
        nombre_quien=(nombre_quien or "").strip(),
        resultado=ResultadoEvento.APLICADO,
    )
