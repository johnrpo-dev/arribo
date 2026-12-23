"""Logo de la empresa: lo sube el administrador en Configuración y sale en la orden de facturación."""
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from configuracion.formularios import TAMANO_MAXIMO_LOGO
from configuracion.models import HistorialConfiguracion, configuracion_vigente

from .test_pantalla import RUTA, datos_validos

pytestmark = pytest.mark.django_db

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 40
JPG = b"\xff\xd8\xff" + b"0" * 40


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    return tmp_path


@pytest.fixture
def admin(client, crear_usuario):
    usuario = crear_usuario("administrador")
    client.force_login(usuario)
    return usuario


def subir(client, contenido=PNG, nombre="mi logo.png", **cambios):
    return client.post(
        RUTA, datos_validos(empresa_logo=SimpleUploadedFile(nombre, contenido), **cambios)
    )


@pytest.mark.parametrize(
    ("contenido", "nombre", "extension", "tipo"),
    [
        (PNG, "logo.png", ".png", "image/png"),
        (JPG, "logo.jpeg", ".jpg", "image/jpeg"),
        (JPG, "mal-nombrado.png", ".jpg", "image/jpeg"),
    ],
)
def test_el_logo_se_guarda_segun_su_contenido_y_se_ve(
    client, admin, contenido, nombre, extension, tipo
):
    assert subir(client, contenido, nombre).status_code == 302
    assert configuracion_vigente().empresa_logo.name.endswith(extension)

    respuesta = client.get("/configuracion/logo/")
    assert respuesta["Content-Type"] == tipo
    assert b"".join(respuesta.streaming_content) == contenido
    assert "/configuracion/logo/?v=" in client.get(RUTA).content.decode()


@pytest.mark.parametrize(
    ("contenido", "mensaje"),
    [
        (b"<svg onload='alert(1)'></svg>", "debe ser una imagen PNG o JPG"),
        (b"%PDF-1.7", "debe ser una imagen PNG o JPG"),
        (PNG + b"0" * TAMANO_MAXIMO_LOGO, "pesa más de 5 MB"),
        (b"", "está vacío"),
    ],
)
def test_no_se_guarda_lo_que_no_es_una_imagen_o_pesa_demasiado(client, admin, contenido, mensaje):
    respuesta = subir(client, contenido)
    assert respuesta.status_code == 200
    assert mensaje in respuesta.content.decode()
    assert not configuracion_vigente().empresa_logo


def test_guardar_otra_cosa_conserva_el_logo_y_se_puede_quitar(client, admin):
    subir(client)
    nombre = configuracion_vigente().empresa_logo.name

    client.post(RUTA, datos_validos(minimo_fotos="6"))
    assert configuracion_vigente().empresa_logo.name == nombre

    client.post(RUTA, datos_validos(minimo_fotos="6", **{"empresa_logo-clear": "on"}))
    assert not configuracion_vigente().empresa_logo
    assert client.get("/configuracion/logo/").status_code == 404


def test_cambiar_el_logo_deja_historial(client, admin):
    subir(client)
    subir(client, JPG, "nuevo.jpg")
    cambios = HistorialConfiguracion.objects.filter(campo="empresa_logo")
    assert cambios.count() == 2
    assert {c.usuario for c in cambios} == {admin}


def test_si_falta_el_archivo_del_logo_la_configuracion_abre(client, admin, media):
    subir(client)
    (media / configuracion_vigente().empresa_logo.name).unlink()
    assert client.get(RUTA).status_code == 200
    assert client.get("/configuracion/logo/").status_code == 404


@pytest.mark.parametrize(
    ("rol", "estado"), [("facturacion", 200), ("logistica", 403), ("conductor", 403)]
)
def test_el_logo_lo_ve_quien_usa_la_orden(client, admin, crear_usuario, rol, estado):
    subir(client)
    client.force_login(crear_usuario(rol))
    assert client.get("/configuracion/logo/").status_code == estado
