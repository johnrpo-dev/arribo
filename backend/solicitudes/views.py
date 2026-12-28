"""Pantallas de solicitudes. Los roles (logística y administrador) los aplica `requiere_rol`:
la sección `nueva_solicitud` en `panel/urls.py` y las rutas de `solicitudes/urls.py`.
"""
from django.contrib import messages
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from clientes.models import cliente_con_documento
from configuracion.models import MomentoPlacaVin, configuracion_vigente
from configuracion.operaciones import puede_ver_valores
from nucleo.cambio_vehiculo import CambioDeVehiculoNoPermitido, puede_cambiar_vehiculo
from nucleo.cobro import formato_pesos
from nucleo.estados import (
    REASIGNABLE_DESDE,
    TERMINALES,
    Estado,
    Resolucion,
    TransicionInvalida,
)
from nucleo.identificacion import (
    MIN_DIGITOS_DOCUMENTO,
    DocumentoInvalido,
    IdentificacionIncompleta,
    TelefonoInvalido,
    normalizar_documento,
    normalizar_telefono,
)
from nucleo.registro import CierreNoPermitido, Faltante, describir_faltantes
from nucleo.ronda import MovimientoInvalido
from panel.roles import tiene_rol
from panel.secciones import SECCIONES

from . import consultas, fotos, operaciones
from .cambio_vehiculo import advertencias
from .cambio_vehiculo import cambiar_vehiculo as cambiar_en_operaciones
from .disponibilidad import disponibilidad_de_conductores
from .formularios import (
    CAMPOS_BUSQUEDA,
    CLIENTE_NUEVO,
    FormularioAsignacion,
    FormularioCambioVehiculo,
    FormularioCancelacion,
    FormularioNoConcretada,
    FormularioSolicitud,
    FormularioVehiculos,
    candidatos_a_pagador,
    candidatos_a_solicitante,
    fila_vehiculo,
    inicial_de,
    inicial_vehiculos,
)
from .models import (
    VALORES_EN_RONDA,
    CambioVehiculo,
    EstadoRegistro,
    Evidencia,
    Servicio,
    Solicitud,
)
from .operaciones import SolicitudNoAsignable
from .registro import (
    DocumentoEnConflicto,
    SolicitudNoEditable,
    abrir_borrador,
    cerrar_no_concretada,
    completar_borrador,
    duplicados_activos,
    faltantes_de,
    faltantes_de_datos,
    historial_reciente,
    puede_cerrarse_no_concretada,
    registrar_solicitud,
    servicios_de_ida,
)

ROLES_COBROS = next(s for s in SECCIONES if s.clave == "cobros").roles

CAMPO_CONFIRMACION = "duplicados_confirmados"


def lista(request):
    """Lista de solicitudes con filtros (Activas por defecto), búsqueda y páginas. Una búsqueda sin
    filtro elegido (la del tablero) busca en todas."""
    texto = request.GET.get("q", "").strip()
    por_defecto = "todas" if texto else consultas.FILTRO_POR_DEFECTO
    filtro = request.GET.get("filtro") or por_defecto
    if filtro not in consultas.FILTROS:
        filtro = por_defecto
    pagina = Paginator(consultas.lista(filtro, texto), consultas.POR_PAGINA).get_page(
        request.GET.get("pagina")
    )
    return render(
        request,
        "solicitudes/lista.html",
        {
            "filtros": consultas.FILTROS,
            "filtro": filtro,
            "nombre_filtro": consultas.FILTROS[filtro],
            "texto": texto,
            "pagina": pagina,
            "filas": consultas.filas(pagina),
        },
    )


def nueva(request):
    """Formulario único de registro. "Guardar" la deja abierta si está completa; si no, borrador."""
    return _formulario(request, None)


def completar(request, pk):
    """El mismo formulario sobre un borrador. Una solicitud que ya no es borrador no se edita."""
    solicitud = get_object_or_404(_con_relaciones(), pk=pk)
    if solicitud.estado_registro != EstadoRegistro.BORRADOR:
        messages.info(request, f"La solicitud {pk} ya no es un borrador: no se edita aquí.")
        return redirect("detalle_solicitud", pk=pk)
    return _formulario(request, solicitud)


def _formulario(request, solicitud):
    servicios = []
    if solicitud is not None:
        servicios = list(servicios_de_ida(solicitud).select_related("vehiculo"))
    permitidos = {s.pk for s in servicios}
    if request.method == "POST":
        formulario = FormularioSolicitud(request.POST, solicitud=solicitud)
        vehiculos = FormularioVehiculos(request.POST, servicios=permitidos)
    else:
        formulario = FormularioSolicitud(
            initial=inicial_de(solicitud) if solicitud else None, solicitud=solicitud
        )
        vehiculos = FormularioVehiculos(initial=inicial_vehiculos(servicios), servicios=permitidos)

    duplicados = []
    validos = [formulario.is_valid(), vehiculos.is_valid()]  # los dos, para marcar todo error
    if request.method == "POST" and all(validos):
        datos = formulario.datos_registro(vehiculos.datos())
        duplicados = duplicados_activos(
            datos.vehiculos, excluir_solicitud=solicitud.pk if solicitud else None
        )
        if not duplicados or request.POST.get(CAMPO_CONFIRMACION) == _firma(duplicados):
            faltantes = faltantes_de_datos(datos)
            if faltantes and request.POST.get("accion") != ACCION_BORRADOR:
                # No se guarda en silencio como borrador: se dice qué falta junto a su campo y
                # se ofrece guardarla como borrador a propósito.
                _marcar_faltantes(formulario, faltantes)
            else:
                guardada = _guardar(request, formulario, solicitud, datos)
                if guardada is not None:
                    return redirect("detalle_solicitud", pk=guardada.pk)

    contexto = {
        "formulario": formulario,
        "vehiculos": vehiculos,
        "solicitud": solicitud,
        "duplicados": duplicados,
        "firma_duplicados": _firma(duplicados),
        "momento_placa_vin": _momento_placa_vin(),
        "faltan": getattr(formulario, "faltan", ""),
    }
    for para, campos in CAMPOS_BUSQUEDA.items():
        valores = {campo: formulario[campo].value() or "" for campo in campos}
        contexto[para] = _busqueda(valores, para, solicitud)
    return render(request, "solicitudes/nueva.html", contexto)


ACCION_BORRADOR = "borrador"
CAMPO_DE_FALTANTE = {
    Faltante.SOLICITANTE: "telefono",
    Faltante.DOCUMENTO: "documento",
    Faltante.DOCUMENTO_PAGADOR: "pagador_documento",
    Faltante.TIPO: "tipo",
    Faltante.ORIGEN: "origen",
    Faltante.DESTINO: "destino",
    Faltante.RESPUESTA_REGRESO: "tiene_regreso",
}


def _marcar_faltantes(formulario, faltantes):
    """Error junto a cada campo que falta; lo que no es un campo (vehículos, referencias) va en el
    aviso de arriba del botón."""
    for faltante in faltantes:
        campo = CAMPO_DE_FALTANTE.get(faltante)
        if campo:
            formulario.add_error(campo, f"Falta {faltante.etiqueta} para poder asignarla.")
    formulario.faltan = describir_faltantes(faltantes)


def _guardar(request, formulario, solicitud, datos):
    """Registra o completa; devuelve la solicitud guardada o None si no se guardó. Queda abierta si
    no le falta nada; si falta algo, en borrador."""
    try:
        if solicitud is None:
            guardada, faltantes = registrar_solicitud(datos, usuario=request.user)
        else:
            guardada, faltantes = completar_borrador(solicitud, datos, usuario=request.user)
    except (SolicitudNoEditable, DocumentoEnConflicto) as error:
        formulario.add_error(None, f"No se guardó: {error}")
        return None
    except IntegrityError:
        # Otra persona guardó la misma cédula o NIT, o el mismo vehículo, mientras tanto; no quedó nada.
        formulario.add_error(
            None, "No se guardó: otra persona registró el mismo dato al tiempo. Intente de nuevo."
        )
        return None
    _avisar_guardado(request, guardada, faltantes)
    return guardada


def fila_nueva_vehiculo(request):
    """Fragmento HTMX: una fila de vehículo vacía, el total de filas y el botón actualizados."""
    try:
        indice = max(0, int(request.GET.get("indice", "0")))
    except ValueError:
        indice = 0
    return render(
        request,
        "solicitudes/parcial_fila_vehiculo.html",
        {"fila": fila_vehiculo(indice), "numero": indice + 1, "siguiente": indice + 1},
    )


def buscar_cliente(request):
    """Fragmento HTMX: el cliente de la cédula o NIT digitada, con su historial reciente; si no
    existe y es quien llama, los que tienen ese teléfono para elegir y los campos para crearlo."""
    para = "pagador" if request.GET.get("para") == "pagador" else "solicitante"
    valores = {campo: request.GET.get(campo, "") for campo in CAMPOS_BUSQUEDA[para]}
    borrador = request.GET.get("borrador", "")
    solicitud = _con_relaciones().filter(pk=borrador).first() if borrador.isdecimal() else None
    return render(
        request,
        "solicitudes/parcial_cliente.html",
        {
            "formulario": FormularioSolicitud(initial=valores),
            "busqueda": _busqueda(valores, para, solicitud),
        },
    )


def detalle(request, pk, formulario_cierre=None, formulario_cancelacion=None):
    """Datos de la solicitud, estado derivado y servicios. Un borrador se completa desde aquí; una
    solicitud que nunca se asignó se puede cerrar como no concretada; en una abierta se asigna y
    se reasigna cada servicio y se ordena la ronda de sus conductores."""
    solicitud = get_object_or_404(_con_relaciones(), pk=pk)
    # Por número: el orden de ronda (orden por defecto del modelo) es de cada conductor, no de la
    # solicitud.
    servicios = list(
        solicitud.servicios.select_related("vehiculo", "conductor", "grua", "regreso_de")
        .prefetch_related("lineas_cobro")
        .order_by("pk")
    )
    fotos_de_la_solicitud = fotos.fotos_de(servicios)
    ve_cobros = _anotar_cobro(request.user, servicios)
    faltantes = []
    if solicitud.estado_registro == EstadoRegistro.BORRADOR:
        faltantes = faltantes_de(solicitud)
    contexto = {
        "solicitud": solicitud,
        "servicios": servicios,
        "faltantes": describir_faltantes(faltantes),
        "puede_cerrar": puede_cerrarse_no_concretada(solicitud),
        "formulario_cierre": formulario_cierre or FormularioNoConcretada(),
        "fotos": fotos_de_la_solicitud,
        "hay_fotos": any(g.fotos or g.sin_foto for g in fotos_de_la_solicitud),
        "ve_cobros": ve_cobros,
        "cambios_de_vehiculo": CambioVehiculo.objects.filter(
            servicio__solicitud=solicitud
        ).select_related("anterior", "nuevo", "actor"),
    }
    if solicitud.estado_registro == EstadoRegistro.ABIERTA:
        for servicio in servicios:
            servicio.puede_cambiar_vehiculo = _puede_cambiar_vehiculo(servicio)
        contexto.update(_contexto_asignacion(servicios))
        contexto["novedades"] = _novedades(servicios)
        cancelables = _cancelables(servicios)
        if cancelables:
            contexto["formulario_cancelacion"] = formulario_cancelacion or FormularioCancelacion(
                servicios=cancelables
            )
    return render(request, "solicitudes/detalle.html", contexto)


def _puede_cambiar_vehiculo(servicio) -> bool:
    return puede_cambiar_vehiculo(
        servicio.como_nucleo(), es_regreso=servicio.regreso_de_id is not None
    )


def _novedades(servicios) -> list[dict]:
    """Los servicios con novedad abierta, con lo que reportó el conductor y si se puede pasar a
    otro (no, si el vehículo ya está montado)."""
    eventos = consultas.novedades_de(servicios)
    return [
        {
            "servicio": s,
            "evento": eventos.get(s.pk),
            "montado": s.estado_previo == Estado.RECOGIDO,
            "previo": Estado(s.estado_previo).name.replace("_", " ").capitalize(),
        }
        for s in servicios
        if s.estado == Estado.NOVEDAD
    ]


def _cancelables(servicios) -> list[Servicio]:
    return [s for s in servicios if Estado(s.estado) not in TERMINALES]


def _anotar_cobro(usuario, servicios) -> bool:
    """Pone en cada servicio su línea de cobro (`cobro`) y el valor que el usuario puede ver
    (`cobro_valor`, None si no lo ve). Devuelve si el usuario puede abrir la sección Cobros."""
    ve_valores = puede_ver_valores(usuario)
    for servicio in servicios:
        # Por la relación inversa (precargada en `detalle`): solicitudes no importa cobros.
        servicio.cobro = next(
            (linea for linea in servicio.lineas_cobro.all() if linea.posicion == 1), None
        )
        servicio.cobro_valor = (
            formato_pesos(servicio.cobro.valor) if servicio.cobro and ve_valores else None
        )
    return tiene_rol(usuario, ROLES_COBROS)


def foto_evidencia(request, pk, evidencia_id):
    """Una foto de evidencia de la solicitud `pk`. No hay URL pública de MEDIA: solo se ve con
    sesión y rol, y solo desde la solicitud a la que pertenece."""
    evidencia = get_object_or_404(Evidencia, pk=evidencia_id, servicio__solicitud_id=pk)
    try:
        abierto = evidencia.archivo.open("rb")
    except FileNotFoundError as error:
        raise Http404("La foto no está en el servidor.") from error
    respuesta = FileResponse(abierto, content_type="image/jpeg")
    respuesta["Cache-Control"] = "private, max-age=3600"
    return respuesta


def _contexto_asignacion(servicios):
    """Formularios de asignar (pendientes) y reasignar (antes de recoger), la lista de conductores
    con su disponibilidad y la ronda de cada conductor de esta solicitud."""
    disponibilidades = disponibilidad_de_conductores()
    asignaciones = []
    for servicio in servicios:
        estado = Estado(servicio.estado)
        if estado == Estado.PENDIENTE_ASIGNAR or estado in REASIGNABLE_DESDE:
            asignaciones.append(
                {
                    "servicio": servicio,
                    "reasignar": estado != Estado.PENDIENTE_ASIGNAR,
                    "formulario": FormularioAsignacion(
                        prefix=f"s{servicio.pk}",
                        disponibilidades=disponibilidades,
                        excluir=servicio.conductor_id,
                    ),
                }
            )
    conductores = {}
    for servicio in servicios:
        if servicio.conductor_id and servicio.estado in VALORES_EN_RONDA:
            conductores.setdefault(servicio.conductor_id, servicio.conductor)
    rondas = []
    for conductor in sorted(conductores.values(), key=lambda c: c.nombre):
        ronda = operaciones.ronda_de(conductor)
        rondas.append({"conductor": conductor, "servicios": ronda, "total": len(ronda)})
    return {
        "asignaciones": asignaciones,
        "disponibilidades": disponibilidades,
        "rondas": rondas,
    }


def _volver_tras_asignar(request, pk):
    """Desde el tablero se vuelve al tablero; desde la solicitud, a la solicitud."""
    if request.POST.get("volver") == "tablero":
        return redirect("inicio")
    return redirect("detalle_solicitud", pk=pk)


@require_POST
def asignar_servicio(request, pk, servicio_pk):
    """Asigna un servicio pendiente o reasigna uno ya asignado; las reglas son de las operaciones.
    Con HTMX, la respuesta (tras la redirección) reemplaza el contenido sin recargar la página."""
    servicio = get_object_or_404(
        Servicio.objects.select_related("vehiculo"), pk=servicio_pk, solicitud_id=pk
    )
    reasignando = servicio.estado != Estado.PENDIENTE_ASIGNAR
    formulario = FormularioAsignacion(
        request.POST,
        prefix=f"s{servicio.pk}",
        disponibilidades=disponibilidad_de_conductores(),
        excluir=servicio.conductor_id,
    )
    nombre = f"el servicio N.º {servicio.pk} ({servicio.vehiculo})"
    if not formulario.is_valid():
        errores = [e for lista in formulario.errors.values() for e in lista]
        messages.error(request, f"No se asignó {nombre}: {' '.join(errores)}")
        return _volver_tras_asignar(request, pk)
    operacion = operaciones.reasignar if reasignando else operaciones.asignar
    try:
        operacion(
            servicio,
            formulario.cleaned_data["conductor"],
            actor=request.user,
            motivo=formulario.cleaned_data["motivo"],
        )
    except IdentificacionIncompleta as error:
        messages.error(
            request,
            f"No se asignó {nombre}: {error} La configuración exige placa o VIN al asignar.",
        )
    except (
        SolicitudNoAsignable,
        operaciones.ConductorBloqueado,
        operaciones.MismoConductor,
    ) as error:
        messages.error(request, f"No se asignó {nombre}: {error}")
    except TransicionInvalida:
        accion = "reasignar" if reasignando else "asignar"
        messages.error(
            request,
            f"No se pudo {accion} {nombre}: su estado cambió mientras tanto (otra persona lo "
            "asignó o el conductor avanzó). Revise la tabla de servicios.",
        )
    else:
        accion = "reasignado" if reasignando else "asignado"
        messages.success(
            request, f"Servicio N.º {servicio.pk} {accion} a {servicio.conductor}."
        )
    return _volver_tras_asignar(request, pk)


@require_POST
def mover_en_ronda(request, pk, servicio_pk):
    """Sube o baja un servicio en la ronda de su conductor (puede ser de otra solicitud) y vuelve
    al detalle de la solicitud `pk`."""
    servicio = get_object_or_404(Servicio.objects.select_related("conductor"), pk=servicio_pk)
    try:
        operaciones.mover_en_ronda(servicio, request.POST.get("direccion", ""))
    except ValueError as error:  # MovimientoInvalido o dirección desconocida
        texto = str(error) if isinstance(error, MovimientoInvalido) else "Dirección desconocida."
        messages.error(request, f"No se movió el servicio N.º {servicio.pk}: {texto}")
    else:
        messages.success(request, f"Ronda de {servicio.conductor} actualizada.")
    return redirect("detalle_solicitud", pk=pk)


RESOLUCIONES_CON_BOTON = {
    Resolucion.REANUDAR.value: "Novedad resuelta: el servicio N.º {} sigue con {}.",
    Resolucion.REASIGNAR.value: "El servicio N.º {} quedó por asignar: elija el nuevo conductor.",
}


@require_POST
def resolver_novedad(request, pk, servicio_pk):
    """Sale de una novedad: el servicio sigue donde iba o vuelve a quedar por asignar. Cancelarlo
    pide motivo y va por `cancelar_servicio`."""
    servicio = get_object_or_404(Servicio, pk=servicio_pk, solicitud_id=pk)
    resolucion = request.POST.get("resolucion", "")
    if resolucion not in RESOLUCIONES_CON_BOTON:
        messages.error(request, "Elija cómo se resuelve la novedad.")
        return redirect("detalle_solicitud", pk=pk)
    try:
        operaciones.resolver_novedad(servicio, resolucion, actor=request.user)
    except TransicionInvalida as error:
        messages.error(request, f"No se resolvió la novedad del servicio N.º {servicio_pk}: {error}.")
    else:
        texto = RESOLUCIONES_CON_BOTON[resolucion]
        messages.success(request, texto.format(servicio.pk, servicio.conductor))
    return redirect("detalle_solicitud", pk=pk)


def cambiar_vehiculo(request, pk, servicio_pk):
    """El vehículo pedido no estaba listo: sale otro en el mismo servicio. Las reglas son de
    `cambio_vehiculo.cambiar_vehiculo`; lo que conviene revisar se advierte una vez."""
    servicio = get_object_or_404(
        Servicio.objects.select_related("vehiculo", "conductor", "solicitud"),
        pk=servicio_pk,
        solicitud_id=pk,
    )
    solicitud = servicio.solicitud
    if solicitud.estado_registro != EstadoRegistro.ABIERTA or not _puede_cambiar_vehiculo(servicio):
        messages.error(
            request,
            f"El vehículo del servicio N.º {servicio.pk} ya no se puede cambiar: solo se cambia "
            "antes de Recogido y, si tiene regreso, desde la ida.",
        )
        return redirect("detalle_solicitud", pk=pk)
    duplicados = []
    if request.method == "POST":
        formulario = FormularioCambioVehiculo(request.POST)
        if formulario.is_valid():
            datos = formulario.datos()
            duplicados = advertencias(servicio, datos)
            if not duplicados or request.POST.get(CAMPO_CONFIRMACION) == _firma(duplicados):
                duplicados = []
                cambio = _cambiar_vehiculo(request, formulario, servicio, datos)
                if cambio is not None:
                    return redirect("detalle_solicitud", pk=pk)
    else:
        formulario = FormularioCambioVehiculo(
            initial={
                "vehiculo_visto": servicio.vehiculo_id,
                "referencia_externa": servicio.referencia_externa,
            }
        )
    contexto = {
        "solicitud": solicitud,
        "servicio": servicio,
        "formulario": formulario,
        "duplicados": duplicados,
        "firma_duplicados": _firma(duplicados),
        "tiene_regreso": Servicio.objects.filter(regreso_de=servicio)
        .exclude(estado__in=[estado.value for estado in TERMINALES])
        .exists(),
    }
    return render(request, "solicitudes/cambiar_vehiculo.html", contexto)


def _cambiar_vehiculo(request, formulario, servicio, datos):
    """Guarda el cambio y avisa; si no se puede, deja el porqué en el formulario y devuelve None."""
    try:
        cambio = cambiar_en_operaciones(
            servicio,
            datos,
            actor=request.user,
            motivo=formulario.cleaned_data["motivo"],
            anterior=formulario.cleaned_data["anterior"],
            vehiculo_visto=formulario.cleaned_data["vehiculo_visto"],
        )
    except IdentificacionIncompleta as error:
        formulario.add_error("placa", str(error))
        return None
    except CambioDeVehiculoNoPermitido as error:
        formulario.add_error(None, f"No se cambió: {error}")
        return None
    except IntegrityError:
        formulario.add_error(
            None, "No se cambió: otra persona registró el mismo dato al tiempo. Intente de nuevo."
        )
        return None
    texto = f"Servicio N.º {servicio.pk}: ahora lleva {cambio.nuevo} en vez de {cambio.anterior}."
    if cambio.servicio_pendiente_id:
        texto += f" {cambio.anterior} quedó por asignar en el servicio N.º {cambio.servicio_pendiente_id}."
    messages.success(request, texto)
    return cambio


@require_POST
def cancelar_servicio(request, pk):
    """Cancela un servicio de la solicitud, con motivo. Los errores vuelven al detalle."""
    solicitud = get_object_or_404(Solicitud, pk=pk)
    if solicitud.estado_registro != EstadoRegistro.ABIERTA:
        messages.error(request, "Solo se cancelan servicios de una solicitud abierta.")
        return redirect("detalle_solicitud", pk=pk)
    servicios = solicitud.servicios.select_related("vehiculo").order_by("pk")
    formulario = FormularioCancelacion(request.POST, servicios=_cancelables(servicios))
    if not formulario.is_valid():
        return detalle(request, pk, formulario_cancelacion=formulario)
    servicio = next(s for s in servicios if s.pk == formulario.cleaned_data["servicio"])
    try:
        operaciones.cambiar_estado(
            servicio,
            Estado.CANCELADO,
            actor=request.user,
            motivo=formulario.cleaned_data["motivo"],
        )
    except TransicionInvalida:
        messages.error(
            request, f"No se canceló el servicio N.º {servicio.pk}: ya había terminado."
        )
        return redirect("detalle_solicitud", pk=pk)
    messages.success(request, f"Servicio N.º {servicio.pk} cancelado.")
    regreso = next(
        (s for s in servicios if s.regreso_de_id == servicio.pk and Estado(s.estado) not in TERMINALES),
        None,
    )
    if regreso is not None:
        messages.warning(
            request,
            f"Su regreso (N.º {regreso.pk}) sigue abierto. Si tampoco va, cancélelo también.",
        )
    return redirect("detalle_solicitud", pk=pk)


@require_POST
def abrir(request, pk):
    """Abre un borrador que ya tiene todo (el botón de arriba en su detalle)."""
    solicitud = get_object_or_404(Solicitud, pk=pk)
    try:
        abierta, faltantes = abrir_borrador(solicitud)
    except SolicitudNoEditable:
        messages.info(request, f"La solicitud {pk} ya no es un borrador.")
    else:
        if abierta.estado_registro == EstadoRegistro.ABIERTA:
            messages.success(
                request, f"Solicitud {pk} abierta: sus servicios quedan pendientes de asignar."
            )
        else:
            _avisar_guardado(request, abierta, faltantes)
    return redirect("detalle_solicitud", pk=pk)


@require_POST
def no_concretada(request, pk):
    """Cierra la solicitud como no concretada, con motivo. Los errores vuelven al detalle."""
    solicitud = get_object_or_404(Solicitud, pk=pk)
    formulario = FormularioNoConcretada(request.POST)
    if not formulario.is_valid():
        return detalle(request, pk, formulario_cierre=formulario)
    try:
        cerrar_no_concretada(
            solicitud,
            motivo=formulario.cleaned_data["motivo"],
            detalle=formulario.cleaned_data["detalle"],
        )
    except CierreNoPermitido as error:
        messages.error(request, f"No se cerró: {error}")
    else:
        messages.success(request, f"Solicitud {pk} cerrada como no concretada.")
    return redirect("detalle_solicitud", pk=pk)


def _con_relaciones():
    return Solicitud.objects.select_related(
        "solicitante", "pagador", "contacto_origen", "contacto_destino", "creada_por"
    )


def _firma(duplicados) -> str:
    """Identifica las advertencias que el operador vio: si cambian, se vuelve a advertir."""
    return ",".join(sorted(d.clave for d in duplicados))


def _momento_placa_vin() -> str:
    momento = configuracion_vigente().momento_placa_vin
    return "al asignar" if momento == MomentoPlacaVin.AL_ASIGNAR else "al recoger"


def _busqueda(valores, para, solicitud=None) -> dict:
    """Resultado de buscar un cliente, para el fragmento. Manda la cédula o NIT; el teléfono solo
    trae candidatos, que se eligen a mano. Mientras el dato esté a medias no se muestra nada."""
    es_pagador = para == "pagador"
    texto = valores["pagador_documento" if es_pagador else "documento"]
    resultado = {"para": para, "visible": False, "cliente": None, "historial": [], "candidatos": []}
    documento = ""
    if texto.strip():
        try:
            documento = normalizar_documento(texto)
        except DocumentoInvalido as error:
            if sum(c.isdigit() for c in texto) >= MIN_DIGITOS_DOCUMENTO:
                resultado.update(visible=True, error=str(error))
            return resultado
        resultado["cliente"] = cliente_con_documento(documento)
    if resultado["cliente"] is not None:
        resultado["visible"] = True
        if not es_pagador:
            resultado["historial"] = historial_reciente(resultado["cliente"])
        return resultado
    if es_pagador:
        if documento:
            # Al completar un borrador, viene elegido el otro pagador que ya tenía sin su NIT.
            pagador_del_borrador = str(solicitud.pagador_id) if solicitud is not None else ""
            resultado.update(
                visible=True,
                candidatos=candidatos_a_pagador(solicitud),
                elegido=valores["pagador_cliente"] or pagador_del_borrador,
            )
        return resultado
    telefono = valores["telefono"]
    try:
        normalizar_telefono(telefono)
    except TelefonoInvalido:
        telefono = ""
    if documento or telefono:
        resultado.update(
            visible=True,
            sin_documento=not documento,
            candidatos=candidatos_a_solicitante(documento, telefono, solicitud),
            elegido=valores["cliente"],
            nuevo=CLIENTE_NUEVO,
        )
    return resultado


def _avisar_guardado(request, solicitud, faltantes):
    if solicitud.estado_registro == EstadoRegistro.ABIERTA:
        regresos = solicitud.servicios.filter(regreso_de__isnull=False).count()
        texto = (
            f"Solicitud {solicitud.pk} registrada. Queda abierta con sus servicios pendientes "
            "de asignar."
        )
        if regresos == 1:
            texto += " Se creó 1 servicio de regreso, enlazado al de ida."
        elif regresos:
            texto += f" Se crearon {regresos} servicios de regreso, enlazados a los de ida."
        messages.success(request, texto)
    elif faltantes:
        messages.warning(
            request,
            f"Solicitud {solicitud.pk} guardada como borrador. Para abrirla falta "
            f"{describir_faltantes(faltantes)}.",
        )
    else:
        messages.info(request, f"Solicitud {solicitud.pk} guardada como borrador.")
