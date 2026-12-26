"""La relación de cobro en un Excel con diseño, para mandárselo al pagador.

Es otra implementación de `nucleo.exportacion.Exportador`. A diferencia del CSV:
- Lleva el logo y los datos de la empresa, un resumen y la tabla de servicios con encabezado fijo,
  filtros y lista para imprimir (carta horizontal, todas las columnas en una página de ancho).
- Fechas y valores son fechas y números de verdad: se pueden ordenar, filtrar y sumar.
- Los textos se escriben siempre como texto: uno que empiece con "=" nunca corre como fórmula.
- Número de caso, VIN y número de bodega solo salen si algún servicio los trae.

Subtotal, IVA y total son los de `DatosRelacion.liquidacion` (la misma cuenta de la orden de
facturación), no fórmulas: filtrar la tabla no los cambia. No es una factura y así lo dice.
"""
import io
import math
import struct
from collections.abc import Callable
from dataclasses import dataclass

import xlsxwriter
from xlsxwriter.exceptions import XlsxWriterException
from xlsxwriter.image import Image

from nucleo.exportacion import DatosRelacion, Emisor, FilaRelacion
from nucleo.facturacion import etiqueta_iva

OSCURO = "#14161A"
ACENTO = "#FFCD00"
SUAVE = "#F3F4F6"
LINEA = "#D5D9DE"
GRIS = "#5B6470"
ROJO = "#B42318"

PESOS = '"$" #,##0.00'
PESOS_ENTEROS = '"$" #,##0'
FECHA = "dd/mm/yyyy"

FILA_ACENTO = 4
FILA_RESUMEN = 5
FILA_ENCABEZADO = 10
ALTO_LOGO, ANCHO_LOGO = 76, 170  # píxeles


@dataclass(frozen=True)
class Columna:
    titulo: str
    ancho: int
    dato: Callable[[FilaRelacion], object]
    clase: str = "texto"  # texto, centro, fecha o dinero
    opcional: bool = False  # solo sale si algún servicio trae el dato


COLUMNAS_EXCEL = (
    Columna("Servicio", 11, lambda f: f.servicio, "centro"),
    Columna("Fecha", 13, lambda f: f.fecha_servicio, "fecha"),
    Columna("Número de caso", 18, lambda f: f.numero_caso, opcional=True),
    Columna("Tipo", 24, lambda f: f.tipo_servicio),
    Columna("Placa", 11, lambda f: f.placa, "centro"),
    Columna("VIN", 21, lambda f: f.vin, opcional=True),
    Columna("N.º de bodega", 15, lambda f: f.numero_bodega, opcional=True),
    Columna("Vehículo", 20, lambda f: f.vehiculo),
    Columna("Origen", 38, lambda f: f.origen),
    Columna("Destino", 38, lambda f: f.destino),
    Columna("Valor", 18, lambda f: f.valor, "dinero"),
)


class ExcelConDiseno:
    nombre = "Excel con diseño"
    extension = "xlsx"
    tipo_contenido = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    def exportar(self, datos: DatosRelacion) -> bytes:
        salida = io.BytesIO()
        libro = xlsxwriter.Workbook(
            salida,
            {
                "in_memory": True,
                "strings_to_formulas": False,
                "strings_to_urls": False,
                "strings_to_numbers": False,
            },
        )
        libro.set_properties(
            {"title": f"Relación de cobro N.º {datos.numero}", "author": datos.emisor.nombre}
        )
        _Hoja(libro, datos).escribir()
        libro.close()
        return salida.getvalue()


class _Hoja:
    def __init__(self, libro, datos: DatosRelacion):
        self.libro = libro
        self.datos = datos
        self.hoja = libro.add_worksheet(f"Relación {datos.numero}")
        self.columnas = [
            c for c in COLUMNAS_EXCEL if not c.opcional or any(c.dato(f) for f in datos.filas)
        ]
        self.ultima = len(self.columnas) - 1
        self.cuenta = datos.liquidacion
        self.total_a = "Total a pagar" if datos.es_cuenta_de_cobro else "Total a facturar"
        # Con centavos en algún valor, todos los muestran; si no, pesos enteros.
        valores = (self.cuenta.subtotal, self.cuenta.iva, self.cuenta.total,
                   *(f.valor for f in datos.filas))
        enteros = all(v == v.to_integral_value() for v in valores)
        self.pesos = PESOS_ENTEROS if enteros else PESOS

    def formato(self, **propiedades):
        return self.libro.add_format(
            {"font_name": "Calibri", "font_size": 11, "valign": "vcenter", "font_color": OSCURO}
            | propiedades
        )

    def escribir(self):
        self._pagina()
        self._encabezado()
        self._resumen()
        self._totales(self._tabla())

    def _pagina(self):
        hoja = self.hoja
        hoja.hide_gridlines(2)
        hoja.set_landscape()
        hoja.set_paper(1)  # carta
        hoja.set_margins(left=0.4, right=0.4, top=0.5, bottom=0.6)
        hoja.fit_to_pages(1, 0)
        hoja.repeat_rows(FILA_ENCABEZADO)
        hoja.set_footer(f"&L&8Relación de cobro N.º {self.datos.numero}&R&8Página &P de &N")
        hoja.freeze_panes(FILA_ENCABEZADO + 1, 0)
        for i, columna in enumerate(self.columnas):
            hoja.set_column(i, i, columna.ancho)

    def _encabezado(self):
        hoja, datos, emisor = self.hoja, self.datos, self.datos.emisor
        for fila, alto in enumerate((26, 17, 17, 17, 6)):
            hoja.set_row(fila, alto)
        inicio = 2 if self._logo(emisor) else 0
        fin = self.ultima - 3
        lineas = [
            emisor.nombre,
            f"NIT {emisor.nit}" if emisor.nit else "",
            emisor.direccion,
            f"Tel. {emisor.telefono}" if emisor.telefono else "",
        ]
        for fila, texto in enumerate(lineas):
            estilo = {"bold": True, "font_size": 15} if fila == 0 else {"font_color": GRIS}
            hoja.merge_range(fila, inicio, fila, fin, texto, self.formato(**estilo))
        periodo = f"{datos.desde:%d/%m/%Y}"
        if datos.desde != datos.hasta:
            periodo = f"{periodo} al {datos.hasta:%d/%m/%Y}"
        documento = "Cuenta de cobro" if datos.es_cuenta_de_cobro else "Factura"
        derecha = [
            (f"Relación de cobro N.º {datos.numero}", {"bold": True, "font_size": 18}),
            (f"Servicios del {periodo}", {"font_color": GRIS}),
            (f"{documento} {datos.numero_factura}" if datos.numero_factura else "", {"bold": True}),
            ("DESCARTADA: no se cobra" if datos.descartada else "",
             {"bold": True, "font_color": ROJO}),
        ]
        for fila, (texto, estilo) in enumerate(derecha):
            hoja.merge_range(fila, fin + 1, fila, self.ultima, texto,
                             self.formato(align="right", **estilo))
        franja = self.formato(bottom=5, bottom_color=ACENTO)
        for i in range(self.ultima + 1):
            hoja.write_blank(FILA_ACENTO, i, None, franja)

    def _logo(self, emisor: Emisor) -> bool:
        """Pone el logo ajustado a su espacio. Uno que no se pueda leer no impide el archivo."""
        if not emisor.logo:
            return False
        try:
            imagen = Image(io.BytesIO(emisor.logo))
            # Excel dibuja según los puntos por pulgada de la imagen; aquí se piden píxeles.
            ancho = imagen.width * 96 / (imagen.x_dpi or 96)
            alto = imagen.height * 96 / (imagen.y_dpi or 96)
            escala = min(ALTO_LOGO / alto, ANCHO_LOGO / ancho)
            self.hoja.insert_image(
                0, 0, "logo",
                {"image_data": io.BytesIO(emisor.logo), "x_scale": escala, "y_scale": escala,
                 "x_offset": 2, "y_offset": 4, "object_position": 3,
                 "description": f"Logo de {emisor.nombre}"},
            )
        except (XlsxWriterException, struct.error, ValueError, ZeroDivisionError, IndexError):
            return False
        return True

    def _resumen(self):
        datos, cuenta = self.datos, self.cuenta
        etiqueta = self.formato(font_color=GRIS, bg_color=SUAVE, indent=1)
        fondo = self.formato(bg_color=SUAVE)
        numero = {"bg_color": SUAVE, "align": "right", "indent": 1}
        izquierda = [
            ("Cobrar a" if datos.es_cuenta_de_cobro else "Facturar a", datos.nombre_para_facturar or datos.pagador, {"bold": True}),
            ("Cédula o NIT", datos.documento_pagador or "—", {}),
            ("Servicios", str(len(datos.filas)), {}),
            ("", "", {}),
        ]
        derecha = [
            ("Subtotal", cuenta.subtotal, {}),
            (etiqueta_iva(cuenta.porcentaje_iva), cuenta.iva, {}),
            (self.total_a, cuenta.total, {"bold": True, "font_size": 15}),
            ("", None, {}),
        ]
        for i, (a, b) in enumerate(zip(izquierda, derecha, strict=True)):
            fila = FILA_RESUMEN + i
            self.hoja.set_row(fila, (22, 20, 24, 5)[i])
            for c in range(self.ultima + 1):
                self.hoja.write_blank(fila, c, None, fondo)
            if a[0]:
                self.hoja.merge_range(fila, 0, fila, 1, a[0], etiqueta)
                self.hoja.merge_range(
                    fila, 2, fila, self.ultima - 2, a[1], self.formato(bg_color=SUAVE, **a[2])
                )
                self.hoja.write_string(
                    fila, self.ultima - 1, b[0],
                    self.formato(bg_color=SUAVE, align="right", font_color=GRIS),
                )
                self.hoja.write_number(
                    fila, self.ultima, b[1], self.formato(num_format=self.pesos, **numero, **b[2])
                )
        self.hoja.set_row(FILA_ENCABEZADO - 1, 8)

    def _tabla(self) -> int:
        """Escribe la tabla y devuelve la primera fila libre."""
        hoja = self.hoja
        hoja.set_row(FILA_ENCABEZADO, 26)
        for i, columna in enumerate(self.columnas):
            hoja.write_string(
                FILA_ENCABEZADO, i, columna.titulo,
                self.formato(bold=True, font_color="#FFFFFF", bg_color=OSCURO, text_wrap=True,
                             align="left" if columna.clase == "texto" else "center"),
            )
        clases = {
            "texto": {"text_wrap": True},
            "centro": {"align": "center"},
            "fecha": {"align": "center", "num_format": FECHA},
            "dinero": {"align": "right", "indent": 1, "num_format": self.pesos},
        }
        estilos = [
            {c: self.formato(bottom=1, bottom_color=LINEA, bg_color=fondo, **p)
             for c, p in clases.items()}
            for fondo in ("#FFFFFF", SUAVE)
        ]
        fila = FILA_ENCABEZADO + 1
        for n, linea in enumerate(self.datos.filas):
            hoja.set_row(fila, self._alto(linea))
            for i, columna in enumerate(self.columnas):
                self._celda(fila, i, columna, linea, estilos[n % 2][columna.clase])
            fila += 1
        if self.datos.filas:
            hoja.autofilter(FILA_ENCABEZADO, 0, fila - 1, self.ultima)
        return fila

    def _alto(self, linea) -> int:
        """Alto parejo para una línea de texto; más si una dirección larga no cabe y se parte."""
        renglones = max(
            math.ceil(len(str(c.dato(linea) or "")) / (c.ancho * 1.1))
            for c in self.columnas if c.clase == "texto"
        )
        return 21 if renglones <= 1 else 6 + 15 * renglones

    def _celda(self, fila, i, columna, linea, estilo):
        dato = columna.dato(linea)
        if columna.clase == "fecha":
            self.hoja.write_datetime(fila, i, dato, estilo)
        elif isinstance(dato, str) or dato is None:
            self.hoja.write_string(fila, i, dato or "—", estilo)
        else:
            self.hoja.write_number(fila, i, dato, estilo)

    def _totales(self, fila: int):
        cuenta = self.cuenta
        for texto, valor, estilo in (
            ("Subtotal", cuenta.subtotal, {}),
            (etiqueta_iva(cuenta.porcentaje_iva), cuenta.iva, {}),
            (self.total_a, cuenta.total,
             {"bold": True, "font_size": 13, "top": 2, "top_color": OSCURO, "bg_color": ACENTO}),
        ):
            self.hoja.set_row(fila, 24 if estilo else 20)
            self.hoja.write_string(
                fila, self.ultima - 1, texto, self.formato(align="right", **estilo)
            )
            self.hoja.write_number(
                fila, self.ultima, valor,
                self.formato(align="right", indent=1, num_format=self.pesos, **estilo),
            )
            fila += 1
        self.hoja.write_string(
            fila + 1, 0,
            "Soporte de los servicios cobrados. No es una factura."
            if self.datos.es_cuenta_de_cobro
            else "Soporte de los servicios cobrados. No es una factura: la factura electrónica se "
            "emite en el programa de facturación.",
            self.formato(italic=True, font_size=9, font_color=GRIS),
        )
