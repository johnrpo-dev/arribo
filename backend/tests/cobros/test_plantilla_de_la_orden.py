"""Una sola plantilla para toda orden de facturación: la de una relación y la de una línea suelta,
con el logo de la empresa. La línea suelta recuerda con qué IVA se facturó."""
from decimal import Decimal

import pytest
from django.core.files.base import ContentFile

from cobros import facturacion, operaciones, relaciones
from configuracion.models import configuracion_vigente
from tests.conftest import texto_visible

from .test_relaciones import armar

pytestmark = pytest.mark.django_db

D = Decimal
PLANTILLA = "cobros/orden.html"


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def facturador(facturacion):
    return facturacion


def orden(linea, **parametros):
    return f"/cobros/{linea.pk}/orden/", parametros


def plantillas(respuesta):
    return [plantilla.name for plantilla in respuesta.templates]


def test_la_relacion_y_la_linea_suelta_salen_con_la_misma_plantilla_y_el_logo(
    client, por_facturar, cliente, facturador
):
    c = configuracion_vigente()
    c.empresa_nombre, c.empresa_nit = "Grúas del Valle S.A.S.", "901000222-3"
    c.empresa_logo.save("logo.png", ContentFile(b"\x89PNG\r\n\x1a\n"))
    relacion = armar(cliente, facturador) if por_facturar() else None
    suelta = por_facturar()

    de_relacion = client.get(f"/cobros/relaciones/{relacion.pk}/orden/")
    de_linea = client.get(*orden(suelta, iva="si"))

    for respuesta in (de_relacion, de_linea):
        assert PLANTILLA in plantillas(respuesta)
        html = respuesta.content.decode()
        assert 'class="orden-logo"' in html
        assert "/configuracion/logo/" in html
        for dato in ("Grúas del Valle S.A.S.", "NIT 901000222-3", "No es una factura",
                     cliente.nombre_para_facturar, "$ 180.000", "IVA 19 %", "$ 214.200"):
            assert dato in html


def test_sin_logo_la_orden_sale_sin_imagen(client, por_facturar, facturador):
    respuesta = client.get(*orden(por_facturar(), iva="si"))
    assert PLANTILLA in plantillas(respuesta)
    assert "<img" not in respuesta.content.decode()


def test_por_facturar_la_linea_ofrece_la_orden_con_iva_y_sin_iva(client, por_facturar, facturador):
    linea = por_facturar()
    html = client.get(f"/cobros/{linea.pk}/").content.decode()
    assert f'href="/cobros/{linea.pk}/orden/?iva=si"' in html
    assert f'href="/cobros/{linea.pk}/orden/?iva=no"' in html

    sin_iva = texto_visible(client.get(*orden(linea, iva="no")).content.decode())
    assert "Sin IVA" in sin_iva
    assert "Total a facturar $ 180.000" in sin_iva


@pytest.mark.parametrize("parametros", [{}, {"iva": "otro"}])
def test_sin_decir_si_lleva_iva_no_sale_la_orden(client, por_facturar, facturador, parametros):
    linea = por_facturar()
    respuesta = client.get(*orden(linea, **parametros), follow=True)
    assert PLANTILLA not in plantillas(respuesta)
    assert "Elija la orden con IVA o sin IVA" in respuesta.content.decode()


@pytest.mark.parametrize(
    ("lleva_iva", "total"), [(True, D("214200")), (False, D("180000"))]
)
def test_facturada_la_orden_sale_con_el_iva_con_que_se_facturo(
    client, por_facturar, facturador, lleva_iva, total
):
    linea = por_facturar()
    facturacion.facturar_linea(linea, "FE-1", total, actor=facturador, lleva_iva=lleva_iva)
    c = configuracion_vigente()
    c.porcentaje_iva = D("5")
    c.save()

    # Lo que diga la dirección no cambia una factura ya hecha.
    contrario = "no" if lleva_iva else "si"
    texto = texto_visible(client.get(*orden(linea, iva=contrario)).content.decode())
    assert "Factura FE-1" in texto
    assert ("IVA 19 %" if lleva_iva else "Sin IVA") in texto
    assert f"Total a facturar {'$ 214.200' if lleva_iva else '$ 180.000'}" in texto


def test_anular_la_factura_vuelve_a_preguntar_el_iva(client, por_facturar, facturador):
    linea = por_facturar()
    facturacion.facturar_linea(linea, "FE-1", D("180000"), actor=facturador, lleva_iva=False)
    operaciones.anular_factura(linea, "Iba con IVA", actor=facturador)
    linea.refresh_from_db()
    assert linea.porcentaje_iva is None
    assert "IVA 19 %" in client.get(*orden(linea, iva="si")).content.decode()


def test_una_linea_de_una_relacion_lleva_a_la_orden_de_la_relacion(
    client, por_facturar, cliente, facturador
):
    linea = por_facturar()
    relacion = armar(cliente, facturador)
    destino = f"/cobros/relaciones/{relacion.pk}/orden/"
    assert client.get(*orden(linea))["Location"] == destino

    facturacion.facturar_relacion(relacion, "FE-7", D("214200"), actor=facturador)
    assert client.get(*orden(linea))["Location"] == destino


def test_de_una_relacion_descartada_la_linea_vuelve_a_tener_su_orden(
    client, por_facturar, cliente, facturador
):
    linea = por_facturar()
    relacion = armar(cliente, facturador)
    relaciones.descartar(relacion, "Mal armada", actor=facturador)

    assert PLANTILLA in plantillas(client.get(*orden(linea, iva="si")))
    descartada = client.get(f"/cobros/relaciones/{relacion.pk}/orden/").content.decode()
    assert "Relación descartada" in descartada


def test_anulada_de_una_relacion_y_facturada_suelta_con_el_mismo_numero_usa_su_propia_orden(
    client, por_facturar, cliente, facturador
):
    linea = por_facturar()
    relacion = armar(cliente, facturador)
    facturacion.facturar_relacion(relacion, "FE-7", D("214200"), actor=facturador)
    operaciones.anular_factura(linea, "Se rehace", actor=facturador)
    facturacion.facturar_linea(linea, "FE-7", D("180000"), actor=facturador, lleva_iva=False)
    assert "Sin IVA" in client.get(*orden(linea)).content.decode()


def test_sin_valor_no_hay_orden(client, por_facturar, facturador):
    linea = por_facturar(valor=None)
    assert "/orden/" not in client.get(f"/cobros/{linea.pk}/").content.decode()
    respuesta = client.get(*orden(linea, iva="si"), follow=True)
    assert "cuando la línea tenga valor" in respuesta.content.decode()


def test_quien_no_ve_valores_no_ve_la_orden_de_la_linea(client, por_facturar, facturador):
    linea = por_facturar()
    c = configuracion_vigente()
    c.ven_valores_facturacion = False
    c.save()
    assert client.get(*orden(linea, iva="si")).status_code == 403
    assert client.post(f"/cobros/{linea.pk}/pagador/", {}).status_code == 403
    assert "/orden/" not in client.get(f"/cobros/{linea.pk}/").content.decode()


def test_los_datos_del_pagador_se_completan_desde_la_linea(client, por_facturar, cliente, facturador):
    linea = por_facturar()
    datos = {
        "razon_social": "Concesionario Los Andes S.A.S.",
        "documento": "900.555.111-6",
        "direccion": "Cra 50 # 10-20",
        "ciudad": "Medellín",
        "correo_facturacion": "no-es-correo",
    }
    mal = client.post(f"/cobros/{linea.pk}/pagador/", datos)
    assert mal.status_code == 200
    cliente.refresh_from_db()
    assert cliente.ciudad == ""

    datos["correo_facturacion"] = "facturas@losandes.example"
    assert client.post(f"/cobros/{linea.pk}/pagador/", datos).status_code == 302
    html = client.get(*orden(linea, iva="si")).content.decode()
    assert "Concesionario Los Andes S.A.S." in html
    assert "Al pagador le falta" not in html
