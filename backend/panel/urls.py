from django.contrib.auth.views import LogoutView
from django.urls import path
from django.utils.module_loading import import_string

from configuracion import views as vistas_configuracion
from panel import descarga, views
from panel.roles import ADMINISTRADOR, FACTURACION, requiere_rol
from panel.secciones import SECCIONES


def _ruta_de_seccion(seccion):
    if seccion.disponible:
        vista, argumentos = import_string(seccion.vista), {}
    else:
        vista, argumentos = views.no_disponible, {"clave": seccion.clave}
    return path(seccion.ruta, requiere_rol(*seccion.roles)(vista), argumentos, name=seccion.clave)


urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("ingresar/", views.Ingreso.as_view(), name="ingresar"),
    # LogoutView de Django 5 solo acepta POST: un enlace o una precarga no cierran la sesión.
    path("salir/", LogoutView.as_view(), name="salir"),
    path("estilos/", views.estilos, name="estilos"),
    # Públicas: el conductor las abre en su celular antes de tener la app.
    path("app/", descarga.descargar_app, name="descargar_app"),
    path("app/archivo/<str:nombre>", descarga.archivo_app, name="archivo_app"),
    path(
        "alertas/<int:pk>/resolver/",
        views.resolver_alerta_desde_tablero,
        name="resolver_alerta",
    ),
    path(
        "configuracion/restablecer/",
        requiere_rol(ADMINISTRADOR)(vistas_configuracion.restablecer),
        name="restablecer",
    ),
    path(
        "configuracion/logo/",
        requiere_rol(ADMINISTRADOR, FACTURACION)(vistas_configuracion.logo),
        name="logo_empresa",
    ),
    *[_ruta_de_seccion(s) for s in SECCIONES],
]
