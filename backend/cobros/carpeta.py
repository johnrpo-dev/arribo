"""La carpeta de este computador donde queda el PDF de cada cuenta de cobro, y copiarlo para pegarlo
en el chat.

Solo existe cuando Arribo corre en el computador de la oficina (`ARRIBO_CARPETA_CUENTAS`). En un
servidor va vacía: allá la persona no ve el disco, y la pantalla descarga el PDF por el navegador.
"""
import logging
import os
import subprocess
import sys
from pathlib import Path

from django.conf import settings

CARPETA_ANULADAS = "Anuladas"
ESTE_EQUIPO = ("127.0.0.1", "::1")
SEGUNDOS_PARA_COPIAR = 10

registro = logging.getLogger(__name__)


class NoSeGuardo(Exception):
    """El PDF no quedó en la carpeta. El mensaje dice qué hacer."""


def carpeta() -> Path | None:
    """Dónde se guardan, o None si este equipo no guarda copias."""
    return Path(settings.ARRIBO_CARPETA_CUENTAS) if settings.ARRIBO_CARPETA_CUENTAS else None


def guardar(nombre: str, contenido: bytes) -> Path:
    """Deja el PDF en la carpeta. El nombre lleva el número de la cuenta, que no se repite: si ya
    estaba, es la misma cuenta y queda la versión de hoy."""
    archivo = carpeta() / nombre
    provisional = archivo.with_name(f"{archivo.name}.tmp")
    try:
        archivo.parent.mkdir(parents=True, exist_ok=True)
        provisional.write_bytes(contenido)
        provisional.replace(archivo)
    except OSError as error:
        provisional.unlink(missing_ok=True)
        registro.warning("No se guardó %s: %s", archivo, error)
        raise NoSeGuardo(
            f"No se pudo guardar «{nombre}». Si lo tiene abierto, ciérrelo e intente de nuevo."
        ) from error
    return archivo


def apartar_anulada(numero: str) -> None:
    """Pasa a «Anuladas» el PDF de esa cuenta, para no enviarlo por error. No se borra."""
    origen = carpeta()
    if origen is None or not numero or not origen.is_dir():
        return
    for archivo in origen.iterdir():
        if archivo.is_file() and archivo.name.endswith(f" {numero}.pdf"):
            try:
                (origen / CARPETA_ANULADAS).mkdir(exist_ok=True)
                archivo.replace(origen / CARPETA_ANULADAS / archivo.name)
            except OSError as error:
                registro.warning("No se apartó %s: %s", archivo, error)


def copiar(archivo: Path, direccion: str) -> bool:
    """Deja el archivo copiado, como con Ctrl + C, para pegarlo en el chat. Solo en Windows y si
    quien lo pide está en este mismo computador: desde otro, el portapapeles no es el suyo."""
    if sys.platform != "win32" or direccion not in ESTE_EQUIPO:
        return False
    try:
        # La ruta va por una variable y no dentro de la orden: trae el nombre del cliente.
        proceso = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                "$ErrorActionPreference='Stop'; Set-Clipboard -LiteralPath $env:ARRIBO_ARCHIVO",
            ],
            env={**os.environ, "ARRIBO_ARCHIVO": str(archivo)},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=SEGUNDOS_PARA_COPIAR,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        registro.warning("No se copió %s: %s", archivo, error)
        return False
    return proceso.returncode == 0
