"""La versión publicada de la app sale del nombre de los APK."""
import pytest

from nucleo.version_app import ApkPublicado, leer_nombre, mas_reciente


def test_el_nombre_del_apk_dice_su_version_y_su_compilacion():
    assert leer_nombre("arribo-conductor-1.0.1-2.apk") == ApkPublicado(
        nombre="arribo-conductor-1.0.1-2.apk", version="1.0.1", compilacion=2
    )


@pytest.mark.parametrize("nombre", [
    "arribo-conductor-1.0.1-2.apk.subiendo",
    "arribo-conductor-1.0.1.apk",
    "arribo-conductor-1.0.1-0.apk",
    "app-release.apk",
    "../arribo-conductor-1.0.1-2.apk",
    "arribo-conductor-1.0.1-2.apk\n",
    "",
])
def test_un_archivo_a_medio_copiar_o_con_otro_nombre_no_cuenta(nombre):
    assert leer_nombre(nombre) is None


def test_la_publicada_es_la_de_compilacion_mas_alta_y_no_la_ultima_en_orden_alfabetico():
    nombres = ["arribo-conductor-1.0.9-9.apk", "notas.txt", "arribo-conductor-1.0.10-10.apk"]
    assert mas_reciente(nombres).version == "1.0.10"


def test_sin_ningun_apk_no_hay_version_publicada():
    assert mas_reciente(["notas.txt"]) is None
