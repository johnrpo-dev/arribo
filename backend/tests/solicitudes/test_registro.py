"""Registro de solicitud desde el panel: acceso, búsqueda por cédula o NIT, cliente nuevo, borrador o
abierta, pagador, contactos, vehículo, hora programada y que un error a mitad no deje nada.
"""
from datetime import UTC, datetime

import pytest

from clientes.models import Cliente, Contacto, TelefonoCliente, TipoCliente
from nucleo.estados import Estado
from nucleo.registro import Faltante
from solicitudes import registro
from solicitudes.models import EstadoRegistro, Servicio, Solicitud, Vehiculo
from solicitudes.registro import DatosRegistro, DatosVehiculo, registrar_solicitud
from tests.conftest import VIN

pytestmark = pytest.mark.django_db

RUTA = "/solicitudes/nueva/"
BUSCAR = "/solicitudes/nueva/cliente/"


def datos(**cambios):
    """Lo que manda el formulario para un traslado completo de un cliente ya registrado."""
    base = {
        "documento": "900.123.456-8",
        "telefono": "300 123 4567",
        "tipo": "traslado",
        "origen": "Calle 10 # 43-20, El Poblado",
        "contacto_origen_nombre": "Luisa",
        "contacto_origen_telefono": "311 222 3344",
        "destino": "Carrera 70 # 1-50, Belén",
        "placa": "abc-123",
        "marca": "Mazda",
        "linea": "3",
        "color": "Gris",
    }
    base.update(cambios)
    return formulario({k: v for k, v in base.items() if v is not None})


CAMPOS_VEHICULO = ("servicio", "placa", "vin", "numero_bodega", "marca", "linea", "color", "referencia_externa", "quitar")


def formulario(campos, vehiculos=None):
    """Lo que manda el navegador: los campos del vehículo van en la fila 0 del conjunto de
    vehículos (o en las filas de `vehiculos`), con su formulario de control.

    Por defecto con el botón "Guardar como borrador" (`accion=borrador`): una solicitud completa
    queda abierta igual y una incompleta queda en borrador, que es lo que prueban casi todas. Las
    pruebas de "Guardar" con algo faltante (no guarda y marca el campo) pasan `accion="guardar"`.
    """
    campos.setdefault("accion", "borrador")
    filas = vehiculos if vehiculos is not None else [
        {c: campos.pop(c) for c in CAMPOS_VEHICULO if c in campos}
    ]
    for c in CAMPOS_VEHICULO:
        campos.pop(c, None)
    campos["vehiculos-TOTAL_FORMS"] = str(len(filas))
    campos["vehiculos-INITIAL_FORMS"] = "0"
    for i, fila in enumerate(filas):
        for clave, valor in fila.items():
            campos[f"vehiculos-{i}-{clave}"] = valor
    return campos


@pytest.fixture
def con_telefono(cliente):
    TelefonoCliente.objects.create(cliente=cliente, numero="3001234567")
    return cliente


@pytest.fixture
def logistica(client, crear_usuario):
    usuario = crear_usuario("logistica")
    client.force_login(usuario)
    return usuario


# --- Acceso ------------------------------------------------------------------------------------


@pytest.mark.parametrize("rol", ["logistica", "administrador"])
def test_logistica_y_administrador_abren_el_formulario(client, crear_usuario, rol):
    client.force_login(crear_usuario(rol))
    respuesta = client.get(RUTA)
    assert respuesta.status_code == 200
    html = respuesta.content.decode()
    assert '<h1 class="titulo-pagina">Nueva solicitud</h1>' in html
    assert "Aún no disponible" not in html


@pytest.mark.parametrize("ruta", [RUTA, BUSCAR + "?telefono=3001234567", "/solicitudes/1/"])
def test_facturacion_recibe_403(client, crear_usuario, ruta):
    client.force_login(crear_usuario("facturacion"))
    assert client.get(ruta).status_code == 403


def test_facturacion_no_puede_registrar(client, crear_usuario, con_telefono):
    client.force_login(crear_usuario("facturacion"))
    assert client.post(RUTA, datos()).status_code == 403
    assert Solicitud.objects.count() == 0


@pytest.mark.parametrize("ruta", [RUTA, BUSCAR, "/solicitudes/1/"])
def test_sin_sesion_lleva_al_ingreso(client, ruta):
    respuesta = client.get(ruta)
    assert respuesta.status_code == 302
    assert respuesta["Location"].startswith("/ingresar/?next=")


def test_el_foco_inicial_esta_en_la_cedula_o_nit(client, logistica):
    html = client.get(RUTA).content.decode()
    primer_campo = html.index('name="documento"')
    assert "autofocus" in html[html.rindex("<input", 0, primer_campo):html.index(">", primer_campo)]
    assert primer_campo < html.index('name="telefono"') < html.index('name="tipo"') < html.index('name="origen"')


# --- Búsqueda ------------------------------------------------------------------------------------


@pytest.mark.parametrize("digitado", ["900123456", "900.123.456", "900.123.456-8", "9001234568"])
def test_buscar_por_nit_encuentra_con_cualquier_formato(client, logistica, con_telefono, digitado):
    html = client.get(BUSCAR, {"documento": digitado, "para": "solicitante"}).content.decode()
    assert "<strong>Autos del Valle</strong>" in html
    assert "900123456-8" in html
    assert "nuevo_nombre" not in html


@pytest.mark.parametrize("digitado", ["3001234567", "+57 300 123 4567", "300-123-4567"])
def test_buscar_por_telefono_ofrece_los_clientes_pero_no_elige_ninguno(
    client, logistica, con_telefono, digitado
):
    otro = Cliente.objects.create(nombre="Ana Pérez", tipo=TipoCliente.PARTICULAR)
    TelefonoCliente.objects.create(cliente=otro, numero="3001234567")
    html = client.get(BUSCAR, {"telefono": digitado}).content.decode()
    assert f'name="cliente" value="{con_telefono.pk}"> Autos del Valle · 900123456-8' in html
    assert f'name="cliente" value="{otro.pk}"> Ana Pérez · sin cédula o NIT' in html
    assert "Es un cliente nuevo" in html
    assert " checked" not in html


def test_la_cedula_manda_sobre_el_telefono_de_otro_cliente(client, logistica, con_telefono):
    ana = Cliente.objects.create(
        nombre="Ana Pérez", tipo=TipoCliente.PARTICULAR, documento="1037612345"
    )
    html = client.get(BUSCAR, {"documento": "1037612345", "telefono": "3001234567"}).content.decode()
    assert "<strong>Ana Pérez</strong>" in html
    assert "Autos del Valle" not in html
    client.post(RUTA, datos(documento="1.037.612.345"))
    assert Solicitud.objects.get().solicitante == ana
    assert ana.telefonos.get().numero == "3001234567"  # queda también en Ana


def test_buscar_conserva_lo_ya_digitado_del_cliente_nuevo(client, logistica):
    html = client.get(
        BUSCAR,
        {"documento": "1037612345", "telefono": "3105550000", "nuevo_nombre": "Pedro",
         "nuevo_tipo": "particular"},
    ).content.decode()
    assert 'value="Pedro"' in html
    assert '<option value="particular" selected>' in html


def test_buscar_un_nit_con_digito_errado_lo_dice(client, logistica, con_telefono):
    html = client.get(BUSCAR, {"documento": "900.123.456-7"}).content.decode()
    assert "El dígito de verificación de 900123456 es 8, no 7." in html


def test_buscar_muestra_el_historial_reciente_del_cliente(client, logistica, con_telefono):
    from tests.conftest import crear_solicitud

    for numero in range(7):
        crear_solicitud(con_telefono, origen=f"Origen {numero}")
    html = client.get(BUSCAR, {"documento": "900123456"}).content.decode()
    assert "Últimas solicitudes" in html
    assert html.count("<tr>") - 1 == registro.FILAS_HISTORIAL  # una fila es el encabezado
    assert "Origen 6" in html  # la más reciente
    assert "Origen 0" not in html


def test_buscar_un_telefono_desconocido_ofrece_crear_el_cliente(client, logistica):
    html = client.get(BUSCAR, {"telefono": "310 555 0000"}).content.decode()
    assert "No hay ningún cliente con ese teléfono" in html
    assert 'name="nuevo_nombre"' in html
    assert 'name="nuevo_tipo"' in html


def test_buscar_una_cedula_desconocida_ofrece_crear_el_cliente(client, logistica, con_telefono):
    html = client.get(BUSCAR, {"documento": "1037612345", "telefono": "3001234567"}).content.decode()
    assert "No hay ningún cliente con esa cédula o NIT" in html
    assert 'name="nuevo_nombre"' in html
    assert "Autos del Valle" not in html  # ya tiene otro NIT: no puede ser él


@pytest.mark.parametrize("digitado", [{"telefono": "300"}, {"documento": "900"}])
def test_buscar_un_dato_incompleto_no_muestra_nada(client, logistica, digitado):
    html = client.get(BUSCAR, digitado).content.decode()
    assert html.strip() == ""


def test_buscar_pagador_muestra_quien_paga(client, logistica, con_telefono):
    html = client.get(BUSCAR, {"pagador_documento": "900.123.456-8", "para": "pagador"})
    assert "Paga <strong>Autos del Valle</strong>" in html.content.decode()


# --- Guardar -----------------------------------------------------------------------------------


def test_solicitud_completa_queda_abierta_con_servicio_pendiente_de_asignar(
    client, logistica, con_telefono
):
    respuesta = client.post(RUTA, datos(), follow=True)
    solicitud = Solicitud.objects.get()
    assert respuesta.redirect_chain == [(f"/solicitudes/{solicitud.pk}/", 302)]
    assert solicitud.estado_registro == EstadoRegistro.ABIERTA
    assert solicitud.solicitante == con_telefono
    assert solicitud.creada_por == logistica
    servicio = solicitud.servicios.get()
    assert servicio.estado == Estado.PENDIENTE_ASIGNAR
    assert (servicio.vehiculo.placa, servicio.vehiculo.marca) == ("ABC123", "Mazda")
    html = respuesta.content.decode()
    assert "Queda abierta" in html
    assert "Abierta" in html
    assert '<span class="estado estado--pendiente_asignar">Pendiente de asignar</span>' in html


def test_solicitud_incompleta_queda_en_borrador_y_dice_que_falta(client, logistica, con_telefono):
    sin_vehiculo = {"placa": "", "marca": "", "linea": "", "color": ""}
    respuesta = client.post(RUTA, datos(origen="", destino="", **sin_vehiculo), follow=True)
    solicitud = Solicitud.objects.get()
    assert solicitud.estado_registro == EstadoRegistro.BORRADOR
    assert not solicitud.servicios.exists()
    html = respuesta.content.decode()
    assert "guardada como borrador" in html
    assert "falta el origen, el destino y al menos un vehículo" in html


def test_borrador_con_vehiculo_conserva_el_vehiculo(client, logistica, con_telefono):
    client.post(RUTA, datos(destino=""))
    solicitud = Solicitud.objects.get()
    assert solicitud.estado_registro == EstadoRegistro.BORRADOR
    assert solicitud.servicios.get().vehiculo.placa == "ABC123"


def test_el_formulario_tiene_un_solo_boton_de_guardar(client, logistica):
    html = client.get(RUTA).content.decode()
    formulario = html[html.index('<form method="post" class="formulario '):]
    assert formulario.count('type="submit"') == 1
    assert ">Guardar</button>" in formulario
    assert "Guardar como borrador" not in html
    assert 'value="borrador"' not in html


def test_completa_queda_abierta_aunque_se_pulse_guardar_como_borrador(
    client, logistica, con_telefono
):
    """El botón "Guardar como borrador" ya no existe (1a-08c): un formulario viejo que todavía lo
    mande no deja en borrador una solicitud completa."""
    respuesta = client.post(RUTA, datos(accion="borrador"), follow=True)
    assert Solicitud.objects.get().estado_registro == EstadoRegistro.ABIERTA
    assert "Queda abierta" in respuesta.content.decode()


def test_desvare_sin_destino_queda_abierto(client, logistica, con_telefono):
    client.post(RUTA, datos(tipo="desvare", destino=""))
    assert Solicitud.objects.get().estado_registro == EstadoRegistro.ABIERTA


def test_guardar_sin_destino_no_guarda_y_dice_que_falta_junto_al_campo(
    client, logistica, con_telefono
):
    respuesta = client.post(RUTA, datos(destino="", accion="guardar"))

    assert respuesta.status_code == 200
    assert not Solicitud.objects.exists()  # nada se guardó en silencio como borrador
    html = respuesta.content.decode()
    assert "No se guardó todavía: falta el destino." in html
    assert "Falta el destino para poder asignarla." in html  # junto al campo
    assert 'name="accion" value="borrador"' in html  # y se ofrece el borrador a propósito
    assert "Calle 10 # 43-20, El Poblado" in html  # lo digitado no se pierde


def test_guardar_como_borrador_a_proposito_lo_guarda_con_lo_que_falta(
    client, logistica, con_telefono
):
    respuesta = client.post(RUTA, datos(destino="", accion="borrador"), follow=True)

    solicitud = Solicitud.objects.get()
    assert solicitud.estado_registro == EstadoRegistro.BORRADOR
    assert "Todavía no se puede asignar: es un borrador y le falta el destino." in (
        respuesta.content.decode()
    )


def test_guardar_completa_queda_abierta_y_se_puede_asignar(client, logistica, con_telefono):
    respuesta = client.post(RUTA, datos(accion="guardar"), follow=True)

    solicitud = Solicitud.objects.get()
    assert solicitud.estado_registro == EstadoRegistro.ABIERTA
    servicio = solicitud.servicios.get()
    assert f'name="s{servicio.pk}-conductor"' in respuesta.content.decode()


def test_faltantes_de_datos_aplica_la_misma_regla_que_lo_guardado(con_telefono):
    cliente = Cliente.objects.get()
    vehiculo = DatosVehiculo(placa="ABC123", vin="")
    completos = DatosRegistro(
        tipo="traslado", solicitante=cliente, origen="A", destino="B", vehiculos=(vehiculo,)
    )
    assert registro.faltantes_de_datos(completos) == []
    sin_nada = DatosRegistro(tipo="traslado")
    assert registro.faltantes_de_datos(sin_nada) == [
        Faltante.SOLICITANTE, Faltante.ORIGEN, Faltante.DESTINO, Faltante.VEHICULO
    ]
    aseguradora = Cliente.objects.create(
        nombre="Seguros", tipo=TipoCliente.ASEGURADORA, documento="890903938"
    )
    paga_aseguradora = DatosRegistro(
        tipo="traslado", solicitante=cliente, pagador=aseguradora, origen="A", destino="B",
        vehiculos=(vehiculo,),
    )
    assert registro.faltantes_de_datos(paga_aseguradora) == [Faltante.REFERENCIA_EXTERNA]
    quitado = DatosVehiculo(placa="ABC123", vin="", servicio_id=1, quitar=True)
    sin_vehiculos = DatosRegistro(
        tipo="traslado", solicitante=cliente, origen="A", destino="B", vehiculos=(quitado,)
    )
    assert registro.faltantes_de_datos(sin_vehiculos) == [Faltante.VEHICULO]


def test_traslado_sin_destino_queda_en_borrador(client, logistica, con_telefono):
    client.post(RUTA, datos(destino=""))
    assert Solicitud.objects.get().estado_registro == EstadoRegistro.BORRADOR


def test_evento_queda_en_borrador_hasta_responder_el_regreso(client, logistica, con_telefono):
    respuesta = client.post(RUTA, datos(tipo="evento"), follow=True)
    assert Solicitud.objects.get().estado_registro == EstadoRegistro.BORRADOR
    assert "la respuesta de si el evento tiene regreso" in respuesta.content.decode()


def test_sin_tipo_no_se_guarda_y_el_error_queda_junto_al_campo(client, logistica, con_telefono):
    respuesta = client.post(RUTA, datos(tipo=""))
    assert respuesta.status_code == 200
    assert "Elija el tipo de servicio." in respuesta.content.decode()
    assert Solicitud.objects.count() == 0


@pytest.mark.parametrize("documento", ["", "1037612345"])
def test_un_cliente_nuevo_sin_telefono_no_se_guarda(client, logistica, documento):
    respuesta = client.post(
        RUTA, datos(documento=documento, telefono="", nuevo_nombre="Ana", nuevo_tipo="particular")
    )
    assert "Escriba el teléfono de quien llama." in respuesta.content.decode()
    assert Solicitud.objects.count() == 0


# --- Cliente nuevo -----------------------------------------------------------------------------


def test_crear_cliente_nuevo_desde_el_formulario(client, logistica):
    client.post(
        RUTA,
        datos(
            documento="1.037.612.345",
            telefono="+57 310 555 0000",
            nuevo_nombre="Pedro Pérez",
            nuevo_tipo="particular",
        ),
    )
    cliente = Cliente.objects.get()
    assert (cliente.nombre, cliente.tipo) == ("Pedro Pérez", TipoCliente.PARTICULAR)
    assert cliente.documento == "1037612345"
    assert cliente.telefonos.get().numero == "3105550000"
    solicitud = Solicitud.objects.get()
    assert solicitud.solicitante == cliente
    assert solicitud.estado_registro == EstadoRegistro.ABIERTA


def test_cliente_nuevo_sin_nombre_ni_tipo_marca_los_dos_campos(client, logistica):
    respuesta = client.post(RUTA, datos(documento="1037612345", telefono="310 555 0000"))
    html = respuesta.content.decode()
    assert "Escriba el nombre del cliente nuevo." in html
    assert "Elija el tipo de cliente." in html
    assert Cliente.objects.count() == 0
    assert Solicitud.objects.count() == 0


def test_con_cliente_existente_no_se_crea_otro(client, logistica, con_telefono):
    client.post(RUTA, datos(nuevo_nombre="Otro nombre", nuevo_tipo="particular"))
    assert Cliente.objects.count() == 1


def test_un_error_a_mitad_no_deja_cliente_ni_solicitud(client, logistica, monkeypatch):
    def falla(*args, **kwargs):
        raise RuntimeError("falla simulada al crear el servicio")

    monkeypatch.setattr(registro, "_crear_servicio", falla)
    client.raise_request_exception = True
    with pytest.raises(RuntimeError):
        client.post(
            RUTA,
            datos(
                documento="1037612345",
                telefono="310 555 0000",
                nuevo_nombre="Pedro",
                nuevo_tipo="particular",
            ),
        )
    assert Cliente.objects.count() == 0
    assert TelefonoCliente.objects.count() == 0
    assert Contacto.objects.count() == 0
    assert Vehiculo.objects.count() == 0
    assert Solicitud.objects.count() == 0


def test_registrar_se_deshace_entero_si_falla_al_final(monkeypatch, usuario):
    def falla(*args, **kwargs):
        raise RuntimeError("falla simulada")

    monkeypatch.setattr(registro, "_crear_servicio", falla)
    nuevo = registro.ClienteNuevo("Pedro", TipoCliente.PARTICULAR, "3105550000")
    with pytest.raises(RuntimeError):
        registrar_solicitud(
            DatosRegistro(
                tipo="traslado",
                cliente_nuevo=nuevo,
                origen="A",
                destino="B",
                vehiculos=(DatosVehiculo("XYZ789", ""),),
            ),
            usuario=usuario,
        )
    assert Cliente.objects.count() == Vehiculo.objects.count() == Solicitud.objects.count() == 0


# --- Pagador -----------------------------------------------------------------------------------


def test_el_pagador_por_defecto_es_el_solicitante(client, logistica, con_telefono):
    client.post(RUTA, datos())
    solicitud = Solicitud.objects.get()
    assert solicitud.pagador == solicitud.solicitante == con_telefono


def test_el_pagador_puede_ser_otro_cliente_buscado_por_nit(client, logistica, con_telefono):
    aseguradora = Cliente.objects.create(
        nombre="Seguros Andinos", tipo=TipoCliente.ASEGURADORA, documento="890903938"
    )
    client.post(RUTA, datos(pagador_documento="890.903.938-8"))
    solicitud = Solicitud.objects.get()
    assert solicitud.solicitante == con_telefono
    assert solicitud.pagador == aseguradora


def test_pagador_desconocido_no_se_guarda(client, logistica, con_telefono):
    respuesta = client.post(RUTA, datos(pagador_documento="800197268"))
    assert "No hay ningún cliente con esa cédula o NIT." in respuesta.content.decode()
    assert Solicitud.objects.count() == 0


def test_un_cliente_nuevo_que_repite_su_cedula_como_pagador_paga_el_mismo(client, logistica):
    client.post(
        RUTA,
        datos(documento="1037612345", pagador_documento="1.037.612.345", nuevo_nombre="Pedro",
              nuevo_tipo="particular"),
    )
    solicitud = Solicitud.objects.get()
    assert solicitud.pagador == solicitud.solicitante


# --- Cédula o NIT del cliente (decisión del dueño, 22/12/2026) -----------------------------------


NUEVO = {"documento": "", "telefono": "3105550000", "nuevo_nombre": "Pedro", "nuevo_tipo": "particular"}


def test_guardar_sin_cedula_no_guarda_y_lo_dice_junto_al_campo(client, logistica):
    html = client.post(RUTA, datos(**NUEVO, accion="guardar")).content.decode()
    assert not Solicitud.objects.exists()
    assert "No se guardó todavía: falta la cédula o NIT del cliente." in html
    assert 'name="accion" value="borrador"' in html
    assert 'value="Pedro"' in html


def test_sin_cedula_queda_en_borrador_y_no_se_puede_asignar(client, logistica, ana):
    from solicitudes import operaciones

    respuesta = client.post(RUTA, datos(**NUEVO), follow=True)
    solicitud = Solicitud.objects.get()
    assert solicitud.estado_registro == EstadoRegistro.BORRADOR
    assert "la cédula o NIT del cliente" in respuesta.content.decode()
    with pytest.raises(operaciones.SolicitudNoAsignable):
        operaciones.asignar(solicitud.servicios.get(), ana, actor=logistica)
    client.post(f"/solicitudes/{solicitud.pk}/abrir/")
    solicitud.refresh_from_db()
    assert solicitud.estado_registro == EstadoRegistro.BORRADOR


def completar(client, solicitud, **cambios):
    servicio = solicitud.servicios.get()
    respuesta = client.post(
        f"/solicitudes/{solicitud.pk}/completar/", datos(servicio=str(servicio.pk), **cambios)
    )
    solicitud.refresh_from_db()
    return respuesta


def test_al_completar_el_borrador_la_cedula_queda_en_el_mismo_cliente(client, logistica):
    client.post(RUTA, datos(**NUEVO))
    solicitud, cliente = Solicitud.objects.get(), Cliente.objects.get()
    html = client.get(f"/solicitudes/{solicitud.pk}/completar/").content.decode()
    assert f'name="cliente" value="{cliente.pk}" checked' in html
    completar(client, solicitud, documento="1037612345", telefono="3105550000", cliente=str(cliente.pk))
    assert solicitud.estado_registro == EstadoRegistro.ABIERTA
    assert Cliente.objects.get().documento == "1037612345"


def test_si_la_cedula_del_borrador_es_de_un_cliente_guardado_se_usa_ese(
    client, logistica, con_telefono
):
    client.post(RUTA, datos(**NUEVO))
    solicitud = Solicitud.objects.get()
    provisional = solicitud.solicitante
    completar(client, solicitud, telefono="3105550000", cliente=str(provisional.pk))
    assert solicitud.solicitante == solicitud.pagador == con_telefono
    provisional.refresh_from_db()
    assert provisional.activo is False  # no se borra, pero ya no se ofrece
    assert provisional.documento == ""


def test_un_cliente_guardado_sin_cedula_la_recibe_al_volver_a_llamar(client, logistica):
    viejo = Cliente.objects.create(nombre="Taller Uno", tipo=TipoCliente.PARTICULAR)
    TelefonoCliente.objects.create(cliente=viejo, numero="3001234567")
    respuesta = client.post(RUTA, datos(documento="1037612345"))
    assert "Elija si es uno de estos clientes o uno nuevo." in respuesta.content.decode()
    assert not Solicitud.objects.exists()
    client.post(RUTA, datos(documento="1037612345", cliente=str(viejo.pk)))
    viejo.refresh_from_db()
    assert viejo.documento == "1037612345"
    assert Solicitud.objects.get().solicitante == viejo


def test_elegir_por_telefono_un_cliente_con_nit_abre_la_solicitud(client, logistica, con_telefono):
    client.post(RUTA, datos(documento="", cliente=str(con_telefono.pk)))
    solicitud = Solicitud.objects.get()
    assert solicitud.solicitante == con_telefono
    assert solicitud.estado_registro == EstadoRegistro.ABIERTA


def test_con_telefono_conocido_se_puede_registrar_un_cliente_nuevo(client, logistica, con_telefono):
    client.post(
        RUTA,
        datos(documento="", cliente="nuevo", nuevo_nombre="Ana", nuevo_tipo="particular"),
    )
    assert Solicitud.objects.get().solicitante.nombre == "Ana"
    assert Cliente.objects.count() == 2


def test_no_se_puede_elegir_un_cliente_que_no_esta_entre_los_ofrecidos(client, logistica, con_telefono):
    ajeno = Cliente.objects.create(nombre="Ajeno", tipo=TipoCliente.PARTICULAR)
    client.post(RUTA, datos(documento="", cliente=str(ajeno.pk)))
    assert not Solicitud.objects.exists()


def test_el_pagador_guardado_sin_nit_lo_recibe_al_elegirlo(client, logistica, con_telefono):
    seguros = Cliente.objects.create(nombre="Asistencia Uno", tipo=TipoCliente.CONCESIONARIO)
    html = client.get(BUSCAR, {"pagador_documento": "890903938", "para": "pagador"}).content.decode()
    assert f'name="pagador_cliente" value="{seguros.pk}"' in html
    client.post(RUTA, datos(pagador_documento="890903938-8", pagador_cliente=str(seguros.pk)))
    seguros.refresh_from_db()
    assert seguros.documento == "890903938"
    assert Solicitud.objects.get().pagador == seguros


def test_quien_llama_no_se_ofrece_como_otro_pagador_al_completar_su_borrador(client, logistica):
    """Si se ofreciera, el NIT de quien paga podía quedar en la persona que llamó."""
    seguros = Cliente.objects.create(nombre="Asistencia Uno", tipo=TipoCliente.CONCESIONARIO)
    client.post(RUTA, datos(**NUEVO))
    solicitud = Solicitud.objects.get()
    buscar = {"pagador_documento": "890903938", "para": "pagador", "borrador": str(solicitud.pk)}
    html = client.get(BUSCAR, buscar).content.decode()
    assert "Asistencia Uno" in html
    assert "Pedro" not in html
    assert " checked" not in html
    solicitud.pagador = seguros
    solicitud.save()
    html = client.get(BUSCAR, buscar).content.decode()
    assert f'name="pagador_cliente" value="{seguros.pk}" checked' in html


def test_nunca_se_cambia_la_cedula_que_un_cliente_ya_tenia(con_telefono):
    with pytest.raises(registro.DocumentoEnConflicto, match="ya tiene otra cédula o NIT"):
        registro._completar_cliente(con_telefono, documento="1037612345")
    con_telefono.refresh_from_db()
    assert con_telefono.documento == "900123456"


# --- Contactos ---------------------------------------------------------------------------------


def test_el_contacto_se_crea_normalizado_y_se_reutiliza(client, logistica, con_telefono):
    client.post(RUTA, datos())
    client.post(RUTA, datos(contacto_origen_telefono="+57 311-222-3344", placa="XYZ789"))
    contacto = Contacto.objects.get()
    assert (contacto.nombre, contacto.telefono) == ("Luisa", "3112223344")
    assert set(Solicitud.objects.values_list("contacto_origen", flat=True)) == {contacto.pk}


def test_contacto_con_nombre_y_sin_telefono_marca_el_telefono(client, logistica, con_telefono):
    respuesta = client.post(RUTA, datos(contacto_destino_nombre="Jorge"))
    assert "Escriba el teléfono de quien recibe." in respuesta.content.decode()
    assert Solicitud.objects.count() == 0


def test_contacto_con_telefono_y_sin_nombre_marca_el_nombre(client, logistica, con_telefono):
    respuesta = client.post(RUTA, datos(contacto_origen_nombre=""))
    assert "Escriba el nombre de quien entrega." in respuesta.content.decode()


def test_el_formulario_pide_el_nombre_de_quien_entrega_y_de_quien_recibe(client, logistica):
    html = client.get(RUTA).content.decode()
    for etiqueta in ("Nombre de quien entrega", "Teléfono de quien entrega",
                     "Nombre de quien recibe", "Teléfono de quien recibe"):
        assert f">{etiqueta}</label>" in html
    assert "Contacto en el" not in html


SIN_QUIEN_ENTREGA = {"contacto_origen_nombre": "", "contacto_origen_telefono": ""}


def test_sin_quien_entrega_el_conductor_llama_a_quien_pidio_al_telefono_de_esa_llamada(
    client, logistica, con_telefono
):
    client.post(RUTA, datos(telefono="315 000 1122", **SIN_QUIEN_ENTREGA))
    solicitud = Solicitud.objects.get()
    contacto = solicitud.contacto_origen
    assert (contacto.nombre, contacto.telefono) == (con_telefono.nombre, "3150001122")
    assert solicitud.contacto_destino is None  # quien recibe no se supone


def test_sin_quien_entrega_ni_telefono_de_la_llamada_se_usa_el_guardado(
    client, logistica, con_telefono
):
    client.post(RUTA, datos(telefono="", **SIN_QUIEN_ENTREGA))
    assert Solicitud.objects.get().contacto_origen.telefono == "3001234567"


def test_sin_quien_entrega_un_cliente_nuevo_queda_como_a_quien_llamar(client, logistica):
    client.post(RUTA, datos(documento="1037612345", telefono="310 555 0000", nuevo_nombre="Pedro",
                            nuevo_tipo="particular", **SIN_QUIEN_ENTREGA))
    contacto = Solicitud.objects.get().contacto_origen
    assert (contacto.nombre, contacto.telefono) == ("Pedro", "3105550000")


def borrador_sin_quien_entrega(client):
    """Un borrador (sin destino) pedido desde un teléfono que no es el primero del cliente."""
    client.post(RUTA, datos(telefono="315 000 1122", destino="", **SIN_QUIEN_ENTREGA))
    return Solicitud.objects.get()


def test_el_borrador_no_muestra_como_escrito_a_quien_pidio_y_conserva_el_telefono_de_la_llamada(
    client, logistica, con_telefono
):
    solicitud = borrador_sin_quien_entrega(client)
    inicial = client.get(f"/solicitudes/{solicitud.pk}/completar/").context["formulario"].initial
    assert "contacto_origen_nombre" not in inicial
    assert "contacto_origen_telefono" not in inicial
    assert inicial["telefono"] == "3150001122"


def test_si_el_borrador_cambia_de_cliente_el_conductor_llama_al_nuevo(
    client, logistica, con_telefono
):
    solicitud = borrador_sin_quien_entrega(client)
    otro = Cliente.objects.create(nombre="Marta", tipo=TipoCliente.PARTICULAR, documento="1037612345")
    completar(client, solicitud, documento="1037612345", telefono="320 111 2233",
              **SIN_QUIEN_ENTREGA)
    solicitud.refresh_from_db()
    assert solicitud.solicitante == otro
    contacto = solicitud.contacto_origen
    assert (contacto.nombre, contacto.telefono) == ("Marta", "3201112233")


def test_si_el_borrador_cambia_de_telefono_el_conductor_llama_a_ese(
    client, logistica, con_telefono
):
    solicitud = borrador_sin_quien_entrega(client)
    completar(client, solicitud, telefono="320 111 2233", **SIN_QUIEN_ENTREGA)
    solicitud.refresh_from_db()
    assert solicitud.contacto_origen.telefono == "3201112233"


def test_el_borrador_si_muestra_a_otra_persona_que_entrega(client, logistica, con_telefono):
    client.post(RUTA, datos(destino=""))
    solicitud = Solicitud.objects.get()
    inicial = client.get(f"/solicitudes/{solicitud.pk}/completar/").context["formulario"].initial
    assert inicial["contacto_origen_nombre"] == "Luisa"
    assert inicial["contacto_origen_telefono"] == "3112223344"


# --- Vehículo ----------------------------------------------------------------------------------


def test_vin_invalido_se_rechaza_junto_al_campo(client, logistica, con_telefono):
    respuesta = client.post(RUTA, datos(vin="1HGCM82633A0O4352"))
    assert "sin I, O ni Q" in respuesta.content.decode()
    assert Solicitud.objects.count() == 0


def test_placa_y_vin_se_guardan_normalizados(client, logistica, con_telefono):
    client.post(RUTA, datos(placa="abc 123", vin="1hg-cm826 33a004352"))
    vehiculo = Vehiculo.objects.get()
    assert (vehiculo.placa, vehiculo.vin) == ("ABC123", VIN)


def test_solo_vin_sin_placa_en_traslado_queda_abierta(client, logistica, con_telefono):
    client.post(RUTA, datos(placa="", vin=VIN))
    assert Solicitud.objects.get().estado_registro == EstadoRegistro.ABIERTA


def test_vehiculo_sin_placa_ni_vin_cuenta_si_tiene_otros_datos(client, logistica, con_telefono):
    # La placa o el VIN se exigen al recoger (y en la 1a-07, según la configuración), no aquí.
    client.post(RUTA, datos(placa=""))
    solicitud = Solicitud.objects.get()
    assert solicitud.estado_registro == EstadoRegistro.ABIERTA
    assert solicitud.servicios.get().vehiculo.marca == "Mazda"


def test_vehiculo_ya_registrado_se_reutiliza_y_completa(client, logistica, con_telefono, nuevo_vehiculo):
    existente = nuevo_vehiculo(placa="ABC123")
    client.post(RUTA, datos(vin=VIN))
    assert Vehiculo.objects.count() == 1
    existente.refresh_from_db()
    assert (existente.vin, existente.marca) == (VIN, "Mazda")
    assert Servicio.objects.get().vehiculo == existente


def test_placa_y_vin_de_vehiculos_distintos_se_rechazan(client, logistica, con_telefono, nuevo_vehiculo):
    nuevo_vehiculo(placa="ABC123")
    nuevo_vehiculo(placa="XYZ789", vin=VIN)
    respuesta = client.post(RUTA, datos(vin=VIN))
    assert "Ese VIN ya es del vehículo XYZ789" in respuesta.content.decode()
    assert Solicitud.objects.count() == 0


# --- Programada --------------------------------------------------------------------------------


def test_hora_programada_se_guarda_en_utc_desde_la_hora_de_colombia(client, logistica, con_telefono):
    client.post(RUTA, datos(programada_para="2026-11-20T14:30"))
    programada = Solicitud.objects.get().programada_para
    assert programada == datetime(2026, 11, 20, 19, 30, tzinfo=UTC)


def test_sin_hora_programada_es_inmediato(client, logistica, con_telefono):
    respuesta = client.post(RUTA, datos(), follow=True)
    assert Solicitud.objects.get().programada_para is None
    assert "Inmediato" in respuesta.content.decode()


def test_hora_programada_incompleta_se_rechaza(client, logistica, con_telefono):
    respuesta = client.post(RUTA, datos(programada_para="2026-11-20"))
    assert "Escriba la fecha y la hora completas." in respuesta.content.decode()
    assert Solicitud.objects.count() == 0


# --- Detalle -----------------------------------------------------------------------------------


def test_detalle_de_un_borrador_dice_que_falta(client, logistica, cliente):
    from tests.conftest import crear_solicitud

    solicitud = crear_solicitud(cliente, destino="", estado_registro=EstadoRegistro.BORRADOR)
    html = client.get(f"/solicitudes/{solicitud.pk}/").content.decode()
    assert "<strong>Borrador.</strong> Para abrirla y poder asignarla falta el destino y al menos un vehículo." in html


def test_detalle_de_una_solicitud_que_no_existe_da_404(client, logistica):
    assert client.get("/solicitudes/999999/").status_code == 404


def test_faltantes_de_una_solicitud_guardada(cliente):
    from tests.conftest import crear_solicitud

    solicitud = crear_solicitud(cliente, origen="", estado_registro=EstadoRegistro.BORRADOR)
    assert registro.faltantes_de(solicitud) == [Faltante.ORIGEN, Faltante.VEHICULO]
