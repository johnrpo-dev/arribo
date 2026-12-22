"""Cómo se compara lo que se escribe en un buscador: sin distinguir tildes ni mayúsculas."""

CON_TILDE = "áéíóúüàèìòùâêîôûäëïöñçÁÉÍÓÚÜÀÈÌÒÙÂÊÎÔÛÄËÏÖÑÇ"
SIN_TILDE = "aeiouuaeiouaeiouaeioncAEIOUUAEIOUAEIOUAEIONC"
_TABLA = str.maketrans(CON_TILDE, SIN_TILDE)


def quitar_tildes(texto: str) -> str:
    """"Muñoz García" da "Munoz Garcia"."""
    return texto.translate(_TABLA)


def limpiar_busqueda(texto: str | None) -> str:
    """Sin espacios en los extremos ni el carácter nulo, que PostgreSQL no acepta."""
    return (texto or "").replace("\x00", "").strip()
