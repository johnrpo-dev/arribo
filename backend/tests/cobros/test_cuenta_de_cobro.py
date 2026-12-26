"""Cuenta de cobro, contra PostgreSQL y por las pantallas: la numera Arribo, no lleva IVA, no repite
número al anular y la de una relación se anula entera."""
import io
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from cobros import facturacion, operaciones
from cobros.models import CuentaDeCobro, HistorialCobro, RelacionCobro
from configuracion.models import DocumentoCobro, FormatoExportacion, configuracion_vigente
from nucleo.cobro import CobroInvalido, EstadoCobro
from nucleo.relacion import EstadoRelacion

from .test_relaciones import NOV_1, NOV_15, armar, estado

pytestmark = pytest.mark.django_db

C, R = EstadoCobro, EstadoRelacion


def configurar(**campos):
    c = configuracion_vigente()
    for nombre, valor in campos.items():
        setattr(c, nombre, valor)
    c.save()


@pytest.fixture
def con_cuenta(facturacion):
    configurar(
        documento_cobro=DocumentoCobro.CUENTA,
        empresa_nombre="Grúas del Valle",
        empresa_nit="1.234.567",
        empresa_datos_pago="Bancolombia ahorros 123-456789-00",
    )
    return facturacion


def armar_por_pantalla(client, cliente) -> RelacionCobro:
    client.post(
        "/cobros/relaciones/armar/", {"pagador": cliente.pk, "desde": NOV_1, "hasta": NOV_15}
    )
    return RelacionCobro.objects.first()


def test_por_defecto_la_empresa_cobra_con_factura(client, por_facturar):
    linea = por_facturar()
    html = client.get(f"/cobros/{linea.pk}/").content.decode()
    assert "Marcar facturada" in html
    assert "cuenta de cobro" not in html.lower()
    client.post(f"/cobros/{linea.pk}/cuenta/")
    assert estado(linea) == C.POR_FACTURAR
    assert not CuentaDeCobro.objects.exists()


def test_generar_la_cuenta_de_una_linea(client, con_cuenta, por_facturar):
    linea = por_facturar()
    html = client.get(f"/cobros/{linea.pk}/").content.decode()
    assert "Generar cuenta de cobro" in html
    assert "Marcar facturada" not in html
    assert "¿Lleva IVA?" not in html
    borrador = client.get(f"/cobros/{linea.pk}/orden/?iva=no").content.decode()
    assert "Borrador sin número" in borrador

    client.post(f"/cobros/{linea.pk}/cuenta/")

    linea.refresh_from_db()
    assert (linea.estado, linea.numero_factura) == (C.FACTURADO, "CC-001")
    cuenta = CuentaDeCobro.objects.get()
    assert (cuenta.total, cuenta.emitida_por) == (Decimal(180000), con_cuenta)
    documento = client.get(f"/cobros/{linea.pk}/orden/").content.decode()
    assert "<h1>Cuenta de cobro CC-001</h1>" in documento
    assert "Bancolombia ahorros 123-456789-00" in documento
    assert "No es una factura" in documento
    assert "$ 180.000" in documento
    for ajeno in ("IVA", "Subtotal", "programa de facturación", "Borrador"):
        assert ajeno not in documento
    client.post(f"/cobros/{linea.pk}/pagar/")
    assert estado(linea) == C.PAGADO


def test_un_numero_anulado_no_se_repite(client, con_cuenta, por_facturar):
    linea = por_facturar()
    client.post(f"/cobros/{linea.pk}/cuenta/")
    client.post(f"/cobros/{linea.pk}/anular/", {"motivo": "Valor errado"})
    assert estado(linea) == C.POR_FACTURAR
    client.post(f"/cobros/{linea.pk}/cuenta/")
    linea.refresh_from_db()
    assert linea.numero_factura == "CC-002"
    anulada = HistorialCobro.objects.get(accion="factura_anulada")
    assert (anulada.numero_factura, anulada.motivo) == ("CC-001", "Valor errado")


def test_generarla_dos_veces_no_gasta_otro_numero(client, con_cuenta, por_facturar):
    linea = por_facturar()
    client.post(f"/cobros/{linea.pk}/cuenta/")
    client.post(f"/cobros/{linea.pk}/cuenta/")
    assert CuentaDeCobro.objects.count() == 1


def test_sin_los_datos_de_la_empresa_no_se_genera(client, con_cuenta, por_facturar):
    configurar(empresa_nit="")
    linea = por_facturar()
    assert "Falta el NIT o la cédula" in client.get(f"/cobros/{linea.pk}/").content.decode()
    client.post(f"/cobros/{linea.pk}/cuenta/")
    assert estado(linea) == C.POR_FACTURAR
    assert not CuentaDeCobro.objects.exists()


def test_la_relacion_sale_en_una_sola_cuenta_sin_preguntar_el_iva(
    client, con_cuenta, por_facturar, cliente
):
    a, b = por_facturar(), por_facturar()
    previa = client.get(
        "/cobros/relaciones/", {"pagador": cliente.pk, "desde": NOV_1, "hasta": NOV_15}
    ).content.decode()
    assert "Armar la relación" in previa
    assert "¿Lleva IVA?" not in previa
    relacion = armar_por_pantalla(client, cliente)
    assert relacion.porcentaje_iva == 0
    assert "Generar cuenta de cobro" in client.get(
        f"/cobros/relaciones/{relacion.pk}/"
    ).content.decode()

    client.post(f"/cobros/relaciones/{relacion.pk}/cuenta/")

    relacion.refresh_from_db()
    assert (relacion.estado, relacion.numero_factura) == (R.FACTURADA, "CC-001")
    for linea in (a, b):
        linea.refresh_from_db()
        assert (linea.estado, linea.numero_factura) == (C.FACTURADO, "CC-001")
    assert CuentaDeCobro.objects.get().total == Decimal(360000)
    documento = client.get(f"/cobros/relaciones/{relacion.pk}/orden/").content.decode()
    assert "Cuenta de cobro CC-001" in documento
    assert "$ 360.000" in documento


def test_la_cuenta_de_una_relacion_se_anula_entera(client, con_cuenta, por_facturar, cliente):
    a, b = por_facturar(), por_facturar()
    relacion = armar_por_pantalla(client, cliente)
    client.post(f"/cobros/relaciones/{relacion.pk}/cuenta/")

    client.post(f"/cobros/{a.pk}/anular/", {"motivo": "Solo esta"})
    assert estado(a) == C.FACTURADO
    assert "se anula entera" in client.get(f"/cobros/{a.pk}/").content.decode()

    client.post(f"/cobros/relaciones/{relacion.pk}/anular-cuenta/", {"motivo": ""})
    assert estado(a) == C.FACTURADO
    client.post(f"/cobros/relaciones/{relacion.pk}/anular-cuenta/", {"motivo": "Error"})
    relacion.refresh_from_db()
    assert relacion.estado == R.DESCARTADA
    assert "CC-001" in relacion.motivo_descarte
    assert estado(a) == estado(b) == C.POR_FACTURAR
    assert armar_por_pantalla(client, cliente).pk != relacion.pk


def test_con_una_linea_pagada_no_se_anula_nada(client, con_cuenta, por_facturar, cliente):
    a, b = por_facturar(), por_facturar()
    relacion = armar_por_pantalla(client, cliente)
    client.post(f"/cobros/relaciones/{relacion.pk}/cuenta/")
    operaciones.pagar(b, actor=con_cuenta)
    client.post(f"/cobros/relaciones/{relacion.pk}/anular-cuenta/", {"motivo": "Error"})
    relacion.refresh_from_db()
    assert relacion.estado == R.FACTURADA
    assert estado(a) == C.FACTURADO


def test_una_relacion_armada_con_iva_no_sale_en_cuenta_de_cobro(
    client, con_cuenta, por_facturar, cliente
):
    linea = por_facturar()
    relacion = armar(cliente, con_cuenta)  # con IVA, como antes de cambiar la configuración
    assert "se armó con IVA" in client.get(f"/cobros/relaciones/{relacion.pk}/").content.decode()
    with pytest.raises(CobroInvalido, match="IVA"):
        facturacion.emitir_cuenta_de_relacion(relacion, actor=con_cuenta)
    assert estado(linea) == C.POR_FACTURAR
    assert not CuentaDeCobro.objects.exists()


def test_volver_a_factura_conserva_las_cuentas_emitidas(client, con_cuenta, por_facturar):
    vieja, nueva = por_facturar(), por_facturar()
    client.post(f"/cobros/{vieja.pk}/cuenta/")
    configurar(documento_cobro=DocumentoCobro.FACTURA)
    assert "Cuenta de cobro CC-001" in client.get(f"/cobros/{vieja.pk}/orden/").content.decode()
    with pytest.raises(CobroInvalido, match="ya está registrada"):
        facturacion.facturar_linea(
            nueva, "cc-001", Decimal(180000), actor=con_cuenta, lleva_iva=False
        )


def test_con_cuenta_de_cobro_no_se_registra_una_factura(con_cuenta, por_facturar):
    linea = por_facturar()
    with pytest.raises(CobroInvalido, match="cuenta de cobro"):
        facturacion.facturar_linea(linea, "FE-1", Decimal(180000), actor=con_cuenta, lleva_iva=False)


def test_un_numero_ya_digitado_como_factura_se_salta(client, por_facturar, con_cuenta):
    vieja, nueva = por_facturar(), por_facturar()
    operaciones.facturar(vieja, "CC-001", actor=con_cuenta)
    client.post(f"/cobros/{nueva.pk}/cuenta/")
    nueva.refresh_from_db()
    assert nueva.numero_factura == "CC-002"


def test_el_excel_dice_cuenta_de_cobro(client, con_cuenta, por_facturar, cliente):
    configurar(formato_exportacion=FormatoExportacion.EXCEL_DISENO)
    por_facturar()
    relacion = armar_por_pantalla(client, cliente)
    client.post(f"/cobros/relaciones/{relacion.pk}/cuenta/")
    archivo = client.get(f"/cobros/relaciones/{relacion.pk}/descargar/").content
    hoja = load_workbook(io.BytesIO(archivo)).active
    textos = [str(c.value) for fila in hoja.iter_rows() for c in fila if c.value is not None]
    assert "Cuenta de cobro CC-001" in textos
    assert "Total a pagar" in textos
    assert not any("electrónica" in t for t in textos)


def test_logistica_no_genera_cuentas(client, con_cuenta, por_facturar, crear_usuario):
    linea = por_facturar()
    client.force_login(crear_usuario("logistica"))
    assert client.post(f"/cobros/{linea.pk}/cuenta/").status_code == 403


# --- Enviar por WhatsApp -----------------------------------------------------------------------


def test_la_cuenta_se_envia_directo_a_quien_paga(
    client, con_cuenta, por_facturar, cliente, otro_cliente
):
    linea = por_facturar()
    solicitud = linea.servicio.solicitud
    solicitud.solicitante = otro_cliente
    solicitud.save(update_fields=["solicitante"])
    cliente.telefonos.create(numero="3001234567")
    cliente.telefonos.create(numero="6044441234")  # un fijo no tiene WhatsApp
    otro_cliente.telefonos.create(numero="3019876543")  # pidió el servicio, pero no paga
    orden = f"/cobros/{linea.pk}/orden/?iva=no"
    assert "wa.me" not in client.get(orden).content.decode()  # el borrador no se envía

    client.post(f"/cobros/{linea.pk}/cuenta/")
    html = client.get(orden).content.decode()
    assert html.count("https://wa.me/573001234567?text=") == 1
    assert "6044441234" not in html
    assert "3019876543" not in html
    assert "CC-001" in html.split("https://wa.me/573001234567?text=")[1].split('"')[0]

    client.post(f"/cobros/{linea.pk}/pagar/")
    pagada = client.get(orden).content.decode()
    assert "ya%20pagado" in pagada.split("https://wa.me/573001234567?text=")[1].split('"')[0]


def test_si_falta_el_celular_se_guarda_y_abre_el_chat(client, con_cuenta, por_facturar, cliente):
    cliente.telefonos.create(numero="300123456")  # le falta un dígito
    linea = por_facturar()
    relacion = armar_por_pantalla(client, cliente)
    client.post(f"/cobros/relaciones/{relacion.pk}/cuenta/")
    orden = f"/cobros/relaciones/{relacion.pk}/orden/"
    html = client.get(orden).content.decode()
    assert "No tiene un celular válido" in html
    assert f'action="/cobros/{linea.pk}/whatsapp/"' in html

    ruta = f"/cobros/{linea.pk}/whatsapp/"
    respuesta = client.post(ruta, {"celular": "+57 300 123 4567", "mensaje": "Hola & chao"})
    assert respuesta.status_code == 302
    assert respuesta["Location"] == "https://wa.me/573001234567?text=Hola%20%26%20chao"
    assert cliente.telefonos.filter(numero="3001234567").count() == 1
    assert "Enviar al 3001234567" in client.get(orden).content.decode()


@pytest.mark.parametrize("celular", ["", "300123456", "6044441234", "abc"])
def test_un_celular_malo_no_se_guarda(client, con_cuenta, por_facturar, cliente, celular):
    linea = por_facturar()
    client.post(f"/cobros/{linea.pk}/cuenta/")
    respuesta = client.post(
        f"/cobros/{linea.pk}/whatsapp/", {"celular": celular, "mensaje": "Hola"}, follow=True
    )
    assert "10 dígitos y empezar por 3" in respuesta.content.decode()
    assert not cliente.telefonos.exists()


def test_quien_no_ve_valores_no_envia_la_cuenta(client, con_cuenta, por_facturar, cliente):
    linea = por_facturar()
    configurar(ven_valores_facturacion=False)
    datos = {"celular": "3001234567", "mensaje": "Hola"}
    assert client.post(f"/cobros/{linea.pk}/whatsapp/", datos).status_code == 403
    assert not cliente.telefonos.exists()


def test_una_orden_de_factura_no_ofrece_whatsapp(client, por_facturar):
    linea = por_facturar()
    assert "wa.me" not in client.get(f"/cobros/{linea.pk}/orden/?iva=no").content.decode()
