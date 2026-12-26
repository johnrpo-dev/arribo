"""Enviar la cuenta de cobro por WhatsApp con un enlace que abre el chat y deja escrito el mensaje.

Arribo no envía nada: la persona revisa, adjunta el PDF y toca Enviar en su propio WhatsApp. El
enlace (wa.me) no permite adjuntar archivos.
"""
from datetime import date
from urllib.parse import quote

INDICATIVO = "57"
DIGITOS_CELULAR = 10


def es_celular(numero: str) -> bool:
    """Celular colombiano como lo guarda Arribo: 10 dígitos que empiezan por 3. Un fijo no sirve."""
    return len(numero) == DIGITOS_CELULAR and numero.isdigit() and numero.startswith("3")


def enlace(mensaje: str, numero: str = "") -> str:
    """Abre el chat de ese celular o, sin número, deja elegir el contacto en WhatsApp."""
    destino = f"{INDICATIVO}{numero}" if numero else ""
    return f"https://wa.me/{destino}?text={quote(mensaje, safe='')}"


def mensaje_de_cuenta(
    *,
    numero: str,
    empresa: str,
    total: str,
    desde: date,
    hasta: date,
    pagar_a: str = "",
    pagada: bool = False,
) -> str:
    periodo = (
        f"del servicio del {desde:%d/%m/%Y}"
        if desde == hasta
        else f"de los servicios del {desde:%d/%m/%Y} al {hasta:%d/%m/%Y}"
    )
    renglones = [f"Hola. Le envío la cuenta de cobro {numero} de {empresa}, {periodo}.",
                 f"Total: {total} (ya pagado)" if pagada else f"Total a pagar: {total}"]
    if pagar_a and not pagada:
        renglones.append(f"Pagar a: {pagar_a}")
    return "\n".join([*renglones, "Adjunto el PDF."])
