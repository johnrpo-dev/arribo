"""El APK de la app del conductor que se ofrece para descargar.

No está en la base ni en el repositorio: es un archivo en `ARRIBO_APP_ROOT`, donde lo deja
`conductor/publicar-apk.ps1`. Lo usan la página de descarga (`panel/descarga.py`) y
`GET /api/v1/app/`, con la que la app sabe si hay una versión más nueva que la suya.
"""
from pathlib import Path

from django.conf import settings

from nucleo.version_app import ApkPublicado, mas_reciente


def apk_publicado() -> ApkPublicado | None:
    """El APK más reciente de la carpeta; None si está vacía o no existe."""
    carpeta = Path(settings.ARRIBO_APP_ROOT)
    try:
        return mas_reciente(archivo.name for archivo in carpeta.iterdir() if archivo.is_file())
    except (FileNotFoundError, NotADirectoryError):
        return None


def ruta_de(apk: ApkPublicado) -> Path:
    return Path(settings.ARRIBO_APP_ROOT) / apk.nombre
