"""La carpeta del computador de la oficina: cada cuenta de cobro queda allí en PDF, se encuentra sola
al enviarla y se aparta al anularla. Nada de eso puede impedir generar ni anular la cuenta."""
import subprocess
from types import SimpleNamespace

import pytest

from cobros import carpeta, pdf

from .test_cuenta_de_cobro import armar_por_pantalla, con_cuenta, configurar  # noqa: F401
from .test_pdf_de_la_cuenta import paginas  # noqa: F401

pytestmark = pytest.mark.django_db


@pytest.fixture
def destino(settings, tmp_path, paginas):  # noqa: F811 - fixture importado
    settings.ARRIBO_CARPETA_CUENTAS = str(tmp_path / "Cuentas de cobro")
    return tmp_path / "Cuentas de cobro"


@pytest.fixture
def copiados(monkeypatch):
    """Los archivos que se copian, sin tocar el portapapeles de quien corre las pruebas."""
    lista = []

    def ejecutar(orden, *, env, **_):
        lista.append(env["ARRIBO_ARCHIVO"])
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(carpeta.sys, "platform", "win32")
    monkeypatch.setattr(carpeta.subprocess, "run", ejecutar)
    return lista


def archivos(ruta):
    return sorted(a.name for a in ruta.iterdir() if a.is_file())


def generar(client, linea):
    return client.post(f"/cobros/{linea.pk}/cuenta/", follow=True).content.decode()


def test_al_generar_la_cuenta_el_pdf_queda_en_la_carpeta(
    client, con_cuenta, por_facturar, cliente, destino, copiados  # noqa: F811
):
    generar(client, por_facturar())
    assert archivos(destino) == [f"{cliente.nombre} AAA001 CC-001.pdf"]
    assert copiados == []  # generar no cambia lo que la persona tenga copiado


def test_enviar_deja_copiado_el_pdf_de_esa_cuenta(
    client, con_cuenta, por_facturar, cliente, destino, copiados  # noqa: F811
):
    primera, segunda = por_facturar(), por_facturar()
    generar(client, primera)
    generar(client, segunda)
    cliente.telefonos.create(numero="3001234567")
    pantalla = client.get(f"/cobros/{primera.pk}/orden/").content.decode()
    assert "Enviar por WhatsApp al 3001234567" in pantalla
    assert f'data-guardar="/cobros/{primera.pk}/orden/enviar/"' in pantalla

    datos = client.post(f"/cobros/{primera.pk}/orden/enviar/").json()

    nombre = f"{cliente.nombre} AAA001 CC-001.pdf"
    assert datos == {"nombre": nombre, "carpeta": str(destino), "copiado": True}
    assert copiados == [str(destino / nombre)]


def test_si_borraron_el_archivo_al_enviar_se_vuelve_a_crear(
    client, con_cuenta, por_facturar, destino, copiados  # noqa: F811
):
    linea = por_facturar()
    generar(client, linea)
    for archivo in destino.iterdir():
        archivo.unlink()
    client.post(f"/cobros/{linea.pk}/orden/enviar/")
    assert len(archivos(destino)) == 1


def test_la_cuenta_de_una_relacion_se_guarda_se_envia_y_se_aparta(
    client, con_cuenta, por_facturar, cliente, destino, copiados  # noqa: F811
):
    por_facturar()
    por_facturar()
    relacion = armar_por_pantalla(client, cliente)
    client.post(f"/cobros/relaciones/{relacion.pk}/cuenta/")
    nombre = f"{cliente.nombre} 2 vehículos CC-001.pdf"
    assert archivos(destino) == [nombre]
    datos = client.post(f"/cobros/relaciones/{relacion.pk}/orden/enviar/").json()
    assert datos["nombre"] == nombre
    client.post(f"/cobros/relaciones/{relacion.pk}/anular-cuenta/", {"motivo": "Error"})
    assert archivos(destino) == []
    assert archivos(destino / "Anuladas") == [nombre]


def test_al_anular_solo_se_aparta_el_pdf_de_esa_cuenta(
    client, con_cuenta, por_facturar, cliente, destino  # noqa: F811
):
    primera, segunda = por_facturar(), por_facturar()
    generar(client, primera)
    generar(client, segunda)
    client.post(f"/cobros/{primera.pk}/anular/", {"motivo": ""})
    assert len(archivos(destino)) == 2  # sin motivo no se anuló
    client.post(f"/cobros/{primera.pk}/anular/", {"motivo": "Valor errado"})
    assert archivos(destino) == [f"{cliente.nombre} AAA002 CC-002.pdf"]
    assert archivos(destino / "Anuladas") == [f"{cliente.nombre} AAA001 CC-001.pdf"]


def test_si_no_se_puede_crear_el_pdf_la_cuenta_queda_generada_y_se_avisa(
    client, con_cuenta, por_facturar, destino, monkeypatch  # noqa: F811
):
    def falla(html):
        raise pdf.PdfNoDisponible("Sin navegador.")

    monkeypatch.setattr(pdf, "crear_pdf", falla)
    html = generar(client, por_facturar())
    assert "Cuenta de cobro CC-001 generada." in html
    assert "El PDF no quedó en la carpeta. Sin navegador." in html


def test_si_el_pdf_esta_abierto_lo_dice_y_no_deja_restos(
    client, con_cuenta, por_facturar, destino, copiados, monkeypatch  # noqa: F811
):
    linea = por_facturar()
    generar(client, linea)

    def ocupado(*_):
        raise PermissionError

    monkeypatch.setattr(carpeta.Path, "replace", ocupado)
    respuesta = client.post(f"/cobros/{linea.pk}/orden/enviar/")
    assert respuesta.status_code == 503
    assert "ciérrelo e intente de nuevo" in respuesta.content.decode()
    assert copiados == []
    assert len(archivos(destino)) == 1


def test_desde_otro_computador_se_guarda_pero_no_se_copia(
    client, con_cuenta, por_facturar, destino, copiados  # noqa: F811
):
    linea = por_facturar()
    generar(client, linea)
    datos = client.post(f"/cobros/{linea.pk}/orden/enviar/", REMOTE_ADDR="192.168.1.20").json()
    assert datos["copiado"] is False
    assert copiados == []


def test_si_copiar_tarda_demasiado_no_se_da_por_copiado(monkeypatch, tmp_path):
    def tarda(orden, **opciones):
        raise subprocess.TimeoutExpired(orden, opciones["timeout"])

    monkeypatch.setattr(carpeta.sys, "platform", "win32")
    monkeypatch.setattr(carpeta.subprocess, "run", tarda)
    assert carpeta.copiar(tmp_path / "x.pdf", "127.0.0.1") is False


def test_enviar_exige_post_y_ver_valores(
    client, con_cuenta, por_facturar, destino, copiados, crear_usuario  # noqa: F811
):
    linea = por_facturar()
    generar(client, linea)
    ruta = f"/cobros/{linea.pk}/orden/enviar/"
    assert client.get(ruta).status_code == 405
    configurar(ven_valores_facturacion=False)
    assert client.post(ruta).status_code == 403
    client.force_login(crear_usuario("logistica"))
    assert client.post(ruta).status_code == 403
    assert copiados == []


def test_sin_carpeta_no_se_guarda_nada(client, con_cuenta, por_facturar, paginas):  # noqa: F811
    generar(client, por_facturar())
    assert paginas == []
