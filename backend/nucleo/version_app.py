"""Qué versión de la app del conductor está publicada, según los nombres de los APK.

`conductor/compilar-apk.ps1` deja cada APK con su versión en el nombre: la `1.0.1+2` de
`pubspec.yaml` es `arribo-conductor-1.0.1-2.apk`. El número de compilación (el 2) es el que decide:
es el mismo que mira Android, que no instala uno menor encima de otro mayor.
"""
import re
from collections.abc import Iterable
from dataclasses import dataclass

_NOMBRE = re.compile(r"arribo-conductor-(\d{1,4}\.\d{1,4}\.\d{1,4})-([1-9]\d{0,8})\.apk", re.ASCII)


@dataclass(frozen=True)
class ApkPublicado:
    nombre: str
    version: str
    compilacion: int


def leer_nombre(nombre: str) -> ApkPublicado | None:
    """La versión que dice el nombre del archivo; None si no es un APK de la app con su nombre
    completo (por ejemplo, uno que todavía se está copiando al servidor)."""
    coincidencia = _NOMBRE.fullmatch(nombre)
    if coincidencia is None:
        return None
    return ApkPublicado(nombre, coincidencia[1], int(coincidencia[2]))


def mas_reciente(nombres: Iterable[str]) -> ApkPublicado | None:
    """El APK con el número de compilación más alto; None si no hay ninguno."""
    publicados = [apk for nombre in nombres if (apk := leer_nombre(nombre)) is not None]
    return max(publicados, key=_orden, default=None)


def _orden(apk: ApkPublicado) -> tuple:
    return apk.compilacion, tuple(int(parte) for parte in apk.version.split("."))
