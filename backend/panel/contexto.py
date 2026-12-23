"""Procesador de contexto: la navegación y el rol del usuario para `base.html`."""
from panel.roles import nombre_de_rol
from panel.secciones import SECCIONES, secciones_para


def seccion_de(nombre: str, ruta: str) -> str:
    """Clave de la sección que se resalta en el menú: la de la página o, en una página interna (el
    detalle de una solicitud, un conductor), la sección a la que pertenece por su dirección."""
    if nombre == "inicio":
        return "tablero"
    if any(s.clave == nombre for s in SECCIONES):
        return nombre
    dentro = [s for s in SECCIONES if ruta.startswith("/" + s.ruta)]
    return max(dentro, key=lambda s: len(s.ruta)).clave if dentro else ""


def navegacion(request):
    usuario = getattr(request, "user", None)
    if usuario is None or not usuario.is_authenticated:
        return {}
    coincidencia = getattr(request, "resolver_match", None)
    nombre = coincidencia.url_name if coincidencia else ""
    return {
        "secciones_visibles": secciones_para(usuario),
        "seccion_actual": seccion_de(nombre, request.path),
        "es_pagina_de_seccion": any(s.clave == nombre for s in SECCIONES),
        "rol_usuario": nombre_de_rol(usuario),
    }
