"""GET /api/v1/app/: la versión de la app publicada, para que la instalada avise si hay otra."""
import pytest

pytestmark = pytest.mark.django_db

URL = "/api/v1/app/"


def test_dice_la_version_publicada_sin_pedir_sesion(api, settings, tmp_path):
    settings.ARRIBO_APP_ROOT = tmp_path
    (tmp_path / "arribo-conductor-1.0.1-2.apk").write_bytes(b"apk")
    respuesta = api.get(URL)
    assert respuesta.status_code == 200
    assert respuesta.json() == {
        "version": 1, "app": {"nombre_version": "1.0.1", "compilacion": 2}
    }


def test_sin_apk_publicado_responde_null(api, settings, tmp_path):
    settings.ARRIBO_APP_ROOT = tmp_path
    assert api.get(URL).json() == {"version": 1, "app": None}


def test_un_token_revocado_no_impide_ver_la_version(api, settings, tmp_path):
    """La app la consulta también desde el ingreso, con la sesión ya cerrada."""
    settings.ARRIBO_APP_ROOT = tmp_path
    api.credentials(HTTP_AUTHORIZATION="Bearer token-que-no-existe")
    assert api.get(URL).status_code == 200
