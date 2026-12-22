"""Resolver una novedad y cancelar un servicio desde el detalle de la solicitud y ver el motivo en el
tablero, contra PostgreSQL. Las reglas son de `nucleo/estados.py`; aquí se prueba que la oficina
tiene con qué aplicarlas."""
import pytest

from nucleo.estados import Estado
from solicitudes import operaciones
from solicitudes.models import EstadoRegistro
from tests.conftest import crear_solicitud

pytestmark = pytest.mark.django_db


@pytest.fixture
def logistica(client, crear_usuario):
    usuario = crear_usuario("logistica")
    client.force_login(usuario)
    return usuario


def con_novedad(servicio, usuario, motivo="El cliente no contesta"):
    operaciones.cambiar_estado(servicio, Estado.NOVEDAD, actor=usuario, motivo=motivo)
    return servicio


def detalle(client, solicitud):
    return client.get(f"/solicitudes/{solicitud.pk}/").content.decode()


def resolver(client, servicio, resolucion):
    ruta = f"/solicitudes/{servicio.solicitud_id}/servicios/{servicio.pk}/novedad/"
    respuesta = client.post(ruta, {"resolucion": resolucion}, follow=True)
    servicio.refresh_from_db()
    return respuesta.content.decode()


def cancelar(client, solicitud, **datos):
    respuesta = client.post(f"/solicitudes/{solicitud.pk}/cancelar/", datos, follow=True)
    return respuesta.content.decode()


def test_la_novedad_muestra_su_motivo_en_la_solicitud_y_en_el_tablero(
    client, logistica, solicitud, crear_servicio
):
    con_novedad(crear_servicio(Estado.EN_CAMINO), logistica)
    assert "El cliente no contesta" in detalle(client, solicitud)
    tablero = client.get("/").content.decode()
    assert "El cliente no contesta" in tablero
    assert f"/solicitudes/{solicitud.pk}/#t-novedades" in tablero


def test_sin_novedad_no_aparece_la_seccion(client, logistica, solicitud, crear_servicio):
    crear_servicio(Estado.EN_CAMINO)
    assert "t-novedades" not in detalle(client, solicitud)


@pytest.mark.parametrize("previo", [Estado.ASIGNADO, Estado.EN_CAMINO, Estado.RECOGIDO])
def test_seguir_con_el_servicio_lo_devuelve_a_donde_iba(client, logistica, crear_servicio, previo):
    servicio = con_novedad(crear_servicio(previo), logistica)
    html = resolver(client, servicio, "reanudar")
    assert servicio.estado == previo
    assert "Novedad resuelta" in html


def test_pasarlo_a_otro_conductor_lo_deja_por_asignar(client, logistica, crear_servicio):
    servicio = con_novedad(crear_servicio(Estado.EN_CAMINO), logistica)
    resolver(client, servicio, "reasignar")
    assert servicio.estado == Estado.PENDIENTE_ASIGNAR
    assert servicio.conductor_id is None


def test_con_el_vehiculo_montado_no_se_pasa_a_otro(client, logistica, solicitud, crear_servicio):
    servicio = con_novedad(crear_servicio(Estado.RECOGIDO), logistica)
    assert 'value="reasignar"' not in detalle(client, solicitud)
    html = resolver(client, servicio, "reasignar")
    assert servicio.estado == Estado.NOVEDAD
    assert "No se resolvió" in html


@pytest.mark.parametrize("resolucion", ["", "cancelar", "otra"])
def test_solo_se_resuelve_con_los_botones(client, logistica, crear_servicio, resolucion):
    servicio = con_novedad(crear_servicio(Estado.EN_CAMINO), logistica)
    resolver(client, servicio, resolucion)
    assert servicio.estado == Estado.NOVEDAD


@pytest.mark.parametrize(
    "estado",
    [Estado.PENDIENTE_ASIGNAR, Estado.ASIGNADO, Estado.EN_CAMINO, Estado.RECOGIDO, Estado.NOVEDAD],
)
def test_cancelar_guarda_quien_y_por_que(client, logistica, solicitud, crear_servicio, estado):
    servicio = crear_servicio(estado)
    cancelar(client, solicitud, servicio=servicio.pk, motivo="El cliente ya no lo necesita")
    servicio.refresh_from_db()
    assert servicio.estado == Estado.CANCELADO
    evento = servicio.eventos.get(destino=Estado.CANCELADO.value)
    assert (evento.actor, evento.motivo) == (logistica, "El cliente ya no lo necesita")


def test_cancelar_exige_motivo(client, logistica, solicitud, crear_servicio):
    servicio = crear_servicio(Estado.ASIGNADO)
    html = cancelar(client, solicitud, servicio=servicio.pk, motivo="  ")
    servicio.refresh_from_db()
    assert servicio.estado == Estado.ASIGNADO
    assert "Escriba por qué se cancela." in html


def test_un_servicio_terminado_no_se_ofrece_ni_se_cancela(
    client, logistica, solicitud, crear_servicio
):
    servicio = crear_servicio(Estado.ENTREGADO)
    assert "t-cancelar" not in detalle(client, solicitud)
    cancelar(client, solicitud, servicio=servicio.pk, motivo="x")
    servicio.refresh_from_db()
    assert servicio.estado == Estado.ENTREGADO


def test_no_se_cancela_el_servicio_de_otra_solicitud(
    client, logistica, cliente, solicitud, crear_servicio
):
    crear_servicio(Estado.ASIGNADO)
    ajeno = crear_servicio(Estado.ASIGNADO, solicitud_de=crear_solicitud(cliente))
    html = cancelar(client, solicitud, servicio=ajeno.pk, motivo="x")
    ajeno.refresh_from_db()
    assert ajeno.estado == Estado.ASIGNADO
    assert "no es de esta solicitud" in html


def test_un_borrador_no_se_cancela_por_aqui(client, logistica, cliente, crear_servicio):
    borrador = crear_solicitud(cliente, estado_registro=EstadoRegistro.BORRADOR)
    servicio = crear_servicio(solicitud_de=borrador)
    assert "t-cancelar" not in detalle(client, borrador)
    cancelar(client, borrador, servicio=servicio.pk, motivo="x")
    servicio.refresh_from_db()
    assert servicio.estado == Estado.PENDIENTE_ASIGNAR


def test_al_cancelar_la_ida_avisa_que_el_regreso_sigue_abierto(
    client, logistica, solicitud, crear_servicio
):
    ida = crear_servicio(Estado.ASIGNADO)
    regreso = crear_servicio(vehiculo=ida.vehiculo, regreso_de=ida)
    html = cancelar(client, solicitud, servicio=ida.pk, motivo="No va")
    regreso.refresh_from_db()
    assert regreso.estado == Estado.PENDIENTE_ASIGNAR
    assert f"Su regreso (N.º {regreso.pk}) sigue abierto" in html


def test_facturacion_no_resuelve_ni_cancela(client, crear_usuario, solicitud, crear_servicio):
    servicio = crear_servicio(Estado.ASIGNADO)
    client.force_login(crear_usuario("facturacion"))
    rutas = (
        f"/solicitudes/{solicitud.pk}/cancelar/",
        f"/solicitudes/{solicitud.pk}/servicios/{servicio.pk}/novedad/",
    )
    assert [client.post(r, {}).status_code for r in rutas] == [403, 403]


def test_el_cancelado_que_ya_tenia_conductor_sale_en_cobros(
    client, logistica, crear_usuario, solicitud, crear_servicio
):
    servicio = crear_servicio(Estado.EN_CAMINO)
    cancelar(client, solicitud, servicio=servicio.pk, motivo="Se arregló solo")
    client.force_login(crear_usuario("facturacion", username="caja"))
    html = client.get("/cobros/?filtro=cancelados").content.decode()
    assert "Se arregló solo" in html
    assert f"/cobros/servicios/{servicio.pk}/cobrable/" in html
