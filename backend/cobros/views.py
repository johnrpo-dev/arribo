"""Pantallas de la sección Cobros (1a-16b). Los roles (facturación y administrador) los aplica
`requiere_rol` desde `panel/secciones.py` y `cobros/urls.py`.

- Quién ve los valores lo decide la configuración (`puede_ver_valores`). Quien no los ve tampoco
  los cambia: digitar el valor responde 403. Sí puede facturar, marcar pagada y anular, que no
  muestran ni cambian el valor.
- Las vistas solo validan lo digitado y llaman a `cobros/operaciones.py`, que aplica
  `nucleo/cobro.py` y deja el historial.
"""
import logging
from decimal import Decimal

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Sum
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import content_disposition_header
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from clientes.models import Cliente, tarifa_propuesta
from configuracion.models import configuracion_vigente
from configuracion.operaciones import puede_ver_valores
from nucleo.cobro import CobroInvalido, EstadoCobro, formato_pesos
from nucleo.cuenta_cobro import faltan_del_emisor
from nucleo.estados import Estado
from nucleo.facturacion import etiqueta_iva, formato_porcentaje, liquidar
from nucleo.relacion import EstadoRelacion
from nucleo.trayecto import puntos_del_servicio
from nucleo.whatsapp import enlace, es_celular, mensaje_de_cuenta
from solicitudes.models import EventoEstado, Servicio

from . import carpeta as carpeta_op
from . import consultas, facturacion, operaciones
from . import pdf as pdf_op
from . import relaciones as relaciones_op
from .exportacion import exportador_configurado
from .formularios import (
    NO,
    SI,
    FormularioAnulacion,
    FormularioArmarRelacion,
    FormularioCelular,
    FormularioDatosFacturacion,
    FormularioDescarte,
    FormularioFactura,
    FormularioFacturaLinea,
    FormularioRelacion,
    FormularioValor,
)
from .models import LineaCobro, RelacionCobro

registro = logging.getLogger(__name__)

# Cómo sale la orden: en la pantalla, como PDF que se descarga, guardada en la carpeta de este
# computador, o guardada y además copiada para pegarla en el chat.
PANTALLA, PDF, GUARDADA, ENVIO = "pantalla", "pdf", "guardada", "envio"


def lista(request):
    """Líneas de cobro por estado (Pendientes por defecto), búsqueda y páginas. La pestaña
    Cancelados lista servicios cancelados sin línea, para decidir si se cobran."""
    texto = request.GET.get("q", "").strip()
    filtro = request.GET.get("filtro") or consultas.FILTRO_POR_DEFECTO
    if filtro not in consultas.FILTROS:
        filtro = consultas.FILTRO_POR_DEFECTO
    ve_valores = puede_ver_valores(request.user)
    cuantas = consultas.cuantas()
    contexto = {
        "pestanas": [
            (clave, nombre, cuantas[clave]) for clave, (nombre, _) in consultas.FILTROS.items()
        ],
        "filtro": filtro,
        "nombre_filtro": consultas.FILTROS[filtro][0],
        "texto": texto,
        "ve_valores": ve_valores,
        "documento": _nombre_del_documento(),
    }
    if filtro == "cancelados":
        cancelados = list(consultas.cancelados_sin_cobro())
        motivos = consultas.motivos_de_cancelacion(cancelados)
        contexto["cancelados"] = [(s, motivos.get(s.pk, "")) for s in cancelados]
    else:
        pagina = Paginator(consultas.lineas(filtro, texto), consultas.POR_PAGINA).get_page(
            request.GET.get("pagina")
        )
        contexto["pagina"] = pagina
        contexto["filas"] = consultas.filas(pagina, ve_valores=ve_valores)
    return render(request, "cobros/lista.html", contexto)


def detalle(request, pk, formularios=None):
    """Una línea: el servicio que se cobra, su estado, lo que se puede hacer ahora y el historial."""
    linea = get_object_or_404(
        LineaCobro.objects.select_related(
            "pagador",
            "servicio__vehiculo",
            "servicio__conductor",
            "servicio__grua",
            "servicio__solicitud__solicitante",
        ),
        pk=pk,
    )
    servicio = linea.servicio
    solicitud = servicio.solicitud
    es_regreso = servicio.regreso_de_id is not None
    recoger, entregar = puntos_del_servicio(es_regreso, solicitud.origen, solicitud.destino)
    ve_valores = puede_ver_valores(request.user)
    estado = EstadoCobro(linea.estado)
    formularios = formularios or {}

    tarifa = None
    if ve_valores and estado == EstadoCobro.SIN_VALOR:
        tarifa = tarifa_propuesta(linea.pagador_id, solicitud.tipo)
    # Lo que ya trae el campo: la tarifa propuesta o el valor actual, sin el signo.
    propuesto = tarifa or (linea.valor if ve_valores else None)
    inicial = {"valor": formato_pesos(propuesto).removeprefix("$ ")} if propuesto else {}

    cuenta = facturacion.cuenta_de_cobro(linea.numero_factura)
    historial = list(linea.historial.select_related("usuario"))
    reserva = linea.inclusiones.filter(reservada=True).first()
    formulario_factura = formularios.get("factura") or FormularioFacturaLinea()
    formulario_factura.poner_opciones_iva(
        _opciones_iva(linea.valor if ve_valores else None)
    )
    return render(
        request,
        "cobros/linea.html",
        {
            "linea": linea,
            "servicio": servicio,
            "solicitud": solicitud,
            "es_regreso": es_regreso,
            "recoger": recoger,
            "entregar": entregar,
            "entregado_en": _entregado_en(servicio),
            "ve_valores": ve_valores,
            "valor": formato_pesos(linea.valor) if ve_valores else None,
            "tarifa": formato_pesos(tarifa) if tarifa else None,
            "puede_fijar_valor": ve_valores
            and estado in (EstadoCobro.SIN_VALOR, EstadoCobro.POR_FACTURAR),
            "puede_facturar": estado == EstadoCobro.POR_FACTURAR and reserva is None,
            "puede_pagar": estado == EstadoCobro.FACTURADO,
            "cuenta": cuenta,
            "documento": _nombre_del_documento(cuenta, linea.numero_factura),
            "relacion_de_la_cuenta": operaciones.relacion_de_la_cuenta(linea) if cuenta else None,
            **_contexto_cuenta(),
            "en_relacion": reserva.relacion_id if reserva else None,
            "formulario_valor": formularios.get("valor") or FormularioValor(initial=inicial),
            "formulario_factura": formulario_factura,
            "formulario_anulacion": formularios.get("anulacion") or FormularioAnulacion(),
            "ordenes": _ordenes_de(linea) if ve_valores else [],
            "faltan": linea.pagador.datos_de_facturacion_que_faltan(),
            "formulario_pagador": formularios.get("pagador")
            or FormularioDatosFacturacion(instance=linea.pagador),
            "historial": [
                (
                    registro,
                    formato_pesos(registro.valor_anterior) if ve_valores else None,
                    formato_pesos(registro.valor_nuevo) if ve_valores else None,
                )
                for registro in historial
            ],
        },
    )


@require_POST
def fijar_valor(request, pk):
    if not puede_ver_valores(request.user):
        raise PermissionDenied("Su rol no ve los valores de cobro.")
    linea = get_object_or_404(LineaCobro, pk=pk)
    formulario = FormularioValor(request.POST)
    if not formulario.is_valid():
        return detalle(request, pk, {"valor": formulario})
    return _aplicar(
        request,
        linea,
        lambda: operaciones.fijar_valor(
            linea, formulario.cleaned_data["valor"], actor=request.user
        ),
        "Valor guardado. La línea quedó por facturar.",
    )


@require_POST
def facturar(request, pk):
    linea = get_object_or_404(LineaCobro, pk=pk)
    formulario = FormularioFacturaLinea(request.POST)
    if not formulario.is_valid():
        return detalle(request, pk, {"factura": formulario})
    numero = formulario.cleaned_data["numero_factura"]
    lleva_iva = formulario.cleaned_data["lleva_iva"]
    return _aplicar(
        request,
        linea,
        lambda: facturacion.facturar_linea(
            linea,
            numero,
            formulario.cleaned_data["total_factura"],
            actor=request.user,
            lleva_iva=lleva_iva,
            mostrar_valores=puede_ver_valores(request.user),
        ),
        f"Facturada con el número {numero.strip()} ({'con' if lleva_iva else 'sin'} IVA).",
    )


@require_POST
def pagar(request, pk):
    linea = get_object_or_404(LineaCobro, pk=pk)
    return _aplicar(
        request,
        linea,
        lambda: operaciones.pagar(linea, actor=request.user),
        "Marcada como pagada.",
    )


@require_POST
def anular_factura(request, pk):
    linea = get_object_or_404(LineaCobro, pk=pk)
    formulario = FormularioAnulacion(request.POST)
    if not formulario.is_valid():
        return detalle(request, pk, {"anulacion": formulario})
    numero = linea.numero_factura
    respuesta = _aplicar(
        request,
        linea,
        lambda: operaciones.anular_factura(
            linea, formulario.cleaned_data["motivo"], actor=request.user
        ),
        "Factura anulada. La línea volvió a por facturar.",
    )
    if not LineaCobro.objects.filter(numero_factura=numero).exists():
        carpeta_op.apartar_anulada(numero)
    return respuesta


@require_POST
def marcar_cobrable(request, servicio_pk):
    """Un servicio cancelado que sí se cobra: nace su línea, como si se hubiera entregado."""
    servicio = get_object_or_404(Servicio, pk=servicio_pk)
    try:
        linea = operaciones.marcar_cobrable(servicio, actor=request.user)
    except operaciones.EstadoNoCobrable as error:
        messages.error(request, f"No se marcó cobrable: {error}")
        return redirect(reverse("cobros") + "?filtro=cancelados")
    messages.success(request, f"El servicio N.º {servicio.pk} quedó para cobrar.")
    return redirect("linea_cobro", pk=linea.pk)


@require_POST
def emitir_cuenta(request, pk):
    """Genera la cuenta de cobro de una línea suelta. El número lo pone Arribo."""
    linea = get_object_or_404(LineaCobro, pk=pk)
    try:
        cuenta = facturacion.emitir_cuenta_de_linea(linea, actor=request.user)
    except CobroInvalido as error:
        messages.error(request, f"No se generó: {error}.")
    else:
        messages.success(request, f"Cuenta de cobro {cuenta.numero} generada.")
        _guardar_al_generar(request, orden_de_linea, pk)
    return redirect("linea_cobro", pk=pk)


def _guardar_al_generar(request, orden, pk):
    """Deja el PDF en la carpeta apenas se genera la cuenta. Si no se puede, la cuenta ya quedó
    generada: solo se avisa."""
    if carpeta_op.carpeta() is None or not puede_ver_valores(request.user):
        return
    respuesta = orden(request, pk, salida=GUARDADA)
    if respuesta.status_code != 200:
        messages.warning(request, f"El PDF no quedó en la carpeta. {respuesta.content.decode()}")


def _contexto_cuenta():
    """Si la empresa cobra con cuenta de cobro y qué le falta para emitirla."""
    empresa = configuracion_vigente()
    return {
        "cobra_con_cuenta": empresa.cobra_con_cuenta,
        "faltan_empresa": faltan_del_emisor(empresa.empresa_nombre, empresa.empresa_nit),
    }


def _nombre_del_documento(cuenta=None, numero=""):
    """Cómo se llama el documento: el ya emitido o, si no hay, el que usa la empresa."""
    es_cuenta = cuenta is not None if numero else configuracion_vigente().cobra_con_cuenta
    return "Cuenta de cobro" if es_cuenta else "Factura"


def _aplicar(request, linea, operacion, exito):
    try:
        operacion()
    except CobroInvalido as error:
        messages.error(request, f"No se guardó: {error}.")
    else:
        messages.success(request, exito)
    return redirect("linea_cobro", pk=linea.pk)


def _cuenta_para_mostrar(cuenta):
    return {
        "subtotal": formato_pesos(cuenta.subtotal),
        "etiqueta_iva": etiqueta_iva(cuenta.porcentaje_iva),
        "porcentaje": formato_porcentaje(cuenta.porcentaje_iva),
        "iva": formato_pesos(cuenta.iva),
        "total": formato_pesos(cuenta.total),
    }


def _opciones_iva(subtotal):
    """Las respuestas a "¿Lleva IVA?" con el total que queda en cada caso (sin cifras si quien
    factura no ve valores)."""
    porcentaje = facturacion.porcentaje_iva()
    si = f"Sí, lleva IVA del {formato_porcentaje(porcentaje)}"
    no = "No lleva IVA"
    if subtotal is None:
        return si, no
    con_iva = liquidar([subtotal], porcentaje)
    return f"{si}: total {formato_pesos(con_iva.total)}", f"{no}: total {formato_pesos(subtotal)}"


def _entregado_en(servicio):
    """Hora del celular en que se marcó Entregado (o la del servidor si se hizo en el panel)."""
    evento = (
        EventoEstado.objects.filter(servicio=servicio, destino=Estado.ENTREGADO.value)
        .order_by("-hora_sincronizacion")
        .first()
    )
    if evento is None:
        return None
    return evento.hora_dispositivo or evento.hora_sincronizacion


# --- Relaciones de cobro (1a-17) ---------------------------------------------------------------


def _exigir_valores(request):
    """Una relación es una cuenta de valores: quien no los ve no la arma ni la descarga."""
    if not puede_ver_valores(request.user):
        raise PermissionDenied("Su rol no ve los valores de cobro.")


def _pagadores_con_pendientes():
    """Clientes con alguna línea por facturar que no esté ya en una relación armada."""
    libres = LineaCobro.objects.filter(estado=EstadoCobro.POR_FACTURAR.value).exclude(
        inclusiones__reservada=True
    )
    return Cliente.objects.filter(pk__in=libres.values("pagador")).order_by("nombre")


def relaciones(request, formulario=None, formulario_armar=None):
    """Relaciones armadas y facturadas, y el formulario para armar una nueva. Con pagador y fechas
    elegidos (GET), muestra qué líneas entrarían antes de armarla."""
    _exigir_valores(request)
    hoy = timezone.localdate()
    pagadores = _pagadores_con_pendientes()
    if formulario is None:
        datos = request.GET if "pagador" in request.GET else None
        formulario = FormularioRelacion(
            datos,
            pagadores=pagadores,
            initial={"desde": hoy.replace(day=1), "hasta": hoy},
        )
    vista_previa = None
    if formulario.is_bound and formulario.is_valid():
        d = formulario.cleaned_data
        lineas = list(relaciones_op.candidatas(d["pagador"], d["desde"], d["hasta"]))
        subtotal = sum((linea.valor for linea in lineas), Decimal(0))
        formulario_armar = formulario_armar or FormularioArmarRelacion(pagadores=pagadores)
        formulario_armar.poner_opciones_iva(_opciones_iva(subtotal))
        vista_previa = {
            "lineas": [(linea, formato_pesos(linea.valor)) for linea in lineas],
            "total": formato_pesos(subtotal),
            "formulario_armar": formulario_armar,
            "sin_valor": list(relaciones_op.sin_valor(d["pagador"], d["desde"], d["hasta"])),
            "datos": d,
        }
    lista = RelacionCobro.objects.select_related("pagador").annotate(
        cuantas=Count("incluidas"), total=Sum("incluidas__linea__valor")
    )[:50]
    return render(
        request,
        "cobros/relaciones.html",
        {
            "formulario": formulario,
            "hay_pagadores": pagadores.exists(),
            "vista_previa": vista_previa,
            "relaciones": [(r, formato_pesos(r.total)) for r in lista],
            "documento": _nombre_del_documento(),
            **_contexto_cuenta(),
        },
    )


@require_POST
def armar_relacion(request):
    _exigir_valores(request)
    pagadores = _pagadores_con_pendientes()
    con_cuenta = configuracion_vigente().cobra_con_cuenta  # no lleva IVA: no se pregunta
    clase = FormularioRelacion if con_cuenta else FormularioArmarRelacion
    formulario = clase(request.POST, pagadores=pagadores)
    if not formulario.is_valid():
        # Vuelve a mostrar las líneas que entrarían, con el error junto a la pregunta.
        return relaciones(
            request,
            FormularioRelacion(request.POST, pagadores=pagadores),
            None if con_cuenta else formulario,
        )
    d = formulario.cleaned_data
    try:
        relacion = relaciones_op.armar(
            d["pagador"],
            d["desde"],
            d["hasta"],
            actor=request.user,
            lleva_iva=False if con_cuenta else d["lleva_iva"],
        )
    except CobroInvalido as error:
        messages.error(request, f"No se armó: {error}.")
        return redirect("relaciones_cobro")
    messages.success(request, f"Relación N.º {relacion.pk} armada. Descárguela y envíela al pagador.")
    return redirect("relacion_cobro", pk=relacion.pk)


def ver_relacion(request, pk, formularios=None):
    _exigir_valores(request)
    relacion = get_object_or_404(
        RelacionCobro.objects.select_related("pagador", "creada_por", "cerrada_por"), pk=pk
    )
    lineas = list(relaciones_op.lineas_de(relacion))
    formularios = formularios or {}
    estado = EstadoRelacion(relacion.estado)
    cuenta_cobro = facturacion.cuenta_de_cobro(relacion.numero_factura)
    return render(
        request,
        "cobros/relacion.html",
        {
            "relacion": relacion,
            "lineas": [(linea, formato_pesos(linea.valor)) for linea in lineas],
            "cuenta": _cuenta_para_mostrar(facturacion.liquidar_relacion(relacion, lineas)),
            "faltan": relacion.pagador.datos_de_facturacion_que_faltan(),
            "formulario_pagador": formularios.get("pagador")
            or FormularioDatosFacturacion(instance=relacion.pagador),
            "exportador": exportador_configurado(),
            "cuenta_cobro": cuenta_cobro,
            "documento": _nombre_del_documento(cuenta_cobro, relacion.numero_factura),
            **_contexto_cuenta(),
            "armada_con_iva": relaciones_op.porcentaje_iva_de(relacion) > 0,
            "formulario_anulacion": formularios.get("anulacion") or FormularioAnulacion(),
            "puede_facturar": estado == EstadoRelacion.ARMADA,
            "puede_pagar": estado == EstadoRelacion.FACTURADA,
            "formulario_factura": formularios.get("factura") or FormularioFactura(),
            "formulario_descarte": formularios.get("descarte") or FormularioDescarte(),
        },
    )


def descargar_relacion(request, pk):
    _exigir_valores(request)
    relacion = get_object_or_404(RelacionCobro.objects.select_related("pagador"), pk=pk)
    exportador = exportador_configurado()
    contenido = exportador.exportar(relaciones_op.datos_para_exportar(relacion))
    nombre = f"relacion-{relacion.pk}-{slugify(relacion.pagador.nombre)}.{exportador.extension}"
    respuesta = HttpResponse(contenido, content_type=exportador.tipo_contenido)
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
    return respuesta


@require_POST
def facturar_relacion(request, pk):
    _exigir_valores(request)
    relacion = get_object_or_404(RelacionCobro, pk=pk)
    formulario = FormularioFactura(request.POST)
    if not formulario.is_valid():
        return ver_relacion(request, pk, {"factura": formulario})
    numero = formulario.cleaned_data["numero_factura"].strip()
    try:
        facturacion.facturar_relacion(
            relacion, numero, formulario.cleaned_data["total_factura"], actor=request.user
        )
    except CobroInvalido as error:
        messages.error(request, f"No se facturó: {error}.")
    else:
        messages.success(request, f"Relación facturada con el número {numero}: cada línea quedó facturada.")
    return redirect("relacion_cobro", pk=pk)


@require_POST
def emitir_cuenta_relacion(request, pk):
    _exigir_valores(request)
    relacion = get_object_or_404(RelacionCobro, pk=pk)
    try:
        cuenta = facturacion.emitir_cuenta_de_relacion(relacion, actor=request.user)
    except CobroInvalido as error:
        messages.error(request, f"No se generó: {error}.")
    else:
        messages.success(request, f"Cuenta de cobro {cuenta.numero} generada con todas las líneas.")
        _guardar_al_generar(request, orden_de_facturacion, pk)
    return redirect("relacion_cobro", pk=pk)


@require_POST
def anular_cuenta_relacion(request, pk):
    _exigir_valores(request)
    relacion = get_object_or_404(RelacionCobro, pk=pk)
    formulario = FormularioAnulacion(request.POST)
    if not formulario.is_valid():
        return ver_relacion(request, pk, {"anulacion": formulario})
    numero = relacion.numero_factura
    try:
        facturacion.anular_cuenta_de_relacion(
            relacion, formulario.cleaned_data["motivo"], actor=request.user
        )
    except CobroInvalido as error:
        messages.error(request, f"No se anuló: {error}.")
    else:
        carpeta_op.apartar_anulada(numero)
        messages.success(request, f"Cuenta de cobro {numero} anulada: sus líneas quedaron libres.")
    return redirect("relacion_cobro", pk=pk)


def _envio_por_whatsapp(numero, empresa, total, datos, filas, linea, pagada, rutas):
    """Los enlaces para mandar la cuenta: directo a cada celular del pagador y uno para elegir otro
    contacto en WhatsApp. `linea` es una de las que cobra la cuenta: con ella se guarda el celular
    del pagador si falta."""
    mensaje = mensaje_de_cuenta(
        numero=numero,
        empresa=empresa.empresa_nombre,
        total=total,
        desde=datos["desde"],
        hasta=datos["hasta"],
        pagar_a=empresa.empresa_datos_pago,
        pagada=pagada,
    )
    celulares = [t.numero for t in datos["pagador"].telefonos.all() if es_celular(t.numero)]
    return {
        "chats": [(n, enlace(mensaje, n)) for n in celulares],
        "linea": linea,
        "otro": enlace(mensaje),
        "pdf": rutas[PDF],
        "guardar": rutas[ENVIO] if carpeta_op.carpeta() else "",
        "nombre_pdf": pdf_op.nombre_de_archivo(
            datos["pagador"].nombre, [f.placa or f.vin or f.numero_bodega for f in filas], numero
        ),
    }


def _mostrar_orden(
    request, *, filas, cuenta, linea, rutas, salida=PANTALLA, pagada=False, **datos
):
    """La única plantilla de la orden de facturación: toda orden, de una relación o de una línea
    suelta, sale de aquí con el mismo formato. Se imprime desde el navegador; la cuenta de cobro ya
    emitida también sale en PDF (`salida`), de la misma plantilla.

    Si la empresa cobra con cuenta de cobro, la misma plantilla es la cuenta (o su borrador, antes
    de generarla). La ya emitida lleva la fecha en que se emitió."""
    numero = datos["numero_factura"]
    emitida = facturacion.cuenta_de_cobro(numero)
    if salida != PANTALLA and not emitida:
        raise Http404("Solo la cuenta de cobro ya generada sale en PDF.")
    es_cuenta = relaciones_op.es_cuenta_de_cobro(numero, cuenta.porcentaje_iva)
    if es_cuenta:
        datos["titulo"] = (
            f"Cuenta de cobro {numero}" if emitida else "Borrador de cuenta de cobro"
        )
    empresa = configuracion_vigente()
    total = formato_pesos(cuenta.total)
    contexto = {
        **datos,
        "base": "base.html",
        "faltan": datos["pagador"].datos_de_facturacion_que_faltan(),
        "empresa": empresa,
        "whatsapp": _envio_por_whatsapp(
            numero, empresa, total, datos, filas, linea, pagada, rutas
        )
        if emitida
        else None,
        "filas": [(fila, formato_pesos(fila.valor)) for fila in filas],
        "cuenta": _cuenta_para_mostrar(cuenta),
        "hoy": timezone.localdate(emitida.emitida_en) if emitida else timezone.localdate(),
        "es_cuenta": es_cuenta,
        "emitida": emitida,
    }
    if salida != PANTALLA:
        return _en_pdf(request, contexto, salida)
    return render(request, "cobros/orden.html", contexto)


def _en_pdf(request, contexto, salida):
    """Descarga la cuenta, o la deja en la carpeta (y copiada, si es para enviarla). Si no se puede,
    503 con la razón: la pantalla ofrece imprimir."""
    logo = relaciones_op.emisor_configurado().logo
    try:
        contenido = pdf_op.crear_pdf(pdf_op.pagina_autonoma(contexto, logo))
    except pdf_op.PdfNoDisponible as error:
        registro.warning("No se creó el PDF de %s: %s", contexto["titulo"], error)
        return _no_disponible(error)
    nombre = contexto["whatsapp"]["nombre_pdf"]
    if salida != PDF:
        try:
            archivo = carpeta_op.guardar(nombre, contenido)
        except carpeta_op.NoSeGuardo as error:
            return _no_disponible(error)
        copiado = salida == ENVIO and carpeta_op.copiar(archivo, request.META["REMOTE_ADDR"])
        return JsonResponse(
            {"nombre": nombre, "carpeta": str(archivo.parent), "copiado": copiado}
        )
    respuesta = HttpResponse(contenido, content_type="application/pdf")
    respuesta["Content-Disposition"] = content_disposition_header(True, nombre)
    respuesta["Cache-Control"] = "no-store"
    return respuesta


def _no_disponible(error):
    return HttpResponse(str(error), status=503, content_type="text/plain; charset=utf-8")


def _ordenes_de(linea):
    """Los enlaces a la orden de una línea: (texto, ruta). Por facturar aún no se sabe si lleva IVA:
    hay uno por respuesta."""
    if linea.valor is None or linea.estado == EstadoCobro.NO_COBRABLE:
        return []
    ruta = reverse("orden_de_linea", args=[linea.pk])
    if facturacion.cuenta_de_cobro(linea.numero_factura):
        return [("Ver cuenta de cobro", ruta)]
    if not linea.numero_factura and configuracion_vigente().cobra_con_cuenta:
        return [("Ver borrador de la cuenta de cobro", f"{ruta}?iva={NO}")]
    if linea.porcentaje_iva is not None or facturacion.relacion_de(linea):
        return [("Ver orden de facturación", ruta)]
    return [("Orden con IVA", f"{ruta}?iva={SI}"), ("Orden sin IVA", f"{ruta}?iva={NO}")]


def orden_de_linea(request, pk, salida=PANTALLA):
    """La orden de una línea suelta. Si se factura (o se facturó) con una relación, la orden es la
    de la relación. Facturada, sale con el IVA con que se facturó; si no se sabe, lo dice `?iva=`."""
    _exigir_valores(request)
    linea = get_object_or_404(
        relaciones_op.con_fecha_de_servicio(LineaCobro.objects.all()).select_related(
            "pagador", "servicio__vehiculo", "servicio__solicitud"
        ),
        pk=pk,
    )
    if not _ordenes_de(linea):
        messages.error(request, "La orden sale cuando la línea tenga valor.")
        return redirect("linea_cobro", pk=pk)
    relacion = facturacion.relacion_de(linea)
    if relacion is not None:
        return redirect(
            "pdf_de_relacion" if salida == PDF else "orden_de_facturacion", pk=relacion.pk
        )
    porcentaje = linea.porcentaje_iva
    if porcentaje is None:
        respuesta = request.GET.get("iva")
        if respuesta not in (SI, NO):
            messages.error(request, "Elija la orden con IVA o sin IVA.")
            return redirect("linea_cobro", pk=pk)
        porcentaje = facturacion.porcentaje_para(respuesta == SI)
    return _mostrar_orden(
        request,
        titulo=f"Orden de facturación S-{linea.servicio_id}",
        volver=(reverse("linea_cobro", args=[pk]), f"Cobro del servicio N.º {linea.servicio_id}"),
        desde=linea.fecha_servicio,
        hasta=linea.fecha_servicio,
        numero_factura=linea.numero_factura,
        pagador=linea.pagador,
        filas=[relaciones_op.fila_de(linea)],
        cuenta=facturacion.liquidar_lineas([linea], porcentaje),
        linea=linea.pk,
        rutas={
            PDF: reverse("pdf_de_linea", args=[pk]),
            ENVIO: reverse("enviar_cuenta_de_linea", args=[pk]),
        },
        salida=salida,
        pagada=linea.estado == EstadoCobro.PAGADO,
    )


def orden_de_facturacion(request, pk, salida=PANTALLA):
    """La orden de facturación de una relación: lo que el facturador pasa a su programa, con el
    subtotal, el IVA y el total calculados por Arribo."""
    _exigir_valores(request)
    relacion = get_object_or_404(RelacionCobro.objects.select_related("pagador"), pk=pk)
    lineas = list(relaciones_op.lineas_de(relacion))
    return _mostrar_orden(
        request,
        titulo=f"Orden de facturación N.º {relacion.pk}",
        volver=(reverse("relacion_cobro", args=[pk]), f"Relación de cobro N.º {pk}"),
        desde=relacion.desde,
        hasta=relacion.hasta,
        descartada=relacion.estado == EstadoRelacion.DESCARTADA,
        numero_factura=relacion.numero_factura,
        pagador=relacion.pagador,
        filas=[relaciones_op.fila_de(linea) for linea in lineas],
        cuenta=facturacion.liquidar_relacion(relacion, lineas),
        linea=lineas[0].pk,
        rutas={
            PDF: reverse("pdf_de_relacion", args=[pk]),
            ENVIO: reverse("enviar_cuenta_de_relacion", args=[pk]),
        },
        salida=salida,
        pagada=relacion.estado == EstadoRelacion.PAGADA,
    )


@require_POST
def celular_del_pagador(request, pk):
    """Guarda el celular de quien paga y vuelve a la cuenta, que ya ofrece abrir su WhatsApp."""
    _exigir_valores(request)
    linea = get_object_or_404(LineaCobro.objects.select_related("pagador"), pk=pk)
    formulario = FormularioCelular(request.POST)
    if not formulario.is_valid():
        for errores in formulario.errors.values():
            messages.error(request, errores[0])
        return redirect("orden_de_linea", pk=pk)
    numero = formulario.cleaned_data["celular"]
    linea.pagador.telefonos.get_or_create(numero=numero)
    messages.success(request, f"Celular {numero} guardado. Ya puede enviarle la cuenta.")
    return redirect("orden_de_linea", pk=pk)


@require_POST
def datos_facturacion_pagador(request, pk):
    """Guarda en el cliente los datos de facturación que pide la orden."""
    _exigir_valores(request)
    relacion = get_object_or_404(RelacionCobro.objects.select_related("pagador"), pk=pk)
    formulario = FormularioDatosFacturacion(request.POST, instance=relacion.pagador)
    if not formulario.is_valid():
        return ver_relacion(request, pk, {"pagador": formulario})
    formulario.save()
    messages.success(request, f"Datos de facturación de {relacion.pagador.nombre} guardados.")
    return redirect("relacion_cobro", pk=pk)


@require_POST
def datos_facturacion_de_linea(request, pk):
    """Lo mismo, desde una línea suelta."""
    _exigir_valores(request)
    linea = get_object_or_404(LineaCobro.objects.select_related("pagador"), pk=pk)
    formulario = FormularioDatosFacturacion(request.POST, instance=linea.pagador)
    if not formulario.is_valid():
        return detalle(request, pk, {"pagador": formulario})
    formulario.save()
    messages.success(request, f"Datos de facturación de {linea.pagador.nombre} guardados.")
    return redirect("linea_cobro", pk=pk)


@require_POST
def pagar_relacion(request, pk):
    _exigir_valores(request)
    relacion = get_object_or_404(RelacionCobro, pk=pk)
    try:
        pago = relaciones_op.pagar(relacion, actor=request.user)
    except CobroInvalido as error:
        messages.error(request, f"No se marcó pagada: {error}.")
    else:
        messages.success(request, "Relación pagada: sus líneas quedaron pagadas.")
        if pago.sin_marcar:
            servicios = ", ".join(f"N.º {n}" for n in pago.sin_marcar)
            messages.warning(
                request, f"No se marcaron porque ya no tienen esta factura: servicio {servicios}."
            )
    return redirect("relacion_cobro", pk=pk)


@require_POST
def descartar_relacion(request, pk):
    _exigir_valores(request)
    relacion = get_object_or_404(RelacionCobro, pk=pk)
    formulario = FormularioDescarte(request.POST)
    if not formulario.is_valid():
        return ver_relacion(request, pk, {"descarte": formulario})
    try:
        relaciones_op.descartar(relacion, formulario.cleaned_data["motivo"], actor=request.user)
    except CobroInvalido as error:
        messages.error(request, f"No se descartó: {error}.")
    else:
        messages.success(request, "Relación descartada: sus líneas quedaron libres.")
    return redirect("relacion_cobro", pk=pk)
