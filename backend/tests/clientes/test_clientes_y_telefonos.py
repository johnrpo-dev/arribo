"""Clientes, teléfonos y contactos: lo que la base garantiza aunque se guarde sin pasar por el admin."""
import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError

from clientes.models import (
    Cliente,
    Contacto,
    ModalidadCobro,
    TelefonoCliente,
    TipoCliente,
    cliente_con_documento,
    clientes_con_telefono,
    clientes_sin_documento,
)
from nucleo.identificacion import DocumentoInvalido, TelefonoInvalido

pytestmark = pytest.mark.django_db


@pytest.fixture
def cliente():
    return Cliente.objects.create(nombre="Autos del Valle", tipo=TipoCliente.CONCESIONARIO)


@pytest.fixture
def otro_cliente():
    return Cliente.objects.create(nombre="Ana Pérez", tipo=TipoCliente.PARTICULAR)


def test_valores_por_defecto_de_un_cliente_nuevo(cliente):
    cliente.refresh_from_db()
    assert cliente.modalidad_cobro == ModalidadCobro.POR_SERVICIO
    assert cliente.firma_obligatoria is False
    assert cliente.activo is True
    assert cliente.es_demo is False
    assert cliente.documento == ""
    assert cliente.notas == ""


def test_tipos_de_cliente():
    assert TipoCliente.values == ["particular", "concesionario", "aseguradora"]
    assert TipoCliente.ASEGURADORA.label == "Aseguradora o empresa de asistencia"


def test_la_base_rechaza_tipo_de_cliente_desconocido():
    with pytest.raises(IntegrityError, match="cliente_tipo_valido"), transaction.atomic():
        Cliente.objects.create(nombre="X", tipo="otro")


def test_la_base_rechaza_modalidad_de_cobro_desconocida():
    with pytest.raises(IntegrityError, match="cliente_modalidad_cobro_valida"), transaction.atomic():
        Cliente.objects.create(nombre="X", tipo=TipoCliente.PARTICULAR, modalidad_cobro="mensual")


def test_el_telefono_se_guarda_solo_con_digitos_y_sin_57(cliente):
    telefono = TelefonoCliente.objects.create(cliente=cliente, numero="+57 300 123 4567")
    telefono.refresh_from_db()
    assert telefono.numero == "3001234567"


@pytest.mark.parametrize("variante", ["3001234567", "300 123 4567", "+57 300-123-4567"])
def test_telefono_repetido_en_el_mismo_cliente_lo_rechaza_la_base(cliente, variante):
    TelefonoCliente.objects.create(cliente=cliente, numero="300-123-4567")
    with pytest.raises(IntegrityError, match="telefono_unico_por_cliente"), transaction.atomic():
        TelefonoCliente.objects.create(cliente=cliente, numero=variante)


def test_dos_clientes_pueden_tener_el_mismo_telefono(cliente, otro_cliente):
    """El teléfono no identifica al cliente: la misma persona puede llamar por dos empresas."""
    for uno in (cliente, otro_cliente):
        TelefonoCliente.objects.create(cliente=uno, numero="300 123 4567")
    assert set(clientes_con_telefono("+57 300 123 4567")) == {cliente, otro_cliente}


@pytest.mark.parametrize("sin_normalizar", ["300 123 4567", "+573001234567", ""])
def test_la_base_rechaza_telefono_sin_normalizar_aunque_no_pase_por_save(cliente, sin_normalizar):
    telefono = TelefonoCliente.objects.create(cliente=cliente, numero="3001234567")
    with pytest.raises(IntegrityError, match="telefono_cliente_solo_digitos"), transaction.atomic():
        TelefonoCliente.objects.filter(pk=telefono.pk).update(numero=sin_normalizar)


def test_guardar_un_telefono_invalido_falla(cliente):
    with pytest.raises(TelefonoInvalido):
        TelefonoCliente.objects.create(cliente=cliente, numero="12345")


def test_el_admin_avisa_en_espanol_que_el_cliente_ya_tiene_ese_telefono(cliente):
    TelefonoCliente.objects.create(cliente=cliente, numero="3001234567")
    with pytest.raises(ValidationError, match="Ese teléfono ya está en el cliente"):
        TelefonoCliente(cliente=cliente, numero="+57 300 123 4567").full_clean()


def test_el_admin_avisa_en_espanol_que_el_telefono_no_es_valido(cliente):
    with pytest.raises(ValidationError) as error:
        TelefonoCliente(cliente=cliente, numero="300 12").full_clean()
    assert "entre 7 y 15 dígitos" in error.value.message_dict["numero"][0]


def test_un_cliente_puede_tener_varios_telefonos(cliente):
    TelefonoCliente.objects.create(cliente=cliente, numero="3001234567", etiqueta="gerente")
    TelefonoCliente.objects.create(cliente=cliente, numero="6044445566", etiqueta="oficina")
    assert cliente.telefonos.count() == 2


def test_un_cliente_con_telefonos_no_se_puede_borrar(cliente):
    TelefonoCliente.objects.create(cliente=cliente, numero="3001234567")
    with pytest.raises(ProtectedError):
        cliente.delete()


@pytest.mark.parametrize("digitado", ["+57 300 123 4567", "300-123-4567", "3001234567"])
def test_buscar_clientes_por_telefono_digitado_de_cualquier_forma(cliente, digitado):
    TelefonoCliente.objects.create(cliente=cliente, numero="300 123 4567")
    assert list(clientes_con_telefono(digitado)) == [cliente]


def test_buscar_clientes_por_telefono_inexistente_no_da_ninguno(cliente):
    TelefonoCliente.objects.create(cliente=cliente, numero="3001234567")
    assert not clientes_con_telefono("3109876543")


@pytest.mark.parametrize("texto", ["", None, "hola", "300 12", "1" * 16])
def test_buscar_clientes_con_texto_que_no_es_telefono_no_falla(cliente, texto):
    TelefonoCliente.objects.create(cliente=cliente, numero="3001234567")
    assert not clientes_con_telefono(texto)


def test_el_telefono_de_contacto_se_normaliza_y_puede_repetirse(cliente):
    primero = Contacto.objects.create(nombre="Portero", telefono="+57 300 123 4567")
    segundo = Contacto.objects.create(nombre="Portero", telefono="300-123-4567", cliente=cliente)
    primero.refresh_from_db()
    segundo.refresh_from_db()
    assert primero.telefono == segundo.telefono == "3001234567"
    assert primero.cliente is None


def test_la_base_rechaza_telefono_de_contacto_sin_normalizar():
    contacto = Contacto.objects.create(nombre="Portero", telefono="3001234567")
    with pytest.raises(IntegrityError, match="contacto_telefono_solo_digitos"), transaction.atomic():
        Contacto.objects.filter(pk=contacto.pk).update(telefono="300 123 4567")


def test_el_admin_avisa_en_espanol_que_el_telefono_de_contacto_no_es_valido():
    with pytest.raises(ValidationError) as error:
        Contacto(nombre="Portero", telefono="12").full_clean()
    assert "entre 7 y 15 dígitos" in error.value.message_dict["telefono"][0]


# --- Cédula o NIT ------------------------------------------------------------------------------


@pytest.fixture
def con_nit(cliente):
    cliente.documento = "900.123.456-8"
    cliente.save()
    return cliente


def test_el_documento_se_guarda_solo_con_el_numero(con_nit):
    con_nit.refresh_from_db()
    assert con_nit.documento == "900123456"
    assert con_nit.documento_visible == "900123456-8"


@pytest.mark.parametrize("variante", ["900123456", "900.123.456-8", "9001234568"])
def test_dos_clientes_no_pueden_tener_la_misma_cedula_o_nit(con_nit, variante):
    with pytest.raises(IntegrityError, match="cliente_documento_unico"), transaction.atomic():
        Cliente.objects.create(nombre="Otra sede", tipo=con_nit.tipo, documento=variante)


def test_varios_clientes_pueden_estar_sin_documento(cliente, otro_cliente):
    assert set(clientes_sin_documento()) == {cliente, otro_cliente}


@pytest.mark.parametrize("sin_normalizar", ["900.123.456", "900123456-8", "0123456", "1234", "ABC"])
def test_la_base_rechaza_un_documento_sin_normalizar_aunque_no_pase_por_save(cliente, sin_normalizar):
    with pytest.raises(IntegrityError, match="cliente_documento_solo_numero"), transaction.atomic():
        Cliente.objects.filter(pk=cliente.pk).update(documento=sin_normalizar)


def test_guardar_un_documento_invalido_falla():
    with pytest.raises(DocumentoInvalido):
        Cliente.objects.create(nombre="X", tipo=TipoCliente.PARTICULAR, documento="900123456-7")


def test_el_formulario_dice_de_quien_es_la_cedula_o_nit_repetida(con_nit, otro_cliente):
    otro_cliente.documento = "900123456"
    with pytest.raises(ValidationError) as error:
        otro_cliente.full_clean()
    assert error.value.message_dict["documento"][0] == (
        "La cédula o NIT 900123456-8 ya es de Autos del Valle."
    )


def test_la_cedula_o_nit_se_corrige_pero_no_se_quita(con_nit):
    con_nit.documento = "900555111-6"
    con_nit.full_clean()
    con_nit.documento = " "
    with pytest.raises(ValidationError, match="no se quita"):
        con_nit.full_clean()


@pytest.mark.parametrize("digitado", ["900123456", "900.123.456-8", " 900 123 456 "])
def test_buscar_cliente_por_documento_digitado_de_cualquier_forma(con_nit, digitado):
    assert cliente_con_documento(digitado) == con_nit


@pytest.mark.parametrize("texto", ["", None, "hola", "900123456-7", "800197268"])
def test_buscar_cliente_por_un_documento_que_nadie_tiene_da_none(con_nit, texto):
    assert cliente_con_documento(texto) is None


def test_la_migracion_deja_solo_el_numero_y_no_pierde_lo_que_no_se_puede_leer():
    """Se corre sobre dobles: en la base ya están las restricciones que impiden esos datos."""
    from importlib import import_module
    from types import SimpleNamespace

    class Lista(list):
        def exclude(self, **_):
            return Lista(c for c in self if c.documento)

        def order_by(self, _):
            return self

    def uno(documento, notas=""):
        return SimpleNamespace(documento=documento, notas=notas, save=lambda **_: None)

    clientes = [
        uno("900.123.456-8"), uno("900123456", "Sede norte"), uno("PASAPORTE X1"), uno(""),
    ]
    apps = SimpleNamespace(get_model=lambda *_: SimpleNamespace(objects=Lista(clientes)))
    import_module("clientes.migrations.0003_cedula_o_nit").dejar_solo_el_numero(apps, None)
    assert [(c.documento, c.notas) for c in clientes] == [
        ("900123456", ""),
        ("", "Sede norte\nCédula o NIT por revisar: 900123456"),
        ("", "Cédula o NIT por revisar: PASAPORTE X1"),
        ("", ""),
    ]
