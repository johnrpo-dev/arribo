"""Rediseño del panel (22/12/2026): lo que el diseño promete y se puede romper sin que se note."""
import re
from datetime import date

import pytest

from nucleo.estados import Estado
from panel.contexto import seccion_de
from panel.dueno import rangos_rapidos
from panel.tablero import datos_del_tablero
from solicitudes.models import Servicio
from tests.conftest import VIN, crear_solicitud, texto_visible

pytestmark = pytest.mark.django_db


@pytest.fixture
def logistica(client, crear_usuario):
    usuario = crear_usuario("logistica")
    client.force_login(usuario)
    return usuario


def tarjeta_de(nombre):
    return next(t for t in datos_del_tablero()["conductores"] if t.conductor.nombre == nombre)


def test_solo_una_placa_se_dibuja_como_placa(client, logistica, cliente, nuevo_vehiculo):
    """Un VIN o un número de bodega en amarillo se leería como una placa que no existe."""
    solicitud = crear_solicitud(cliente)
    for datos in ({"placa": "ABC123"}, {"placa": "", "vin": VIN}, {"placa": "", "numero_bodega": "B-77"}):
        Servicio.objects.create(solicitud=solicitud, vehiculo=nuevo_vehiculo(**datos))

    html = client.get("/").content.decode()

    assert '<span class="placa">ABC123</span>' in html
    assert f'<span class="placa placa--otra">{VIN}</span>' in html
    assert '<span class="placa placa--otra">bodega B-77</span>' in html


def test_los_puestos_de_la_grua_dicen_que_vehiculo_va_montado(
    logistica, cliente, crear_servicio, beto, nuevo_vehiculo
):
    solicitud = crear_solicitud(cliente)
    crear_servicio(
        Estado.RECOGIDO, solicitud_de=solicitud, conductor=beto, vehiculo=nuevo_vehiculo(placa="CCC333")
    )
    crear_servicio(
        Estado.EN_CAMINO, solicitud_de=solicitud, conductor=beto, vehiculo=nuevo_vehiculo(placa="DDD444")
    )

    puestos = tarjeta_de("Beto").puestos  # su grúa tiene dos

    assert [p.vehiculo.placa if p else None for p in puestos] == ["CCC333", None]
    assert tarjeta_de("Ana").puestos == [None]  # la de Ana, uno


def test_la_busqueda_queda_por_fuera_de_lo_que_se_recarga_cada_minuto(client, logistica):
    """Si estuviera adentro, la recarga borraría lo que se está escribiendo."""
    html = client.get("/").content.decode()
    assert html.index('id="buscar-solicitud"') < html.index('id="tablero"')
    assert html.index('id="hora-tablero"') < html.index('id="tablero"')
    assert 'hx-select-oob="#hora-tablero"' in html  # la hora sí se actualiza


def test_el_motivo_de_la_novedad_sale_tal_como_se_escribio(
    client, logistica, crear_servicio, monkeypatch
):
    servicio = crear_servicio(Estado.NOVEDAD)
    evento = type("Evento", (), {"motivo": "El portero no deja entrar."})()
    monkeypatch.setattr("solicitudes.consultas.novedades_de", lambda servicios: {servicio.pk: evento})
    assert "no deja entrar. Resolver" in texto_visible(client.get("/").content.decode())


@pytest.mark.parametrize(
    ("nombre", "ruta", "seccion"),
    [
        ("inicio", "/", "tablero"),
        ("solicitudes", "/solicitudes/", "solicitudes"),
        ("nueva_solicitud", "/solicitudes/nueva/", "nueva_solicitud"),
        ("detalle_solicitud", "/solicitudes/8/", "solicitudes"),
        ("relacion_cobro", "/cobros/relaciones/2/", "cobros"),
        ("conductor_personal", "/flota/conductores/1/", "flota"),
        ("estilos", "/estilos/", ""),
    ],
)
def test_el_menu_marca_la_seccion_tambien_en_sus_paginas_internas(nombre, ruta, seccion):
    assert seccion_de(nombre, ruta) == seccion


def test_el_detalle_resalta_solicitudes_sin_decir_que_es_esa_pagina(client, logistica, solicitud):
    html = client.get(f"/solicitudes/{solicitud.pk}/").content.decode()
    assert 'href="/solicitudes/" aria-current="true">Solicitudes</a>' in html
    assert 'href="/solicitudes/" aria-current="page">Solicitudes</a>' in client.get(
        "/solicitudes/"
    ).content.decode()


def test_los_rangos_rapidos_del_dueno():
    assert rangos_rapidos(date(2026, 3, 1)) == [
        ("Hoy", date(2026, 3, 1), date(2026, 3, 1)),
        ("Ayer", date(2026, 2, 28), date(2026, 2, 28)),
        ("Últimos 7 días", date(2026, 2, 23), date(2026, 3, 1)),
        ("Este mes", date(2026, 3, 1), date(2026, 3, 1)),
    ]


def test_un_rango_rapido_se_puede_abrir_y_queda_marcado(client, crear_usuario):
    client.force_login(crear_usuario("administrador"))
    html = client.get("/dueno/").content.decode()
    enlace = html.split('">Últimos 7 días</a>')[0].rsplit('href="', 1)[1].replace("&amp;", "&")
    elegido = client.get("/dueno/" + enlace)
    assert elegido.status_code == 200
    assert 'aria-current="true">Últimos 7 días</a>' in elegido.content.decode()


def test_cada_ayuda_queda_enlazada_con_su_campo(client, crear_usuario):
    """Un lector de pantalla lee la ayuda solo si el campo la nombra en aria-describedby."""
    client.force_login(crear_usuario("administrador"))
    for ruta in ("/solicitudes/nueva/", "/configuracion/", "/flota/usuarios/nuevo/"):
        html = client.get(ruta).content.decode()
        ayudas = re.findall(r'<p class="ayuda" id="([^"]+)"', html)
        assert ayudas, ruta
        for ayuda in ayudas:
            assert re.search(rf'aria-describedby="[^"]*\b{ayuda}\b', html), (ruta, ayuda)
