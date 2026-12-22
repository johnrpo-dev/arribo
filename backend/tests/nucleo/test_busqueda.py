from nucleo.busqueda import CON_TILDE, SIN_TILDE, limpiar_busqueda, quitar_tildes


def test_quitar_tildes_deja_las_letras_simples():
    assert quitar_tildes("Muñoz GARCÍA, Güicán") == "Munoz GARCIA, Guican"
    assert len(CON_TILDE) == len(SIN_TILDE)
    assert quitar_tildes(CON_TILDE) == SIN_TILDE


def test_limpiar_busqueda_quita_espacios_y_el_caracter_nulo():
    assert limpiar_busqueda("  ana\x00 ") == "ana"
    assert limpiar_busqueda(None) == ""
