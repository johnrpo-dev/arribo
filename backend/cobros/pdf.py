"""El PDF de una cuenta de cobro, hecho con la misma plantilla de la orden (`cobros/orden.html`).

Lo convierte el Chrome, Edge o Chromium instalado en el equipo, sin ventana: así no hay un segundo
formato ni una dependencia nueva. La página que recibe es autónoma (estilos y logo adentro) y su
política de contenido bloquea los scripts y la red, así que no necesita la sesión de nadie.
"""
import base64
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Iterable
from pathlib import Path

from django.conf import settings
from django.contrib.staticfiles import finders
from django.template.loader import render_to_string
from django.utils.safestring import mark_safe

# Un servidor pequeño, con un solo núcleo, abre el navegador despacio la primera vez.
SEGUNDOS_MAXIMOS = 30
# Dentro de un contenedor el navegador no puede crear su propio aislamiento (pide permisos de
# administrador) ni usar /dev/shm, que Docker deja en 64 MB. Se acepta porque la página es nuestra, no
# corre scripts ni sale a la red, y el contenedor corre con un usuario sin privilegios.
OPCIONES_EN_CONTENEDOR = ("--no-sandbox", "--disable-dev-shm-usage")
NAVEGADORES_WINDOWS = (
    ("PROGRAMFILES", "Google/Chrome/Application/chrome.exe"),
    ("PROGRAMFILES(X86)", "Google/Chrome/Application/chrome.exe"),
    ("LOCALAPPDATA", "Google/Chrome/Application/chrome.exe"),
    ("PROGRAMFILES(X86)", "Microsoft/Edge/Application/msedge.exe"),
    ("PROGRAMFILES", "Microsoft/Edge/Application/msedge.exe"),
)
NAVEGADORES_LINUX = ("chromium", "chromium-browser", "google-chrome")
NO_VALIDOS_EN_ARCHIVOS = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')


class PdfNoDisponible(Exception):
    """No se pudo crear el PDF. La orden se puede imprimir desde el navegador, como siempre."""


def buscar_navegador() -> str | None:
    """El de `ARRIBO_NAVEGADOR_PDF` o el primero que esté instalado."""
    if settings.ARRIBO_NAVEGADOR_PDF:
        elegido = settings.ARRIBO_NAVEGADOR_PDF
        return elegido if Path(elegido).is_file() else None
    for variable, ruta in NAVEGADORES_WINDOWS:
        carpeta = os.environ.get(variable)
        if carpeta and (Path(carpeta) / ruta).is_file():
            return str(Path(carpeta) / ruta)
    return next(filter(None, map(shutil.which, NAVEGADORES_LINUX)), None)


def nombre_de_archivo(cliente: str, vehiculos: Iterable[str], numero: str) -> str:
    """"Marleny ABC123 CC-001.pdf": quién paga, el vehículo (placa, VIN o número de bodega) y la
    cuenta. Con varios vehículos dice cuántos. El número va siempre: el mismo cliente puede volver
    con el mismo vehículo."""
    distintos = list(dict.fromkeys(v for v in vehiculos if v))
    vehiculo = distintos[0] if len(distintos) == 1 else f"{len(distintos)} vehículos"
    partes = (_para_archivo(cliente)[:80], _para_archivo(vehiculo if distintos else ""), numero)
    return f"{' '.join(' '.join(partes).split())}.pdf"


def _para_archivo(texto: str) -> str:
    return " ".join(NO_VALIDOS_EN_ARCHIVOS.sub(" ", texto).split())


def pagina_autonoma(contexto: dict, logo: bytes) -> str:
    """La orden como una sola página, sin nada que pedir por la red."""
    hoja = Path(finders.find("panel/arribo.css")).read_text(encoding="utf-8")
    tipo = "png" if logo.startswith(b"\x89PNG") else "jpeg"
    return render_to_string(
        "cobros/orden.html",
        {
            **contexto,
            "base": "cobros/base_pdf.html",
            "whatsapp": None,
            "estilos": mark_safe(hoja),
            "logo_adentro": f"data:image/{tipo};base64,{base64.b64encode(logo).decode()}"
            if logo
            else "",
        },
    )


def crear_pdf(html: str) -> bytes:
    """Convierte la página. Trabaja en una carpeta temporal propia, que se borra al terminar."""
    navegador = buscar_navegador()
    if navegador is None:
        raise PdfNoDisponible("No se encontró Chrome ni Edge en este equipo.")
    en_contenedor = OPCIONES_EN_CONTENEDOR if settings.ARRIBO_NAVEGADOR_EN_CONTENEDOR else ()
    with tempfile.TemporaryDirectory(prefix="arribo-pdf-", ignore_cleanup_errors=True) as carpeta:
        pagina, salida = Path(carpeta) / "cuenta.html", Path(carpeta) / "cuenta.pdf"
        pagina.write_text(html, encoding="utf-8")
        try:
            subprocess.run(
                [
                    navegador,
                    "--headless=new",
                    "--disable-gpu",
                    "--disable-extensions",
                    "--no-first-run",
                    *en_contenedor,
                    "--no-pdf-header-footer",
                    f"--user-data-dir={Path(carpeta) / 'perfil'}",
                    f"--print-to-pdf={salida}",
                    pagina.as_uri(),
                ],
                # El usuario del contenedor no tiene carpeta propia y Chromium escribe en ella.
                env={**os.environ, "HOME": carpeta},
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=SEGUNDOS_MAXIMOS,
                check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired as error:
            raise PdfNoDisponible("El PDF tardó demasiado.") from error
        except OSError as error:
            raise PdfNoDisponible("No se pudo abrir el navegador que crea el PDF.") from error
        # El navegador puede terminar "bien" sin haber dejado el archivo: se mira el resultado.
        contenido = salida.read_bytes() if salida.is_file() else b""
    if not contenido.startswith(b"%PDF-"):
        raise PdfNoDisponible("El navegador no entregó el PDF.")
    return contenido
