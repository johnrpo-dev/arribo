from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render

from . import restablecer as restablecer_datos
from .formularios import FormularioConfiguracion
from .models import Configuracion, configuracion_vigente
from .operaciones import guardar_configuracion


def configuracion(request):
    """Pantalla de configuración. Solo administrador: lo aplica `panel/urls.py` con `requiere_rol`."""
    formulario = FormularioConfiguracion(
        request.POST or None, request.FILES or None, instance=configuracion_vigente()
    )
    if request.method == "POST" and formulario.is_valid():
        guardar_configuracion(formulario.instance, usuario=request.user)
        messages.success(request, "Configuración guardada.")
        return redirect("configuracion")
    return render(
        request,
        "configuracion/configuracion.html",
        {
            "formulario": formulario,
            "logo": configuracion_vigente().empresa_logo,
            "puede_restablecer": restablecer_datos.permitido(),
        },
    )


def logo(request):
    """El logo de la empresa. Es público, porque sale en el ingreso; el resto de MEDIA no lo es. Cada
    logo nuevo cambia la dirección (`?v=`), por eso el navegador puede guardarlo."""
    configurada = Configuracion.objects.only("empresa_logo").first()
    archivo = configurada.empresa_logo if configurada else None
    if not archivo:
        raise Http404("La empresa no tiene logo.")
    try:
        abierto = archivo.open("rb")
    except FileNotFoundError as error:
        raise Http404("El archivo no está en el servidor.") from error
    tipo = "image/png" if archivo.name.endswith(".png") else "image/jpeg"
    respuesta = FileResponse(abierto, content_type=tipo)
    respuesta["Cache-Control"] = "public, max-age=86400"
    return respuesta


PALABRA_DE_CONFIRMACION = "BORRAR"


def restablecer(request):
    """Restablecer de fábrica. Solo administrador (`panel/urls.py`) y solo si la instalación lo
    permite; pide escribir BORRAR para que no se haga con un clic suelto."""
    if not restablecer_datos.permitido():
        raise Http404
    error = ""
    if request.method == "POST":
        if request.POST.get("confirmacion", "").strip().upper() == PALABRA_DE_CONFIRMACION:
            restablecer_datos.restablecer(conservar=request.user)
            messages.success(request, "Listo: se borraron los datos de prueba. La app quedó vacía.")
            return redirect("inicio")
        error = f"Escriba {PALABRA_DE_CONFIRMACION} para confirmar."
    return render(
        request,
        "configuracion/restablecer.html",
        {
            "resumen": restablecer_datos.resumen(conservar=request.user),
            "palabra": PALABRA_DE_CONFIRMACION,
            "error": error,
        },
    )
