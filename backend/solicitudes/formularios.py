"""Formularios de solicitudes: validan y normalizan lo digitado; no guardan nada.

- `FormularioSolicitud`: el orden de los campos es el de una llamada en curso: quién llama, qué
  servicio, de dónde a dónde, cuándo, si un evento tiene regreso y quién paga.
- `FormularioVehiculos`: una fila por vehículo (cada vehículo es un servicio); se agregan filas
  con HTMX y, al completar un borrador, una fila de un servicio ya guardado se puede quitar.
- `FormularioNoConcretada`: motivo y detalle para cerrar una solicitud que no se concretó.
- `FormularioCambioVehiculo`: el vehículo que sale en lugar del pedido, el motivo y qué pasa con el
  que no salió.
- `FormularioAsignacion`: el conductor (con su disponibilidad) para asignar o reasignar un servicio.

Lo que guarda es `solicitudes/registro.py`.
"""
from datetime import datetime

from django import forms
from django.urls import reverse_lazy
from django.utils import timezone

from clientes.models import (
    Cliente,
    TipoCliente,
    cliente_con_documento,
    clientes_con_telefono,
    clientes_sin_documento,
)
from nucleo.cambio_vehiculo import VehiculoAnterior
from nucleo.identificacion import (
    DocumentoInvalido,
    NumeroBodegaInvalido,
    TelefonoInvalido,
    VinInvalido,
    normalizar_documento,
    normalizar_numero_bodega,
    normalizar_placa,
    normalizar_telefono,
    normalizar_vin,
    validar_numero_bodega,
    validar_vin,
)
from nucleo.tipos import TipoServicio

from .models import OPCIONES_TIPO_SERVICIO, MotivoNoConcretada, Servicio, Solicitud, Vehiculo
from .registro import (
    ClienteNuevo,
    DatosContacto,
    DatosRegistro,
    DatosVehiculo,
    VehiculoEnConflicto,
    entrega_quien_pide,
    vehiculo_existente,
)

FORMATO_FECHA_HORA = "%Y-%m-%dT%H:%M"
LARGO_PLACA = Vehiculo._meta.get_field("placa").max_length
LARGO_REFERENCIA = Servicio._meta.get_field("referencia_externa").max_length
PREFIJO_VEHICULOS = "vehiculos"
SI, NO = "si", "no"
CLIENTE_NUEVO = "nuevo"
MAXIMO_CANDIDATOS = 30
QUIEN_ATIENDE = {"origen": "quien entrega", "destino": "quien recibe"}
AYUDA_ENTREGA = (
    "Si lo deja vacío, el conductor llama a quien pide el servicio. Si pide una aseguradora o un "
    "concesionario, escriba quién entrega."
)
AYUDA_RECIBE = "Opcional. Si lo deja vacío, el conductor no tendrá a quién llamar."
# Lo que se manda al buscar, para que el fragmento conserve lo ya elegido o digitado.
CAMPOS_BUSQUEDA = {
    "solicitante": ("documento", "telefono", "cliente", "nuevo_nombre", "nuevo_tipo"),
    "pagador": ("pagador_documento", "pagador_cliente"),
}


def candidatos_a_solicitante(documento: str, telefono: str, solicitud=None) -> list[Cliente]:
    """Clientes ya guardados que podrían ser quien llama cuando su cédula o NIT no lo dice.

    Son los que tienen ese teléfono (y el del borrador que se completa). Si se escribió una cédula o
    NIT que nadie tiene, solo cuentan los que aún no tienen ninguna. Nunca se elige uno solo: el
    teléfono no identifica al cliente, así que lo confirma quien atiende."""
    candidatos = {c.pk: c for c in clientes_con_telefono(telefono).order_by("nombre")}
    if solicitud is not None and not solicitud.solicitante.documento:
        candidatos.setdefault(solicitud.solicitante_id, solicitud.solicitante)
    return [c for c in candidatos.values() if not documento or not c.documento]


def candidatos_a_pagador(solicitud=None) -> list[Cliente]:
    """Clientes sin cédula o NIT, para ponerle a uno la que se escribió en quien paga. Quien llama
    no se ofrece: su cédula va arriba, y si paga él, el pagador se deja vacío."""
    candidatos = {c.pk: c for c in clientes_sin_documento().order_by("nombre")[:MAXIMO_CANDIDATOS]}
    if solicitud is not None and solicitud.pagador_id and not solicitud.pagador.documento:
        candidatos.setdefault(solicitud.pagador_id, solicitud.pagador)
    if solicitud is not None:
        candidatos.pop(solicitud.solicitante_id, None)
    return list(candidatos.values())


def _busqueda_htmx(para, **otros):
    """Atributos del campo que busca al cliente sin recargar la página."""
    return {
        "autocomplete": "off",
        "hx-get": reverse_lazy("buscar_cliente"),
        "hx-trigger": "input changed delay:300ms, change",
        "hx-target": f"#resultado-{para}",
        "hx-include": ", ".join(f"[name={campo}]" for campo in CAMPOS_BUSQUEDA[para]),
        "hx-vals": f'{{"para": "{para}"}}',
        "hx-sync": f"#resultado-{para}:replace",
        **otros,
    }


def _texto(etiqueta, largo, **otros):
    return forms.CharField(label=etiqueta, max_length=largo, required=False, **otros)


def _fecha_hora(etiqueta, ayuda):
    return forms.DateTimeField(
        label=etiqueta,
        required=False,
        input_formats=[FORMATO_FECHA_HORA],
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format=FORMATO_FECHA_HORA),
        help_text=ayuda,
        error_messages={"invalid": "Escriba la fecha y la hora completas."},
    )


def _exigir_hora(formulario, campo):
    """Django también acepta solo la fecha (y la deja a medianoche): aquí se exige la hora."""
    texto = (formulario.data.get(formulario.add_prefix(campo)) or "").strip()
    if texto:
        try:
            datetime.strptime(texto, FORMATO_FECHA_HORA)
        except ValueError as error:
            raise forms.ValidationError("Escriba la fecha y la hora completas.") from error
    return formulario.cleaned_data[campo]


class FormularioSolicitud(forms.Form):
    documento = forms.CharField(
        label="Cédula o NIT",
        max_length=30,
        required=False,
        help_text="Si ya es cliente, aparece al escribirla. Sin ella queda en borrador.",
        widget=forms.TextInput(attrs=_busqueda_htmx("solicitante", autofocus=True)),
    )
    telefono = forms.CharField(
        label="Teléfono de quien llama",
        max_length=30,
        required=False,
        help_text="También ayuda a encontrarlo si no la da.",
        widget=forms.TextInput(attrs=_busqueda_htmx("solicitante", type="tel")),
    )
    # El cliente guardado que se eligió entre los candidatos (su número interno), o "nuevo".
    cliente = forms.CharField(required=False)
    nuevo_nombre = _texto("Nombre del cliente nuevo", 200)
    nuevo_tipo = forms.ChoiceField(
        label="Tipo de cliente",
        required=False,
        choices=[("", "Elija el tipo")] + TipoCliente.choices,
    )
    tipo = forms.ChoiceField(
        label="Tipo de servicio",
        required=False,
        choices=[("", "Elija el tipo")] + OPCIONES_TIPO_SERVICIO,
    )
    origen = _texto("Origen", 300)
    contacto_origen_nombre = _texto("Nombre de quien entrega", 120, help_text=AYUDA_ENTREGA)
    contacto_origen_telefono = _texto(
        "Teléfono de quien entrega", 30, widget=forms.TextInput(attrs={"type": "tel"})
    )
    destino = _texto("Destino", 300, help_text="Opcional en un desvare.")
    contacto_destino_nombre = _texto("Nombre de quien recibe", 120, help_text=AYUDA_RECIBE)
    contacto_destino_telefono = _texto(
        "Teléfono de quien recibe", 30, widget=forms.TextInput(attrs={"type": "tel"})
    )
    programada_para = _fecha_hora(
        "Programada para", "Déjelo vacío si es inmediato. Hora de Colombia."
    )
    tiene_regreso = forms.ChoiceField(
        label="¿Tiene regreso?",
        required=False,
        choices=[(SI, "Sí"), (NO, "No")],
        widget=forms.RadioSelect,
    )
    fecha_regreso = _fecha_hora("Fecha y hora del regreso", "Hora de Colombia.")
    pagador_documento = forms.CharField(
        label="Cédula o NIT del pagador",
        max_length=30,
        required=False,
        help_text="Solo si paga otro cliente ya registrado. Vacío = paga quien llama.",
        widget=forms.TextInput(attrs=_busqueda_htmx("pagador")),
    )
    pagador_cliente = forms.CharField(required=False)

    # Solo al completar un borrador cuyo pagador no es el solicitante: el pagador se conserva
    # aunque no tenga cédula o NIT, y solo cambia si se busca otro o se marca `paga_solicitante`.
    pagador_actual = forms.IntegerField(required=False, widget=forms.HiddenInput)
    paga_solicitante = forms.BooleanField(
        label="Que pague quien llama (en vez del pagador actual)", required=False
    )

    solicitante: Cliente | None = None
    pagador: Cliente | None = None

    def __init__(self, *args, solicitud: Solicitud | None = None, **kwargs):
        super().__init__(*args, **kwargs)
        self.solicitud = solicitud
        if solicitud is not None:
            for campo, para in (
                ("documento", "solicitante"),
                ("telefono", "solicitante"),
                ("pagador_documento", "pagador"),
            ):
                self.fields[campo].widget.attrs["hx-vals"] = (
                    f'{{"para": "{para}", "borrador": "{solicitud.pk}"}}'
                )

    @property
    def pagador_a_conservar(self) -> Cliente | None:
        """El pagador del borrador, si es distinto del solicitante (None en otro caso)."""
        s = self.solicitud
        if s is None or s.pagador_id is None or s.pagador_id == s.solicitante_id:
            return None
        return s.pagador

    def _pagador(self, datos):
        """Quién paga. Sin cédula o NIT de pagador: en un registro nuevo, quien llama; al completar
        un borrador, el pagador que ya tenía, salvo que se marque `paga_solicitante`. El
        pagador nunca cambia por ausencia de un dato."""
        conservar = self.pagador_a_conservar
        mostrado = datos.get("pagador_actual")
        if mostrado is not None and (conservar is None or mostrado != conservar.pk):
            # El formulario se abrió con otro pagador: otra persona lo cambió mientras tanto.
            self.add_error(
                None, "El pagador de esta solicitud cambió mientras tanto. Recargue la página."
            )
            return
        documento = datos.get("pagador_documento")
        if documento:
            del_borrador = conservar is not None and documento == conservar.documento
            if documento == datos.get("documento") or (del_borrador and datos["paga_solicitante"]):
                return  # paga quien llama
            self.pagador = cliente_con_documento(documento) or _elegido(
                datos.get("pagador_cliente"), candidatos_a_pagador(self.solicitud)
            )
            if self.pagador is None:
                self.add_error(
                    "pagador_documento", "No hay ningún cliente con esa cédula o NIT."
                )
        elif conservar is not None and not datos.get("paga_solicitante"):
            self.pagador = conservar

    # --- Campos -----------------------------------------------------------------------------

    def clean_documento(self):
        return _documento(self.cleaned_data["documento"])

    def clean_telefono(self):
        texto = self.cleaned_data["telefono"]
        return _telefono(texto) if texto.strip() else ""

    def clean_pagador_documento(self):
        return _documento(self.cleaned_data["pagador_documento"])

    def clean_programada_para(self):
        return _exigir_hora(self, "programada_para")

    def clean_fecha_regreso(self):
        return _exigir_hora(self, "fecha_regreso")

    def clean_tipo(self):
        tipo = self.cleaned_data["tipo"]
        if not tipo:
            raise forms.ValidationError("Elija el tipo de servicio.")
        return tipo

    # --- Conjunto ---------------------------------------------------------------------------

    def clean(self):
        datos = super().clean()
        self._solicitante(datos)
        for lugar in ("origen", "destino"):
            self._contacto(datos, lugar)
        self._regreso(datos)
        if "pagador_documento" not in self.errors:
            self._pagador(datos)
        return datos

    def _solicitante(self, datos):
        """Quién llama: el cliente de la cédula o NIT; si nadie la tiene o no la dio, el que se
        eligió entre los candidatos o uno nuevo."""
        if "documento" in self.errors or "telefono" in self.errors:
            return
        documento, telefono = datos["documento"], datos["telefono"]
        if documento:
            self.solicitante = cliente_con_documento(documento)
        if self.solicitante is not None:
            if not telefono and not self.solicitante.telefonos.exists():
                self.add_error("telefono", "Escriba el teléfono de quien llama.")
            return
        if not telefono:
            self.add_error("telefono", "Escriba el teléfono de quien llama.")
            return
        candidatos = candidatos_a_solicitante(documento, telefono, self.solicitud)
        if candidatos and datos.get("cliente") != CLIENTE_NUEVO:
            self.solicitante = _elegido(datos.get("cliente"), candidatos)
            if self.solicitante is None:
                self.add_error("cliente", "Elija si es uno de estos clientes o uno nuevo.")
            return
        if not datos.get("nuevo_nombre", "").strip():
            self.add_error("nuevo_nombre", "Escriba el nombre del cliente nuevo.")
        if not datos.get("nuevo_tipo"):
            self.add_error("nuevo_tipo", "Elija el tipo de cliente.")

    def _contacto(self, datos, lugar):
        """Nombre y teléfono van juntos: con uno solo, el error queda junto al que falta."""
        campo_nombre, campo_telefono = f"contacto_{lugar}_nombre", f"contacto_{lugar}_telefono"
        if campo_nombre in self.errors or campo_telefono in self.errors:
            return
        nombre, texto = datos.get(campo_nombre, ""), datos.get(campo_telefono, "")
        quien = QUIEN_ATIENDE[lugar]
        if nombre and not texto:
            self.add_error(campo_telefono, f"Escriba el teléfono de {quien}.")
        elif texto and not nombre:
            self.add_error(campo_nombre, f"Escriba el nombre de {quien}.")
        elif nombre:
            try:
                datos[campo_telefono] = normalizar_telefono(texto)
            except TelefonoInvalido as error:
                self.add_error(campo_telefono, _mensaje_telefono(error))

    def _regreso(self, datos):
        """En un evento con regreso, la fecha del regreso va con la respuesta (la base lo exige)."""
        if datos.get("tipo") != TipoServicio.EVENTO or "fecha_regreso" in self.errors:
            return
        if datos.get("tiene_regreso") == SI and not datos.get("fecha_regreso"):
            self.add_error("fecha_regreso", "Escriba la fecha y la hora del regreso.")

    # --- Salida -----------------------------------------------------------------------------

    def datos_registro(self, vehiculos: tuple[DatosVehiculo, ...]) -> DatosRegistro:
        """Lo validado, listo para `registro.registrar_solicitud` o `completar_borrador`."""
        d = self.cleaned_data
        cliente_nuevo = None
        if self.solicitante is None:
            cliente_nuevo = ClienteNuevo(
                d["nuevo_nombre"], d["nuevo_tipo"], d["telefono"], d["documento"]
            )
        respuesta = {SI: True, NO: False}.get(d["tiene_regreso"])
        return DatosRegistro(
            tipo=d["tipo"],
            solicitante=self.solicitante,
            cliente_nuevo=cliente_nuevo,
            pagador=self.pagador,
            documento=d["documento"],
            telefono=d["telefono"],
            documento_pagador=d["pagador_documento"],
            origen=d["origen"],
            destino=d["destino"],
            contacto_origen=self._datos_contacto("origen"),
            contacto_destino=self._datos_contacto("destino"),
            vehiculos=vehiculos,
            programada_para=d["programada_para"],
            tiene_regreso=respuesta,
            fecha_regreso=d["fecha_regreso"] if respuesta else None,
        )

    def _datos_contacto(self, lugar):
        nombre = self.cleaned_data[f"contacto_{lugar}_nombre"].strip()
        if not nombre:
            return None
        return DatosContacto(nombre, self.cleaned_data[f"contacto_{lugar}_telefono"])


def inicial_de(solicitud: Solicitud) -> dict:
    """Los datos de un borrador para mostrarlos en el formulario al completarlo."""
    pagador_documento, pagador_actual = "", None
    if solicitud.pagador_id != solicitud.solicitante_id:
        pagador_documento = solicitud.pagador.documento_visible
        pagador_actual = solicitud.pagador_id
    regreso = {True: SI, False: NO}.get(solicitud.tiene_regreso, "")
    inicial = {
        "documento": solicitud.solicitante.documento_visible,
        "telefono": _primer_telefono(solicitud.solicitante),
        "cliente": "" if solicitud.solicitante.documento else str(solicitud.solicitante_id),
        "tipo": solicitud.tipo,
        "origen": solicitud.origen,
        "destino": solicitud.destino,
        "programada_para": _hora_local(solicitud.programada_para),
        "tiene_regreso": regreso,
        "fecha_regreso": _hora_local(solicitud.fecha_regreso),
        "pagador_documento": pagador_documento,
        "pagador_actual": pagador_actual,
    }
    for lugar in ("origen", "destino"):
        contacto = getattr(solicitud, f"contacto_{lugar}")
        if lugar == "origen" and entrega_quien_pide(solicitud):
            inicial["telefono"] = contacto.telefono  # el de esa llamada
        elif contacto is not None:
            inicial[f"contacto_{lugar}_nombre"] = contacto.nombre
            inicial[f"contacto_{lugar}_telefono"] = contacto.telefono
    return inicial


def _elegido(valor, candidatos) -> Cliente | None:
    return next((c for c in candidatos if str(c.pk) == valor), None)


def _documento(texto) -> str:
    if not texto.strip():
        return ""
    try:
        return normalizar_documento(texto)
    except DocumentoInvalido as error:
        raise forms.ValidationError(str(error)) from error


def _primer_telefono(cliente) -> str:
    telefono = cliente.telefonos.order_by("pk").first()
    return telefono.numero if telefono else ""


def _hora_local(momento):
    return timezone.localtime(momento) if momento else None


# --- Vehículos ---------------------------------------------------------------------------------


class FormularioVehiculo(forms.Form):
    """Una fila: un vehículo, que será un servicio de la solicitud."""

    servicio = forms.IntegerField(required=False, widget=forms.HiddenInput)
    placa = _texto("Placa", 20)
    vin = _texto("VIN", 25)
    numero_bodega = _texto(
        "Número de bodega",
        30,
        help_text="Si no tiene placa ni VIN a mano: el número con que lo tienen en la bodega.",
    )
    marca = _texto("Marca", 60)
    linea = _texto("Línea", 60)
    color = _texto("Color", 40)
    referencia_externa = _texto(
        "Referencia externa",
        LARGO_REFERENCIA,
        help_text="Número de caso. Obligatoria si paga una aseguradora.",
    )
    quitar = forms.BooleanField(label="Quitar este vehículo", required=False)

    def clean_placa(self):
        placa = normalizar_placa(self.cleaned_data["placa"])
        if len(placa) > LARGO_PLACA:
            raise forms.ValidationError(
                f"La placa tiene como máximo {LARGO_PLACA} letras o dígitos."
            )
        return placa

    def clean_vin(self):
        vin = normalizar_vin(self.cleaned_data["vin"])
        if vin:
            try:
                validar_vin(vin)
            except VinInvalido as error:
                raise forms.ValidationError(str(error)) from error
        return vin

    def clean_numero_bodega(self):
        numero = normalizar_numero_bodega(self.cleaned_data["numero_bodega"])
        if numero:
            try:
                validar_numero_bodega(numero)
            except NumeroBodegaInvalido as error:
                raise forms.ValidationError(str(error)) from error
        return numero

    def clean(self):
        datos = super().clean()
        if self.errors:
            return datos
        fila = self.datos()
        if fila.servicio_id is not None and not fila.quitar and not fila.tiene_datos:
            self.add_error("placa", "Escriba los datos del vehículo o marque Quitar.")
        elif fila.servicio_id is None and not fila.tiene_datos and fila.referencia_externa:
            self.add_error(
                "placa", "Escriba la placa, el VIN, el número de bodega u otro dato del vehículo."
            )
        if fila.quitar:
            return datos
        try:
            vehiculo_existente(fila.placa, fila.vin)
        except VehiculoEnConflicto as error:
            self.add_error(error.campo, str(error))
        return datos

    def datos(self) -> DatosVehiculo:
        d = self.cleaned_data
        return DatosVehiculo(
            placa=d.get("placa", ""),
            vin=d.get("vin", ""),
            numero_bodega=d.get("numero_bodega", ""),
            marca=d.get("marca", ""),
            linea=d.get("linea", ""),
            color=d.get("color", ""),
            referencia_externa=d.get("referencia_externa", "").strip(),
            servicio_id=d.get("servicio"),
            quitar=bool(d.get("servicio") is not None and d.get("quitar")),
        )


class BaseFormularioVehiculos(forms.BaseFormSet):
    """Las filas de vehículos. `servicios` son los servicios del borrador que se pueden editar."""

    def __init__(self, *args, servicios=frozenset(), **kwargs):
        kwargs.setdefault("prefix", PREFIJO_VEHICULOS)
        super().__init__(*args, **kwargs)
        self.servicios = frozenset(servicios)

    def clean(self):
        if any(self.errors):
            return
        vistos = {}
        for fila in self.forms:
            datos = fila.datos()
            if datos.servicio_id is not None and datos.servicio_id not in self.servicios:
                raise forms.ValidationError("Un vehículo no es de esta solicitud. Recargue la página.")
            if datos.quitar:
                continue
            for campo in ("placa", "vin"):
                valor = getattr(datos, campo)
                if not valor:
                    continue
                if (campo, valor) in vistos:
                    fila.add_error(campo, "Este vehículo ya está en otra fila.")
                vistos[(campo, valor)] = fila

    def datos(self) -> tuple[DatosVehiculo, ...]:
        """Las filas con algo digitado (o que quitan un servicio), en orden."""
        filas = (fila.datos() for fila in self.forms)
        return tuple(f for f in filas if f.tiene_datos or f.servicio_id is not None)


FormularioVehiculos = forms.formset_factory(
    FormularioVehiculo, formset=BaseFormularioVehiculos, extra=0
)


def inicial_vehiculos(servicios) -> list[dict]:
    """Una fila por servicio del borrador; sin servicios, una fila vacía."""
    filas = [
        {
            "servicio": s.pk,
            "placa": s.vehiculo.placa,
            "vin": s.vehiculo.vin,
            "numero_bodega": s.vehiculo.numero_bodega,
            "marca": s.vehiculo.marca,
            "linea": s.vehiculo.linea,
            "color": s.vehiculo.color,
            "referencia_externa": s.referencia_externa,
        }
        for s in servicios
    ]
    return filas or [{}]


def fila_vehiculo(indice: int) -> FormularioVehiculo:
    """Una fila nueva y vacía para agregar con HTMX (la posición `indice` del conjunto)."""
    return FormularioVehiculo(prefix=f"{PREFIJO_VEHICULOS}-{indice}")


# --- No concretada -----------------------------------------------------------------------------


class FormularioNoConcretada(forms.Form):
    motivo = forms.ChoiceField(
        label="Motivo",
        choices=[("", "Elija el motivo")] + MotivoNoConcretada.choices,
        error_messages={"required": "Elija el motivo por el que no se concretó."},
    )
    detalle = forms.CharField(
        label="Detalle",
        required=False,
        max_length=500,
        widget=forms.Textarea(attrs={"rows": 2}),
    )


class FormularioCancelacion(forms.Form):
    """Cancelar un servicio de la solicitud que no haya terminado, con su motivo."""

    servicio = forms.TypedChoiceField(
        label="Servicio",
        coerce=int,
        error_messages={
            "required": "Elija el servicio que se cancela.",
            "invalid_choice": "Ese servicio ya terminó o no es de esta solicitud.",
        },
    )
    motivo = forms.CharField(
        label="Motivo",
        max_length=500,
        error_messages={"required": "Escriba por qué se cancela."},
        widget=forms.Textarea(attrs={"rows": 2}),
    )

    def __init__(self, *args, servicios, **kwargs):
        super().__init__(*args, **kwargs)
        opciones = []
        for s in servicios:
            regreso = " · regreso" if s.regreso_de_id else ""
            opciones.append((s.pk, f"N.º {s.pk} · {s.vehiculo}{regreso} · {s.get_estado_display()}"))
        # Con uno solo no hay nada que elegir.
        self.fields["servicio"].choices = (
            opciones if len(opciones) == 1 else [("", "Elija el servicio"), *opciones]
        )


class FormularioCambioVehiculo(FormularioVehiculo):
    """El vehículo que sale en lugar del que no estaba listo."""

    servicio = None  # la fila de un borrador; aquí el servicio va en la ruta
    quitar = None

    vehiculo_visto = forms.IntegerField(widget=forms.HiddenInput)
    motivo = forms.CharField(
        label="Motivo",
        max_length=500,
        error_messages={"required": "Escriba por qué se cambia el vehículo."},
        widget=forms.Textarea(
            attrs={"rows": 2, "placeholder": "Por ejemplo: no estaba alistado"}
        ),
    )
    anterior = forms.ChoiceField(
        label="¿Qué pasa con él?",
        choices=[
            (VehiculoAnterior.QUEDA_PENDIENTE.value, "Queda pendiente para otro viaje"),
            (VehiculoAnterior.YA_NO_VA.value, "Ya no va"),
        ],
        error_messages={"required": "Elija si queda pendiente o ya no va."},
        widget=forms.RadioSelect,
    )

    def clean(self):
        datos = super().clean()
        campos = ("placa", "vin", "numero_bodega")
        if not any(datos.get(c) or c in self.errors for c in campos):
            self.add_error("placa", "Escriba la placa, el VIN o el número de bodega del que sale.")
        return datos


class SelectConDeshabilitadas(forms.Select):
    """Un select en el que algunas opciones se ven pero no se pueden elegir."""

    def __init__(self, *args, deshabilitadas=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.deshabilitadas = {str(valor) for valor in deshabilitadas}

    def create_option(self, name, value, *args, **kwargs):
        opcion = super().create_option(name, value, *args, **kwargs)
        if str(value) in self.deshabilitadas:
            opcion["attrs"]["disabled"] = True
        return opcion


def describir_disponibilidad(disponibilidad) -> str:
    """Texto de un conductor en la lista para elegir: grúa, carga o por qué está bloqueado."""
    nombre = disponibilidad.conductor.nombre
    if disponibilidad.bloqueado:
        return f"{nombre} · bloqueado: {' '.join(disponibilidad.motivos)}"
    grua = disponibilidad.grua
    puestos = "1 puesto" if grua.capacidad == 1 else f"{grua.capacidad} puestos"
    return (
        f"{nombre} · {grua.placa}, {puestos} · {disponibilidad.no_terminales} en ronda, "
        f"{disponibilidad.montados} montados"
    )


class FormularioAsignacion(forms.Form):
    """Elegir conductor para asignar o reasignar un servicio. Los bloqueados se ven deshabilitados
    con su motivo; si de todos modos llegan, la operación los rechaza."""

    conductor = forms.TypedChoiceField(
        label="Conductor",
        coerce=int,
        error_messages={
            "required": "Elija el conductor.",
            "invalid_choice": "Elija un conductor de la lista.",
        },
    )
    motivo = forms.CharField(
        label="Motivo del cambio (opcional)", required=False, max_length=200
    )

    def __init__(self, *args, disponibilidades, excluir=None, **kwargs):
        super().__init__(*args, **kwargs)
        opciones = [
            (d.conductor.pk, describir_disponibilidad(d))
            for d in disponibilidades
            if d.conductor.pk != excluir
        ]
        campo = self.fields["conductor"]
        campo.choices = [("", "Elija el conductor")] + opciones
        campo.widget = SelectConDeshabilitadas(
            choices=campo.choices,
            deshabilitadas=[d.conductor.pk for d in disponibilidades if d.bloqueado],
        )


def _mensaje_telefono(error: TelefonoInvalido) -> str:
    return str(error).split(";")[0] + "."


def _telefono(texto):
    try:
        return normalizar_telefono(texto)
    except TelefonoInvalido as error:
        raise forms.ValidationError(_mensaje_telefono(error)) from error
