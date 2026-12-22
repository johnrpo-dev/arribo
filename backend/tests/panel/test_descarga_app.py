"""La página pública de descarga de la app del conductor (/app/) y el archivo que entrega."""
import re

import pytest

pytestmark = pytest.mark.django_db

APK = "arribo-conductor-1.0.1-2.apk"
CONTENIDO = b"PK\x03\x04 apk de prueba"


@pytest.fixture
def carpeta_app(settings, tmp_path):
    settings.ARRIBO_APP_ROOT = tmp_path
    return tmp_path


@pytest.fixture
def publicada(carpeta_app):
    (carpeta_app / "arribo-conductor-1.0.0-1.apk").write_bytes(b"la anterior")
    (carpeta_app / APK).write_bytes(CONTENIDO)
    return carpeta_app


def test_la_pagina_se_abre_sin_sesion_y_ofrece_la_version_mas_nueva(client, publicada):
    respuesta = client.get("/app/")
    html = respuesta.content.decode()
    assert respuesta.status_code == 200
    assert f'href="/app/archivo/{APK}"' in html
    assert "Versión 1.0.1" in html
    assert "1.0.0" not in html


def test_la_pagina_pide_no_desinstalar_la_anterior(client, publicada):
    """Desinstalar borra la cola: se perderían los toques y las fotos sin enviar."""
    assert "sin desinstalar la anterior" in client.get("/app/").content.decode()


def test_el_qr_lleva_la_direccion_publica_de_la_pagina(client, publicada, monkeypatch, settings):
    import segno

    settings.ALLOWED_HOSTS = ["arribo.ejemplo.co"]
    settings.SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    codificado = []
    original = segno.make
    monkeypatch.setattr(
        segno, "make", lambda texto, **o: codificado.append(texto) or original(texto, **o)
    )
    html = client.get(
        "/app/", HTTP_HOST="arribo.ejemplo.co", HTTP_X_FORWARDED_PROTO="https"
    ).content.decode()
    assert codificado == ["https://arribo.ejemplo.co/app/"]
    assert re.search(r"<svg[^>]*viewBox", html)


def test_la_pagina_no_se_indexa_en_buscadores(client, publicada):
    assert client.get("/app/")["X-Robots-Tag"] == "noindex"


def test_sin_apk_publicado_la_pagina_lo_dice_y_no_ofrece_descarga(client, carpeta_app):
    html = client.get("/app/").content.decode()
    assert "Todavía no hay una versión publicada" in html
    assert "/app/archivo/" not in html


def test_si_la_carpeta_no_existe_la_pagina_tampoco_falla(client, settings, tmp_path):
    settings.ARRIBO_APP_ROOT = tmp_path / "no-existe"
    assert client.get("/app/").status_code == 200


def test_el_archivo_se_descarga_con_el_tipo_que_android_instala(client, publicada):
    respuesta = client.get(f"/app/archivo/{APK}")
    assert respuesta.status_code == 200
    assert b"".join(respuesta.streaming_content) == CONTENIDO
    assert respuesta["Content-Type"] == "application/vnd.android.package-archive"
    assert APK in respuesta["Content-Disposition"]


@pytest.mark.parametrize("nombre", ["notas.txt", "arribo-conductor-9.9.9-9.apk", "..%2Fsecreto.txt"])
def test_solo_se_descarga_el_apk_publicado(client, publicada, nombre):
    (publicada / "notas.txt").write_text("interno")
    (publicada.parent / "secreto.txt").write_text("secreto")
    assert client.get(f"/app/archivo/{nombre}").status_code == 404


def test_el_ingreso_del_panel_lleva_a_la_descarga(client):
    assert 'href="/app/"' in client.get("/ingresar/").content.decode()


def test_flota_lleva_a_la_descarga(client, crear_usuario):
    client.force_login(crear_usuario("administrador"))
    assert 'href="/app/"' in client.get("/flota/").content.decode()
