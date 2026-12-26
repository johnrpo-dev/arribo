"""El PDF de la cuenta de cobro: sale de la misma plantilla, solo de la cuenta ya generada, con los
mismos permisos que la pantalla, y si el equipo no puede crearlo se dice y se imprime como antes."""
import re
import subprocess
from pathlib import Path
from urllib.parse import unquote

import pytest
from django.core.files.base import ContentFile
from django.core.management import CommandError, call_command

from cobros import pdf
from configuracion.models import configuracion_vigente

from .test_cuenta_de_cobro import armar_por_pantalla, con_cuenta, configurar  # noqa: F401

pytestmark = pytest.mark.django_db

PNG = b"\x89PNG\r\n\x1a\n"


@pytest.fixture
def paginas(monkeypatch):
    """Las páginas que se mandan a convertir, sin abrir el navegador."""
    recibidas = []

    def convertir(html):
        recibidas.append(html)
        return b"%PDF-1.4 de prueba"

    monkeypatch.setattr(pdf, "crear_pdf", convertir)
    return recibidas


@pytest.fixture
def emitida(client, con_cuenta, por_facturar):  # noqa: F811 - fixture importado
    linea = por_facturar()
    client.post(f"/cobros/{linea.pk}/cuenta/")
    return linea


def test_la_cuenta_generada_se_descarga_con_un_nombre_que_dice_de_quien_es(
    client, emitida, paginas, cliente
):
    respuesta = client.get(f"/cobros/{emitida.pk}/orden/pdf/")
    assert respuesta.status_code == 200
    assert respuesta["Content-Type"] == "application/pdf"
    assert respuesta["Cache-Control"] == "no-store"
    assert respuesta.content.startswith(b"%PDF-")
    disposicion = unquote(respuesta["Content-Disposition"])
    assert disposicion.startswith("attachment")
    assert f"{cliente.nombre} AAA001 CC-001.pdf" in disposicion


def test_el_pdf_es_la_misma_cuenta_sin_red_ni_scripts_ni_avisos(
    client, emitida, paginas, settings, tmp_path
):
    settings.MEDIA_ROOT = tmp_path
    configuracion_vigente().empresa_logo.save("logo.png", ContentFile(PNG))
    # Recién generada queda un aviso pendiente de mostrar ("Cuenta … generada"): no va en el PDF.
    client.get(f"/cobros/{emitida.pk}/orden/pdf/")
    (html,) = paginas
    for dato in ("<h1>Cuenta de cobro CC-001</h1>", "Grúas del Valle", "$ 180.000",
                 "Bancolombia ahorros 123-456789-00", "No es una factura"):
        assert dato in html
    assert 'src="data:image/png;base64,' in html
    assert "default-src 'none'" in html
    assert "<script" not in html
    assert "<link" not in html
    assert not re.search(r'src="(?!data:)', html)
    assert "generada." not in html
    assert "wa.me" not in html
    # El aviso sigue ahí para la pantalla.
    assert "CC-001 generada" in client.get(f"/cobros/{emitida.pk}/orden/").content.decode()


def test_un_borrador_no_sale_en_pdf(client, con_cuenta, por_facturar, paginas):  # noqa: F811
    linea = por_facturar()
    assert client.get(f"/cobros/{linea.pk}/orden/pdf/?iva=no").status_code == 404
    assert paginas == []


def test_la_cuenta_de_una_relacion_tambien_sale_en_pdf(
    client, con_cuenta, por_facturar, cliente, paginas  # noqa: F811
):
    linea = por_facturar()
    relacion = armar_por_pantalla(client, cliente)
    client.post(f"/cobros/relaciones/{relacion.pk}/cuenta/")
    respuesta = client.get(f"/cobros/{linea.pk}/orden/pdf/", follow=True)
    assert respuesta.redirect_chain == [(f"/cobros/relaciones/{relacion.pk}/orden/pdf/", 302)]
    assert respuesta.content.startswith(b"%PDF-")


def test_quien_no_ve_valores_ni_logistica_descargan_el_pdf(
    client, emitida, paginas, crear_usuario
):
    configurar(ven_valores_facturacion=False)
    assert client.get(f"/cobros/{emitida.pk}/orden/pdf/").status_code == 403
    client.force_login(crear_usuario("logistica"))
    assert client.get(f"/cobros/{emitida.pk}/orden/pdf/").status_code == 403
    assert paginas == []


def test_si_no_se_puede_crear_el_pdf_lo_dice(client, emitida, settings):
    settings.ARRIBO_NAVEGADOR_PDF = "C:/no/existe.exe"
    respuesta = client.get(f"/cobros/{emitida.pk}/orden/pdf/")
    assert respuesta.status_code == 503
    assert "No se encontró Chrome ni Edge" in respuesta.content.decode()


def test_la_pantalla_ofrece_descargar_y_abrir_el_chat_de_quien_paga(client, emitida, cliente):
    cliente.telefonos.create(numero="3001234567")
    html = client.get(f"/cobros/{emitida.pk}/orden/").content.decode()
    assert "Descargar PDF y abrir WhatsApp de 3001234567" in html
    assert f'data-pdf="/cobros/{emitida.pk}/orden/pdf/"' in html
    assert f'data-nombre="{cliente.nombre} AAA001 CC-001.pdf"' in html
    assert 'data-guardar=""' in html
    assert "cuenta-pdf.js" in html


def test_el_nombre_del_archivo_no_lleva_simbolos_que_windows_rechaza():
    nombre = pdf.nombre_de_archivo('Pérez / Hijos: "La 80"\n', ["B/12"], "CC-001")
    assert nombre == "Pérez Hijos La 80 B 12 CC-001.pdf"
    largo = pdf.nombre_de_archivo("x" * 300, ["ABC123"], "CC-001")
    assert len(largo) < 110
    assert largo.endswith(" ABC123 CC-001.pdf")


@pytest.mark.parametrize(
    ("vehiculos", "nombre"),
    [
        (["ABC123"], "Marleny ABC123 CC-001.pdf"),
        (["ABC123", "ABC123"], "Marleny ABC123 CC-001.pdf"),
        (["ABC123", "XYZ789"], "Marleny 2 vehículos CC-001.pdf"),
        ([""], "Marleny CC-001.pdf"),
    ],
)
def test_el_nombre_dice_cliente_vehiculo_y_cuenta(vehiculos, nombre):
    assert pdf.nombre_de_archivo("Marleny", vehiculos, "CC-001") == nombre


# --- El navegador que convierte ------------------------------------------------------------------


def test_si_el_navegador_termina_sin_dejar_el_pdf_es_un_error(monkeypatch):
    monkeypatch.setattr(pdf, "buscar_navegador", lambda: "navegador")
    monkeypatch.setattr(pdf.subprocess, "run", lambda *a, **k: None)
    with pytest.raises(pdf.PdfNoDisponible, match="no entregó"):
        pdf.crear_pdf("<p>x</p>")


def test_si_tarda_demasiado_es_un_error_y_no_queda_nada_en_el_disco(monkeypatch):
    carpetas = []

    def tarda(orden, **opciones):
        carpetas.append(next(Path(o.split("=", 1)[1]).parent for o in orden if "print-to" in o))
        raise subprocess.TimeoutExpired(orden, opciones["timeout"])

    monkeypatch.setattr(pdf, "buscar_navegador", lambda: "navegador")
    monkeypatch.setattr(pdf.subprocess, "run", tarda)
    with pytest.raises(pdf.PdfNoDisponible, match="demasiado"):
        pdf.crear_pdf("<p>x</p>")
    assert not carpetas[0].exists()


@pytest.mark.skipif(pdf.buscar_navegador() is None, reason="Este equipo no tiene Chrome ni Edge")
def test_conversion_real_con_el_navegador_del_equipo(client, emitida):
    respuesta = client.get(f"/cobros/{emitida.pk}/orden/pdf/")
    assert respuesta.status_code == 200
    assert respuesta.content.startswith(b"%PDF-")
    assert len(re.findall(rb"/Type\s*/Page\b", respuesta.content)) == 1


@pytest.mark.parametrize("en_contenedor", [True, False])
def test_el_aislamiento_del_navegador_solo_se_quita_dentro_del_servidor(
    monkeypatch, settings, en_contenedor
):
    ordenes = []
    settings.ARRIBO_NAVEGADOR_EN_CONTENEDOR = en_contenedor
    monkeypatch.setattr(pdf, "buscar_navegador", lambda: "navegador")
    monkeypatch.setattr(pdf.subprocess, "run", lambda orden, **k: ordenes.append(orden))
    with pytest.raises(pdf.PdfNoDisponible):
        pdf.crear_pdf("<p>x</p>")
    assert ("--no-sandbox" in ordenes[0]) is en_contenedor


def test_comprobar_pdf_dice_si_funciona_o_por_que_no(monkeypatch, capsys, paginas):
    call_command("comprobar_pdf")
    assert "El PDF funciona" in capsys.readouterr().out

    def falla(html):
        raise pdf.PdfNoDisponible("No hay navegador.")

    monkeypatch.setattr(pdf, "crear_pdf", falla)
    with pytest.raises(CommandError, match="No hay navegador"):
        call_command("comprobar_pdf")
