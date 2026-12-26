"""El Excel con diseño de una relación de cobro, leído de vuelta con openpyxl."""
import io
import struct
import zlib
from datetime import date, datetime
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from nucleo.excel import COLUMNAS_EXCEL, ExcelConDiseno
from nucleo.exportacion import DatosRelacion, Emisor

from .test_exportacion import fila

EMPRESA = Emisor("Grúas del Valle SAS", "901222333-4", "Cra 50 # 10-20", "604 444 5566")


def png(ancho=40, alto=20) -> bytes:
    def bloque(tipo, datos):
        return (struct.pack(">I", len(datos)) + tipo + datos
                + struct.pack(">I", zlib.crc32(tipo + datos)))

    puntos = zlib.compress((b"\0" + b"\xff\xcd\x00" * ancho) * alto)
    return (b"\x89PNG\r\n\x1a\n" + bloque(b"IHDR", struct.pack(">IIBBBBB", ancho, alto, 8, 2, 0, 0, 0))
            + bloque(b"IDAT", puntos) + bloque(b"IEND", b""))


def datos(*filas, **cambios) -> DatosRelacion:
    campos = {
        "numero": 5,
        "pagador": "Seguros Andinos",
        "documento_pagador": "900123456-7",
        "desde": date(2026, 11, 1),
        "hasta": date(2026, 11, 15),
        "numero_factura": "",
        "filas": filas,
        "porcentaje_iva": Decimal(19),
        "nombre_para_facturar": "Seguros Andinos S.A.",
        "emisor": EMPRESA,
    }
    return DatosRelacion(**(campos | cambios))


def abrir(relacion):
    hoja = load_workbook(io.BytesIO(ExcelConDiseno().exportar(relacion))).active
    return hoja


def textos(hoja) -> list[str]:
    return [str(c.value) for f in hoja.iter_rows() for c in f if c.value is not None]


def tabla(hoja) -> tuple[list[str], int]:
    """Los títulos de la tabla y el número de la fila donde están."""
    for f in hoja.iter_rows():
        if f[0].value == "Servicio":
            return [c.value for c in f], f[0].row
    raise AssertionError("sin tabla")


def valor_de(hoja, etiqueta) -> list:
    """Lo que hay a la derecha de cada celda con esa etiqueta."""
    return [
        hoja.cell(c.row, c.column + 1).value
        for f in hoja.iter_rows() for c in f if c.value == etiqueta
    ]


def test_el_encabezado_trae_la_empresa_el_pagador_y_el_periodo():
    todo = textos(abrir(datos(fila(), numero_factura="FE-300")))
    for esperado in (
        "Grúas del Valle SAS", "NIT 901222333-4", "Cra 50 # 10-20", "Tel. 604 444 5566",
        "Relación de cobro N.º 5", "Servicios del 01/11/2026 al 15/11/2026", "Factura FE-300",
        "Seguros Andinos S.A.", "900123456-7",
    ):
        assert esperado in todo
    assert any("No es una factura" in t for t in todo)


def test_fechas_y_valores_son_fechas_y_numeros_de_verdad():
    hoja = abrir(datos(fila(), fila(servicio=42, valor=Decimal("95000.50"))))
    titulos, n = tabla(hoja)
    assert hoja.cell(n + 1, titulos.index("Fecha") + 1).value == datetime(2026, 11, 3)
    assert hoja.cell(n + 1, titulos.index("Valor") + 1).value == 180000
    assert hoja.cell(n + 2, titulos.index("Valor") + 1).value == 95000.5
    # Con centavos en un valor, se muestran en todos.
    assert hoja.cell(n + 1, titulos.index("Valor") + 1).number_format == '"$" #,##0.00'


def test_el_subtotal_el_iva_y_el_total_son_los_de_la_liquidacion_arriba_y_abajo():
    relacion = datos(fila(), fila(servicio=42, valor=Decimal(95000)))
    hoja = abrir(relacion)
    cuenta = relacion.liquidacion
    assert valor_de(hoja, "Subtotal") == [float(cuenta.subtotal)] * 2
    assert valor_de(hoja, "IVA 19 %") == [float(cuenta.iva)] * 2
    assert valor_de(hoja, "Total a facturar") == [float(cuenta.total)] * 2
    assert cuenta.total == Decimal(327250)


def test_sin_iva_lo_dice_y_el_total_es_el_subtotal():
    hoja = abrir(datos(fila(), porcentaje_iva=Decimal(0)))
    assert valor_de(hoja, "Sin IVA") == [0, 0]
    assert valor_de(hoja, "Total a facturar") == [180000, 180000]


@pytest.mark.parametrize("malicioso", ['=HYPERLINK("http://x")', "+1", "-1", "@SUM(1)", "http://x.co"])
def test_un_texto_digitado_nunca_queda_como_formula_ni_enlace(malicioso):
    hoja = abrir(
        datos(fila(origen=malicioso), nombre_para_facturar=malicioso, emisor=Emisor(malicioso))
    )
    celdas = [c for f in hoja.iter_rows() for c in f if c.value == malicioso]
    assert len(celdas) == 3
    assert all(c.data_type == "s" and c.hyperlink is None for c in celdas)


def test_caso_vin_y_bodega_solo_salen_si_algun_servicio_los_trae():
    sin_ellos, _ = tabla(abrir(datos(fila(numero_caso=""))))
    assert {"Número de caso", "VIN", "N.º de bodega"}.isdisjoint(sin_ellos)
    completa = datos(fila(), fila(placa="", vin="1HGCM82633A004352", numero_bodega="B-7"))
    con_ellos, n = tabla(abrir(completa))
    assert con_ellos == [c.titulo for c in COLUMNAS_EXCEL]
    assert abrir(completa).cell(n + 1, con_ellos.index("VIN") + 1).value == "—"


def test_la_tabla_queda_con_encabezado_fijo_filtros_y_lista_para_imprimir():
    hoja = abrir(datos(fila(), fila(servicio=42)))
    titulos, n = tabla(hoja)
    assert hoja.freeze_panes == f"A{n + 1}"
    # El filtro cubre los dos servicios, no los totales.
    assert hoja.auto_filter.ref == f"A{n}:{hoja.cell(n + 2, len(titulos)).coordinate}"
    assert hoja.page_setup.orientation == "landscape"
    # Una página de ancho (1 es lo que Excel entiende si no se dice) y las que hagan falta de alto.
    assert hoja.sheet_properties.pageSetUpPr.fitToPage
    assert hoja.page_setup.fitToWidth in (None, 1)
    assert hoja.page_setup.fitToHeight == 0
    assert hoja.print_title_rows == f"${n}:${n}"


def test_el_logo_va_en_el_archivo_y_uno_danado_no_impide_descargar():
    con_logo = ExcelConDiseno().exportar(datos(fila(), emisor=Emisor("Grúas", logo=png())))
    assert b"xl/media/image1.png" in con_logo
    for danado in (b"no es imagen", png()[:18], b"\xff\xd8\xff"):
        sin_logo = ExcelConDiseno().exportar(datos(fila(), emisor=Emisor("Grúas", logo=danado)))
        assert b"xl/media" not in sin_logo
        assert load_workbook(io.BytesIO(sin_logo))


def test_una_descartada_lo_advierte():
    assert "DESCARTADA: no se cobra" in textos(abrir(datos(fila(), descartada=True)))
    assert "DESCARTADA: no se cobra" not in textos(abrir(datos(fila())))


def test_una_direccion_larga_tiene_una_fila_mas_alta_para_que_se_lea_completa():
    hoja = abrir(datos(fila(), fila(origen="Carrera 43A # 1-50, " * 8)))
    _, n = tabla(hoja)
    assert hoja.row_dimensions[n + 1].height == 21
    assert hoja.row_dimensions[n + 2].height >= 6 + 15 * 4
