"""Logo de la empresa: lo sube el administrador en Configuración y sale en el menú, en el
ingreso y en la orden de facturación."""
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from configuracion.formularios import TAMANO_MAXIMO_LOGO
from configuracion.models import Configuracion, HistorialConfiguracion, configuracion_vigente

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


def test_el_ingreso_y_el_menu_muestran_el_logo_y_el_nombre(client, admin, crear_usuario):
    subir(client, empresa_nombre="Grúas del Valle S.A.S.")
    client.force_login(crear_usuario("logistica"))
    menu = client.get("/").content.decode()
    client.logout()
    ingreso = client.get("/ingresar/").content.decode()
    for html, clase in ((menu, "empresa--menu"), (ingreso, "empresa--acceso")):
        assert f'class="empresa {clase}"' in html
        assert "Grúas del Valle S.A.S." in html
        assert 'src="/configuracion/logo/?v=' in html
        assert ">Arribo</" in html


def test_el_logo_se_ve_sin_ingresar_pero_la_configuracion_no(client, admin):
    """Sale en el ingreso (decisión del dueño): es lo único de la configuración que es público."""
    subir(client)
    client.logout()
    respuesta = client.get("/configuracion/logo/")
    assert respuesta.status_code == 200
    assert "max-age" in respuesta["Cache-Control"]
    assert client.get(RUTA).status_code == 302


def test_con_solo_el_nombre_sale_sin_imagen(client, admin):
    client.post(RUTA, datos_validos(empresa_nombre="Grúas del Valle S.A.S."))
    client.logout()
    ingreso = client.get("/ingresar/").content.decode()
    assert "Grúas del Valle S.A.S." in ingreso
    assert "<img" not in ingreso


def test_una_instalacion_nueva_muestra_solo_arribo_y_no_crea_la_configuracion(client):
    Configuracion.objects.all().delete()
    ingreso = client.get("/ingresar/").content.decode()
    assert 'class="empresa' not in ingreso
    assert ">Arribo</" in ingreso
    assert client.get("/configuracion/logo/").status_code == 404
    assert not Configuracion.objects.exists()
