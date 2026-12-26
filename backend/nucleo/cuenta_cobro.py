"""Cuenta de cobro: el documento con que cobra una empresa que no está obligada a facturar.

Reglas (decisión del dueño, 26 de diciembre de 2026):
- La empresa cobra con factura electrónica (se hace en otro programa) o con cuenta de cobro (la hace
  Arribo). Se elige en Configuración.
- La cuenta de cobro la numera Arribo, en orden: CC-001, CC-002… Un número anulado no se repite.
- No lleva IVA: quien no es responsable de IVA no lo cobra.
- No sale sin el nombre y el documento de quien cobra.
- No es una factura y así lo dice.
"""
from decimal import Decimal

from nucleo.cobro import CobroInvalido

PREFIJO = "CC-"


def numero_de_cuenta(consecutivo: int) -> str:
    """1 → "CC-001"; 1234 → "CC-1234"."""
    if consecutivo < 1:
        raise CobroInvalido("El consecutivo de la cuenta de cobro empieza en 1")
    return f"{PREFIJO}{consecutivo:03d}"


def faltan_del_emisor(nombre: str, documento: str) -> list[str]:
    """Lo que falta de la empresa para poder emitir."""
    faltan = []
    if not (nombre or "").strip():
        faltan.append("el nombre")
    if not (documento or "").strip():
        faltan.append("el NIT o la cédula")
    return faltan


def verificar_emision(nombre: str, documento: str, porcentaje_iva: Decimal) -> None:
    faltan = faltan_del_emisor(nombre, documento)
    if faltan:
        raise CobroInvalido(
            f"Falta {' y '.join(faltan)} de la empresa; se escribe en Configuración → Facturación"
        )
    if porcentaje_iva > 0:
        raise CobroInvalido(
            "La relación se armó con IVA y la cuenta de cobro no lo lleva; descártela y ármela otra vez"
        )
