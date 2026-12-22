"""Página pública para descargar la app del conductor (`/app/`).

No pide sesión: el conductor la abre en su celular antes de tener la app, y sin su PIN la app no
muestra nada. Los buscadores no la indexan.
"""
import segno
from django.http import FileResponse, Http404
from django.shortcuts import render
from django.urls import reverse
from django.utils.safestring import mark_safe
from django.views.decorators.http import require_safe

from api.apk import apk_publicado, ruta_de

TIPO_APK = "application/vnd.android.package-archive"


@require_safe
def descargar_app(request):
    """La versión publicada, el botón, los pasos y un QR con la dirección de esta misma página,
    para abrirla en el celular desde el computador de la oficina o desde un papel impreso."""
    apk = apk_publicado()
    direccion = request.build_absolute_uri(reverse("descargar_app"))
    respuesta = render(request, "panel/descargar_app.html", {
        "apk": apk,
        "tamano": ruta_de(apk).stat().st_size if apk else None,
        "direccion": direccion,
        "qr": _qr(direccion),
    })
    respuesta["X-Robots-Tag"] = "noindex"
    respuesta["Cache-Control"] = "no-cache"
    return respuesta


@require_safe
def archivo_app(request, nombre):
    """El APK publicado. En el servidor esta ruta la entrega Caddy directamente del disco
    (despliegue/Caddyfile): una descarga lenta no ocupa a Django y se puede reanudar. Esta vista
    atiende la misma dirección en desarrollo."""
    apk = apk_publicado()
    if apk is None or nombre != apk.nombre:
        raise Http404("Esa versión de la app no está publicada.")
    return FileResponse(
        ruta_de(apk).open("rb"), as_attachment=True, filename=apk.nombre, content_type=TIPO_APK
    )


def _qr(direccion: str) -> str:
    """El QR como SVG para poner dentro de la página. Corrección media: aguanta un papel gastado."""
    svg = segno.make(direccion, error="m", micro=False).svg_inline(
        scale=6, border=4, dark="#000000", light="#ffffff", omitsize=True
    )
    # Lo genera segno: solo trae los módulos del código, no el texto de la dirección.
    return mark_safe(svg)
