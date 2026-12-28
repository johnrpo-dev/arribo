"""Cambiar el vehículo de un servicio desde el panel, contra PostgreSQL: el pedido no estaba alistado
en el concesionario y sale otro (reglas en `nucleo/cambio_vehiculo.py`)."""
import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from alertas.models import Alerta, TipoAlerta
from api.models import NotificacionPush, TokenDispositivo
from clientes.models import TipoCliente
from nucleo.cambio_vehiculo import CambioDeVehiculoNoPermitido
from nucleo.estados import Estado
from nucleo.identificacion import IdentificacionIncompleta
from nucleo.sincronizacion import Resultado
from nucleo.tipos import TipoServicio
from solicitudes import consultas, operaciones
from solicitudes.cambio_vehiculo import cambiar_vehiculo
from solicitudes.models import (
    CambioInmutable,
    CambioVehiculo,
    EstadoRegistro,
    Servicio,
    Vehiculo,
)
from solicitudes.registro import DatosVehiculo
from tests.conftest import VIN, crear_solicitud, texto_visible

pytestmark = pytest.mark.django_db
E = Estado


@pytest.fixture
def logistica(client, crear_usuario):
    usuario = crear_usuario("logistica")
    client.force_login(usuario)
    return usuario


@pytest.fixture
def cambiar(usuario):
    """Cambia el vehículo del servicio por el de placa NUE001, con lo que se pase distinto."""

    def hacer(servicio, *, placa="NUE001", vin="", numero_bodega="", referencia="", **otros):
        opciones = {
            "actor": usuario,
            "motivo": "No estaba alistado",
            "anterior": "ya_no_va",
            "vehiculo_visto": servicio.vehiculo_id,
        }
        opciones.update(otros)
        datos = DatosVehiculo(
            placa=placa, vin=vin, numero_bodega=numero_bodega, referencia_externa=referencia
        )
        return cambiar_vehiculo(servicio, datos, **opciones)

    return hacer


def ruta(servicio):
    return f"/solicitudes/{servicio.solicitud_id}/servicios/{servicio.pk}/vehiculo/"


def formulario(servicio, **otros):
    datos = {
        "vehiculo_visto": servicio.vehiculo_id,
        "placa": "nue-001",
        "motivo": "No estaba alistado",
        "anterior": "ya_no_va",
    }
    datos.update(otros)
    return datos


# --- El servicio sigue con otro vehículo -------------------------------------------------------


@pytest.mark.parametrize("estado", [E.PENDIENTE_ASIGNAR, E.ASIGNADO, E.EN_CAMINO])
def test_el_servicio_sigue_igual_con_el_vehiculo_nuevo(crear_servicio, cambiar, usuario, estado):
    servicio = crear_servicio(estado)
    Servicio.objects.filter(pk=servicio.pk).update(orden_ronda=3)
    servicio.refresh_from_db()
    antes = (servicio.estado, servicio.conductor_id, servicio.grua_id, servicio.orden_ronda)
    viejo = servicio.vehiculo

    cambio = cambiar(servicio)

    servicio.refresh_from_db()
    assert servicio.vehiculo.placa == "NUE001"
    assert antes == (servicio.estado, servicio.conductor_id, servicio.grua_id, servicio.orden_ronda)
    assert (cambio.anterior, cambio.nuevo) == (viejo, servicio.vehiculo)
    assert (cambio.actor, cambio.motivo) == (usuario, "No estaba alistado")
    assert cambio.servicio_pendiente is None
    assert Servicio.objects.count() == 1


@pytest.mark.parametrize("estado", [E.RECOGIDO, E.ENTREGADO, E.CANCELADO])
def test_desde_recogido_no_se_cambia(crear_servicio, cambiar, estado):
    servicio = crear_servicio(estado)
    with pytest.raises(CambioDeVehiculoNoPermitido):
        cambiar(servicio)
    assert not CambioVehiculo.objects.exists()
    assert not Vehiculo.objects.filter(placa="NUE001").exists()  # no quedó nada a medias


def test_usa_el_vehiculo_ya_guardado_con_esa_placa(crear_servicio, nuevo_vehiculo, cambiar):
    guardado = nuevo_vehiculo(placa="NUE001")
    servicio = crear_servicio(E.ASIGNADO)
    cambiar(servicio)
    assert servicio.vehiculo == guardado


def test_sirve_solo_el_numero_de_bodega(crear_servicio, cambiar):
    servicio = crear_servicio(E.ASIGNADO)
    cambiar(servicio, placa="", numero_bodega="B0012")
    assert servicio.vehiculo.numero_bodega == "B0012"


def test_en_un_desvare_el_nuevo_exige_placa(cliente, crear_servicio, cambiar):
    desvare = crear_solicitud(cliente, tipo=TipoServicio.DESVARE)
    servicio = crear_servicio(E.ASIGNADO, solicitud_de=desvare)
    with pytest.raises(IdentificacionIncompleta):
        cambiar(servicio, placa="", vin=VIN)


def test_no_se_cambia_por_el_mismo(crear_servicio, nuevo_vehiculo, cambiar):
    servicio = crear_servicio(E.ASIGNADO)
    with pytest.raises(CambioDeVehiculoNoPermitido, match="ya tiene"):
        cambiar(servicio, placa=servicio.vehiculo.placa)
    de_bodega = crear_servicio(vehiculo=nuevo_vehiculo(vin="", numero_bodega="B77"))
    with pytest.raises(CambioDeVehiculoNoPermitido, match="ya tiene"):
        cambiar(de_bodega, placa="", numero_bodega="B77")
    assert Vehiculo.objects.filter(numero_bodega="B77").count() == 1


def test_si_ya_esta_en_la_solicitud_dice_en_que_servicio(crear_servicio, cambiar):
    servicio, otro = crear_servicio(E.EN_CAMINO), crear_servicio()
    with pytest.raises(CambioDeVehiculoNoPermitido, match=f"servicio N.º {otro.pk}"):
        cambiar(servicio, placa=otro.vehiculo.placa)


def test_si_otra_persona_ya_lo_cambio_no_se_cambia_dos_veces(crear_servicio, cambiar):
    servicio = crear_servicio(E.ASIGNADO)
    visto = servicio.vehiculo_id
    cambiar(servicio)
    with pytest.raises(CambioDeVehiculoNoPermitido, match="Otra persona"):
        cambiar(servicio, placa="OTR002", vehiculo_visto=visto)
    servicio.refresh_from_db()
    assert servicio.vehiculo.placa == "NUE001"


def test_solo_en_una_solicitud_abierta(cliente, crear_servicio, cambiar):
    borrador = crear_solicitud(cliente, estado_registro=EstadoRegistro.BORRADOR)
    with pytest.raises(CambioDeVehiculoNoPermitido, match="abierta"):
        cambiar(crear_servicio(solicitud_de=borrador))


# --- El que no salió ---------------------------------------------------------------------------


def test_el_que_no_salio_queda_por_asignar_en_la_misma_solicitud(crear_servicio, cambiar):
    servicio = crear_servicio(E.EN_CAMINO)
    Servicio.objects.filter(pk=servicio.pk).update(referencia_externa="PED-1")
    servicio.refresh_from_db()
    viejo = servicio.vehiculo

    cambio = cambiar(servicio, referencia="PED-2", anterior="queda_pendiente")

    pendiente = cambio.servicio_pendiente
    assert (pendiente.solicitud_id, pendiente.vehiculo) == (servicio.solicitud_id, viejo)
    assert (pendiente.estado, pendiente.conductor) == (E.PENDIENTE_ASIGNAR, None)
    assert pendiente.referencia_externa == cambio.referencia_anterior == "PED-1"
    servicio.refresh_from_db()
    assert servicio.referencia_externa == "PED-2"


def test_con_aseguradora_el_nuevo_exige_su_referencia(cliente, crear_servicio, cambiar):
    cliente.tipo = TipoCliente.ASEGURADORA
    cliente.save()
    servicio = crear_servicio(E.ASIGNADO)
    with pytest.raises(CambioDeVehiculoNoPermitido, match="referencia externa"):
        cambiar(servicio)
    cambiar(servicio, referencia="CASO-9")


def test_el_regreso_lleva_el_mismo_vehiculo_nuevo(crear_servicio, cambiar):
    ida = crear_servicio(E.ASIGNADO)
    regreso = crear_servicio(vehiculo=ida.vehiculo, regreso_de=ida)
    viejo = ida.vehiculo
    with pytest.raises(CambioDeVehiculoNoPermitido, match="en la ida"):
        cambiar(regreso)

    cambio = cambiar(ida, anterior="queda_pendiente")

    regreso.refresh_from_db()
    assert regreso.vehiculo == ida.vehiculo == cambio.nuevo
    regreso_del_pendiente = Servicio.objects.get(regreso_de=cambio.servicio_pendiente)
    assert regreso_del_pendiente.vehiculo == viejo


def test_un_regreso_cancelado_no_se_toca(crear_servicio, cambiar):
    ida = crear_servicio(E.ASIGNADO)
    regreso = crear_servicio(E.CANCELADO, vehiculo=ida.vehiculo, regreso_de=ida)
    cambio = cambiar(ida, anterior="queda_pendiente")
    regreso.refresh_from_db()
    assert regreso.vehiculo == cambio.anterior
    assert not Servicio.objects.filter(regreso_de=cambio.servicio_pendiente).exists()


# --- La novedad y el conductor -----------------------------------------------------------------


def test_la_novedad_queda_resuelta(crear_servicio, cambiar, usuario):
    servicio = crear_servicio(E.EN_CAMINO)
    operaciones.cambiar_estado(servicio, E.NOVEDAD, actor=usuario, motivo="No está alistado")
    cambiar(servicio)
    servicio.refresh_from_db()
    assert (servicio.estado, servicio.estado_previo) == (E.EN_CAMINO, "")
    assert "NUE001" in servicio.eventos.last().motivo


def test_con_novedad_y_el_vehiculo_montado_no_se_cambia(crear_servicio, cambiar):
    with pytest.raises(CambioDeVehiculoNoPermitido, match="antes de Recogido"):
        cambiar(crear_servicio(E.NOVEDAD, previo=E.RECOGIDO))


def test_el_conductor_recibe_un_aviso_y_queda_sin_ver(crear_servicio, cambiar, ana):
    celular, _ = TokenDispositivo.emitir(ana, "celular-de-ana", "Moto G")
    TokenDispositivo.objects.filter(pk=celular.pk).update(push_token="push-ana")
    servicio = crear_servicio(E.ASIGNADO)
    operaciones.marcar_vistos(ana, [servicio.pk])

    cambiar(servicio)

    servicio.refresh_from_db()
    assert servicio.visto_por_conductor_en is None
    aviso = NotificacionPush.objects.get()
    assert (aviso.tipo, aviso.servicio, aviso.dispositivo) == ("cambiado", servicio, celular)
    assert "NUE001" not in aviso.titulo + aviso.cuerpo  # un aviso no lleva datos del vehículo


def test_sin_conductor_no_hay_a_quien_avisar(crear_servicio, cambiar):
    cambiar(crear_servicio())
    assert not NotificacionPush.objects.exists()


def test_recogido_de_quien_no_vio_el_cambio_se_aplica_y_abre_alerta(
    crear_servicio, cambiar, evento_app
):
    """Sin señal, el celular mostraba el vehículo anterior: lo que hizo no se descarta, pero la
    oficina confirma cuál montó. La placa que digitó no se le pone al vehículo nuevo."""
    servicio = crear_servicio(E.EN_CAMINO)
    viejo = servicio.vehiculo
    cambiar(servicio, placa="", numero_bodega="B0012")

    resultado = operaciones.aplicar_evento_del_conductor(
        **evento_app(servicio, E.RECOGIDO, placa="XYZ987")
    )

    servicio.refresh_from_db()
    assert (resultado, servicio.estado) == (Resultado.APLICADO, E.RECOGIDO)
    assert servicio.vehiculo.placa == ""
    alerta = Alerta.objects.get(tipo=TipoAlerta.CAMBIO_SIN_VER)
    assert viejo.placa in alerta.mensaje
    assert "XYZ987" in alerta.mensaje


def test_si_ya_vio_el_cambio_no_hay_alerta(crear_servicio, cambiar, evento_app, ana):
    servicio = crear_servicio(E.EN_CAMINO)
    cambiar(servicio)
    operaciones.marcar_vistos(ana, [servicio.pk])
    operaciones.aplicar_evento_del_conductor(**evento_app(servicio, E.RECOGIDO))
    assert not Alerta.objects.exists()


def test_sin_cambio_de_vehiculo_un_recogido_sin_ver_no_alerta(crear_servicio, evento_app):
    operaciones.aplicar_evento_del_conductor(**evento_app(crear_servicio(E.EN_CAMINO), E.RECOGIDO))
    assert not Alerta.objects.exists()


# --- Historial ---------------------------------------------------------------------------------


def test_el_cambio_es_de_solo_agregar(crear_servicio, cambiar):
    cambio = cambiar(crear_servicio(E.ASIGNADO))
    for intento in (
        cambio.save,
        cambio.delete,
        CambioVehiculo.objects.all().delete,
        lambda: CambioVehiculo.objects.update(motivo="otro"),
    ):
        with pytest.raises(CambioInmutable):
            intento()


@pytest.mark.parametrize("mal", ["mismo", "sin_motivo"])
def test_la_base_exige_otro_vehiculo_y_motivo(crear_servicio, nuevo_vehiculo, usuario, mal):
    servicio = crear_servicio(E.ASIGNADO)
    nuevo = servicio.vehiculo if mal == "mismo" else nuevo_vehiculo()
    restriccion = {"mismo": "cambio_vehiculo_por_otro", "sin_motivo": "cambio_vehiculo_con_motivo"}
    with pytest.raises(IntegrityError, match=restriccion[mal]), transaction.atomic():
        CambioVehiculo.objects.create(
            servicio=servicio,
            anterior=servicio.vehiculo,
            nuevo=nuevo,
            actor=usuario,
            motivo="" if mal == "sin_motivo" else "x",
        )


def test_se_encuentra_la_solicitud_por_el_vehiculo_que_no_salio(crear_servicio, cambiar):
    servicio = crear_servicio(E.ASIGNADO)
    placa = servicio.vehiculo.placa
    cambiar(servicio)
    for texto in (placa, "NUE001"):
        encontradas = consultas.lista("todas", texto)
        assert [s.pk for s in encontradas] == [servicio.solicitud_id]


# --- Pantalla ----------------------------------------------------------------------------------


def test_desde_la_solicitud_se_cambia_y_queda_en_el_historial(
    client, logistica, solicitud, crear_servicio
):
    servicio = crear_servicio(E.EN_CAMINO)
    viejo = servicio.vehiculo.placa
    assert ruta(servicio) in client.get(f"/solicitudes/{solicitud.pk}/").content.decode()
    assert viejo in client.get(ruta(servicio)).content.decode()

    respuesta = client.post(
        ruta(servicio), formulario(servicio, anterior="queda_pendiente"), follow=True
    )

    html = texto_visible(respuesta.content.decode())
    pendiente = Servicio.objects.get(estado=E.PENDIENTE_ASIGNAR)
    assert f"ahora lleva NUE001 en vez de {viejo}" in html
    assert "Vehículos cambiados" in html
    assert "No estaba alistado" in html
    assert f"Quedó en el servicio N.º {pendiente.pk}" in html


def test_la_novedad_ofrece_cambiar_el_vehiculo(client, logistica, solicitud, crear_servicio):
    servicio = crear_servicio(E.NOVEDAD)
    html = client.get(f"/solicitudes/{solicitud.pk}/").content.decode()
    assert html.count(ruta(servicio)) == 2  # en la novedad y en la tabla de servicios


@pytest.mark.parametrize(
    ("estado", "previo"), [(E.RECOGIDO, None), (E.ENTREGADO, None), (E.NOVEDAD, E.RECOGIDO)]
)
def test_ya_montado_no_se_ofrece(client, logistica, solicitud, crear_servicio, estado, previo):
    servicio = crear_servicio(estado, previo=previo)
    assert ruta(servicio) not in client.get(f"/solicitudes/{solicitud.pk}/").content.decode()
    respuesta = client.post(ruta(servicio), formulario(servicio), follow=True)
    assert "ya no se puede cambiar" in respuesta.content.decode()
    assert not CambioVehiculo.objects.exists()


@pytest.mark.parametrize(
    ("cambio", "mensaje"),
    [
        ({"motivo": " "}, "Escriba por qué se cambia el vehículo."),
        ({"anterior": ""}, "Elija si queda pendiente o ya no va."),
        ({"placa": "", "marca": "Mazda"}, "Escriba la placa, el VIN o el número de bodega"),
        ({"placa": ""}, "Escriba la placa, el VIN o el número de bodega"),
        ({"placa": "", "vin": "123"}, "17"),
    ],
)
def test_lo_que_falta_se_dice_y_no_se_guarda(client, logistica, crear_servicio, cambio, mensaje):
    servicio = crear_servicio(E.ASIGNADO)
    respuesta = client.post(ruta(servicio), formulario(servicio, **cambio))
    assert mensaje in respuesta.content.decode()
    assert not CambioVehiculo.objects.exists()


def test_todo_lo_que_falta_se_dice_de_una_vez(client, logistica, crear_servicio):
    servicio = crear_servicio(E.ASIGNADO)
    respuesta = client.post(ruta(servicio), {"vehiculo_visto": servicio.vehiculo_id})
    assert set(respuesta.context["formulario"].errors) == {"placa", "motivo", "anterior"}


def test_un_vehiculo_activo_en_otra_solicitud_se_advierte_una_vez(
    client, logistica, cliente, crear_servicio
):
    servicio = crear_servicio(E.ASIGNADO)
    otro = crear_servicio(solicitud_de=crear_solicitud(cliente))
    datos = formulario(servicio, placa=otro.vehiculo.placa)

    respuesta = client.post(ruta(servicio), datos)
    assert f"solicitud {otro.solicitud_id}" in texto_visible(respuesta.content.decode())
    assert not CambioVehiculo.objects.exists()

    firma = respuesta.context["firma_duplicados"]
    client.post(ruta(servicio), datos | {"duplicados_confirmados": firma})
    servicio.refresh_from_db()
    assert servicio.vehiculo == otro.vehiculo


def test_un_numero_de_bodega_repetido_en_la_solicitud_se_advierte(
    client, logistica, crear_servicio, nuevo_vehiculo
):
    servicio = crear_servicio(E.ASIGNADO)
    crear_servicio(vehiculo=nuevo_vehiculo(vin="", numero_bodega="B0012"))
    respuesta = client.post(
        ruta(servicio), formulario(servicio, placa="", numero_bodega="b0012")
    )
    assert "esta misma solicitud" in respuesta.content.decode()
    assert not CambioVehiculo.objects.exists()


def test_facturacion_no_cambia_vehiculos(client, crear_usuario, crear_servicio):
    servicio = crear_servicio(E.ASIGNADO)
    client.force_login(crear_usuario("facturacion"))
    assert client.post(ruta(servicio), formulario(servicio)).status_code == 403


def test_no_se_cambia_por_la_ruta_de_otra_solicitud(client, logistica, cliente, crear_servicio):
    servicio = crear_servicio(E.ASIGNADO)
    ajena = crear_solicitud(cliente)
    malo = f"/solicitudes/{ajena.pk}/servicios/{servicio.pk}/vehiculo/"
    assert client.post(malo, formulario(servicio)).status_code == 404


def test_queda_visto_cuando_la_app_baja_la_lista(crear_servicio, cambiar, ana):
    servicio = crear_servicio(E.ASIGNADO)
    cambiar(servicio)
    antes = timezone.now()
    operaciones.marcar_vistos(ana, [servicio.pk])
    servicio.refresh_from_db()
    assert servicio.visto_por_conductor_en >= antes
