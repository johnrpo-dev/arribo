"""Clientes: quién pide y quién paga, sus teléfonos, las personas en origen o destino y sus tarifas.

Un cliente se identifica por su cédula o NIT (decisión del dueño, 22/12/2026): no hay dos con el
mismo número. El teléfono solo ayuda a encontrarlo y puede ser de varios clientes. El documento queda
vacío mientras no se sabe (sus solicitudes quedan en borrador) y en clientes anteriores a la regla.

Nada se borra: un cliente se desactiva y una tarifa deja de estar vigente. Las reglas viven en la
base de datos (restricciones); `clean()` las repite solo para que el admin muestre un mensaje en
español en vez de un error de base. Los teléfonos se guardan normalizados con
`nucleo/identificacion.py`, así que se encuentran aunque se digiten con espacios, guiones o +57.
"""
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Func, Q, Value
from django.db.models.lookups import IContains

from nucleo.busqueda import CON_TILDE, SIN_TILDE, quitar_tildes
from nucleo.identificacion import (
    PATRON_DOCUMENTO,
    DocumentoInvalido,
    TelefonoInvalido,
    documento_visible,
    normalizar_documento,
    normalizar_telefono,
)
from nucleo.tipos import TipoServicio

SOLO_DIGITOS = r"^[0-9]+$"
# Se guardan como mucho 15 dígitos, pero el campo admite el texto tal como se digita
# ("+57 300 123 4567") para que el admin lo normalice en vez de rechazarlo por largo.
LARGO_TELEFONO_DIGITADO = 30


def _normalizar_campo_telefono(instancia, campo):
    """Para clean(): normaliza el campo o deja el error atado a él, en español."""
    try:
        setattr(instancia, campo, normalizar_telefono(getattr(instancia, campo)))
    except TelefonoInvalido as error:
        raise ValidationError({campo: str(error)}) from error


class TipoCliente(models.TextChoices):
    PARTICULAR = "particular", "Particular"
    CONCESIONARIO = "concesionario", "Concesionario"
    ASEGURADORA = "aseguradora", "Aseguradora o empresa de asistencia"


class ModalidadCobro(models.TextChoices):
    POR_SERVICIO = "por_servicio", "Por servicio"
    POR_CORTE = "por_corte", "Por corte"


class Cliente(models.Model):
    """Un mismo cliente puede ser quien pide el servicio y quien lo paga."""

    Tipo = TipoCliente
    ModalidadCobro = ModalidadCobro

    nombre = models.CharField("nombre", max_length=200)
    tipo = models.CharField("tipo", max_length=20, choices=Tipo.choices)
    # Solo el número, sin dígito de verificación; el campo admite el texto tal como se digita.
    documento = models.CharField(
        "cédula o NIT",
        max_length=30,
        blank=True,
        help_text="Con o sin puntos; el dígito de verificación, después del guion.",
    )
    modalidad_cobro = models.CharField(
        "modalidad de cobro",
        max_length=20,
        choices=ModalidadCobro.choices,
        default=ModalidadCobro.POR_SERVICIO,
    )
    # Datos de facturación (1a-19b): salen en la orden de facturación de lo que este cliente paga.
    razon_social = models.CharField(
        "razón social", max_length=200, blank=True, help_text="Si es distinta del nombre."
    )
    direccion = models.CharField("dirección de facturación", max_length=200, blank=True)
    ciudad = models.CharField("ciudad", max_length=80, blank=True)
    correo_facturacion = models.EmailField("correo de facturación", blank=True)
    firma_obligatoria = models.BooleanField("firma obligatoria", default=False)
    notas = models.TextField("notas", blank=True)
    activo = models.BooleanField("activo", default=True)
    es_demo = models.BooleanField(
        "dato de demostración",
        default=False,
        editable=False,
        help_text="Dato ficticio de demostración; el comando de borrado de la demo lo quita.",
    )

    class Meta:
        verbose_name = "cliente"
        verbose_name_plural = "clientes"
        ordering = ("nombre",)
        constraints = (
            models.CheckConstraint(
                condition=Q(tipo__in=TipoCliente.values),
                name="cliente_tipo_valido",
                violation_error_message="Tipo de cliente desconocido.",
            ),
            models.CheckConstraint(
                condition=Q(modalidad_cobro__in=ModalidadCobro.values),
                name="cliente_modalidad_cobro_valida",
                violation_error_message="Modalidad de cobro desconocida.",
            ),
            models.CheckConstraint(
                condition=Q(documento="") | Q(documento__regex=PATRON_DOCUMENTO),
                name="cliente_documento_solo_numero",
                violation_error_message="La cédula o el NIT va solo con números.",
            ),
            models.UniqueConstraint(
                fields=("documento",),
                condition=~Q(documento=""),
                name="cliente_documento_unico",
                violation_error_message="Ya hay un cliente con esa cédula o NIT.",
            ),
        )

    def __str__(self):
        return self.nombre

    def clean(self):
        guardado = Cliente.objects.filter(pk=self.pk).values_list("documento", flat=True).first()
        if not (self.documento or "").strip():
            if guardado:
                raise ValidationError(
                    {"documento": "La cédula o NIT no se quita; si está mal, corríjala."}
                )
            self.documento = ""
            return
        try:
            self.documento = normalizar_documento(self.documento)
        except DocumentoInvalido as error:
            raise ValidationError({"documento": str(error)}) from error
        otro = Cliente.objects.exclude(pk=self.pk).filter(documento=self.documento).first()
        if otro is not None:
            raise ValidationError(
                {"documento": f"La cédula o NIT {otro.documento_visible} ya es de {otro}."}
            )

    def save(self, *args, **kwargs):
        if self.documento:
            self.documento = normalizar_documento(self.documento)
        super().save(*args, **kwargs)

    @property
    def documento_visible(self) -> str:
        return documento_visible(self.documento)

    @property
    def nombre_para_facturar(self) -> str:
        return self.razon_social or self.nombre

    def datos_de_facturacion_que_faltan(self) -> list[str]:
        """Lo que el facturador necesita y el cliente aún no tiene."""
        faltan = []
        if not self.documento.strip():
            faltan.append("cédula o NIT")
        if not self.direccion.strip():
            faltan.append("dirección")
        if not self.ciudad.strip():
            faltan.append("ciudad")
        return faltan


class TelefonoCliente(models.Model):
    """Un teléfono de un cliente. Ayuda a encontrarlo, no lo identifica: la misma persona puede
    llamar por dos empresas, así que el número puede estar en varios clientes."""

    cliente = models.ForeignKey(
        Cliente, verbose_name="cliente", on_delete=models.PROTECT, related_name="telefonos"
    )
    numero = models.CharField(
        "número",
        max_length=LARGO_TELEFONO_DIGITADO,
        db_index=True,
        help_text="Se guarda solo con dígitos, sin +57.",
    )
    etiqueta = models.CharField(
        "etiqueta", max_length=40, blank=True, help_text="Opcional, por ejemplo: oficina, gerente."
    )

    class Meta:
        verbose_name = "teléfono de cliente"
        verbose_name_plural = "teléfonos de cliente"
        ordering = ("numero",)
        constraints = (
            models.CheckConstraint(
                condition=Q(numero__regex=SOLO_DIGITOS),
                name="telefono_cliente_solo_digitos",
                violation_error_message="El teléfono va solo con dígitos.",
            ),
            models.UniqueConstraint(
                fields=("cliente", "numero"),
                name="telefono_unico_por_cliente",
                violation_error_message="Ese teléfono ya está en el cliente.",
            ),
        )

    def __str__(self):
        return self.numero

    def clean(self):
        _normalizar_campo_telefono(self, "numero")

    def save(self, *args, **kwargs):
        self.numero = normalizar_telefono(self.numero)
        super().save(*args, **kwargs)


class Contacto(models.Model):
    """Persona en el origen o destino de un servicio. Puede repetirse: el teléfono no es único."""

    nombre = models.CharField("nombre", max_length=120)
    telefono = models.CharField(
        "teléfono",
        max_length=LARGO_TELEFONO_DIGITADO,
        help_text="Se guarda solo con dígitos, sin +57.",
    )
    cliente = models.ForeignKey(
        Cliente,
        verbose_name="cliente",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="contactos",
    )

    class Meta:
        verbose_name = "contacto"
        verbose_name_plural = "contactos"
        ordering = ("nombre",)
        constraints = (
            models.CheckConstraint(
                condition=Q(telefono__regex=SOLO_DIGITOS),
                name="contacto_telefono_solo_digitos",
                violation_error_message="El teléfono va solo con dígitos.",
            ),
        )

    def __str__(self):
        return f"{self.nombre} ({self.telefono})"

    def clean(self):
        _normalizar_campo_telefono(self, "telefono")

    def save(self, *args, **kwargs):
        self.telefono = normalizar_telefono(self.telefono)
        super().save(*args, **kwargs)


class Tarifa(models.Model):
    """Valor que se propone para un tipo de servicio de un cliente; siempre se puede ajustar."""

    cliente = models.ForeignKey(
        Cliente, verbose_name="cliente", on_delete=models.PROTECT, related_name="tarifas"
    )
    tipo_servicio = models.CharField(
        "tipo de servicio",
        max_length=20,
        choices=[(tipo.value, tipo.etiqueta) for tipo in TipoServicio],
    )
    valor = models.DecimalField("valor", max_digits=12, decimal_places=2)
    descripcion = models.CharField("descripción o convenio", max_length=200, blank=True)
    vigente = models.BooleanField("vigente", default=True)

    class Meta:
        verbose_name = "tarifa"
        verbose_name_plural = "tarifas"
        ordering = ("cliente__nombre", "tipo_servicio", "-vigente")
        constraints = (
            models.CheckConstraint(
                condition=Q(valor__gt=0),
                name="tarifa_valor_mayor_que_cero",
                violation_error_message="El valor de la tarifa debe ser mayor que cero.",
            ),
            models.CheckConstraint(
                condition=Q(tipo_servicio__in=[tipo.value for tipo in TipoServicio]),
                name="tarifa_tipo_servicio_valido",
                violation_error_message="Tipo de servicio desconocido.",
            ),
            # Las tarifas viejas se conservan como no vigentes; solo una propone el valor.
            models.UniqueConstraint(
                fields=("cliente", "tipo_servicio"),
                condition=Q(vigente=True),
                name="tarifa_vigente_unica_por_cliente_y_tipo",
                violation_error_message=(
                    "El cliente ya tiene una tarifa vigente para ese tipo de servicio."
                ),
            ),
        )

    def __str__(self):
        etiqueta = TipoServicio(self.tipo_servicio).etiqueta if self.tipo_servicio else ""
        return f"{self.cliente} · {etiqueta}: {self.valor}"

    def clean(self):
        errores = {}
        if self.valor is not None and self.valor <= Decimal(0):
            errores["valor"] = "El valor de la tarifa debe ser mayor que cero."
        if self.vigente and self.cliente_id is not None and self.tipo_servicio:
            otra = (
                Tarifa.objects.exclude(pk=self.pk)
                .filter(cliente_id=self.cliente_id, tipo_servicio=self.tipo_servicio, vigente=True)
                .first()
            )
            if otra is not None:
                errores["tipo_servicio"] = (
                    f"El cliente ya tiene una tarifa vigente de {otra.valor} para "
                    f"{TipoServicio(self.tipo_servicio).etiqueta.lower()}. "
                    "Márquela como no vigente antes de agregar otra."
                )
        if errores:
            raise ValidationError(errores)


def cliente_con_documento(texto) -> Cliente | None:
    """El cliente de esa cédula o NIT, digitada como sea ("900.123.456-8", "900123456"), o None.

    Un texto que no es un documento válido no es un error aquí: simplemente no hay cliente.
    """
    try:
        documento = normalizar_documento(texto)
    except DocumentoInvalido:
        return None
    return Cliente.objects.filter(documento=documento).first()


def clientes_con_telefono(texto):
    """Clientes activos con ese teléfono, digitado como sea. Pueden ser varios, o ninguno."""
    try:
        numero = normalizar_telefono(texto)
    except TelefonoInvalido:
        return Cliente.objects.none()
    return Cliente.objects.filter(activo=True, telefonos__numero=numero)


def nombre_contiene(texto: str, campo: str = "nombre"):
    """Condición para buscar por parte del nombre sin distinguir tildes ni mayúsculas: "garcia"
    encuentra "García"."""
    sin_tildes = Func(F(campo), Value(CON_TILDE), Value(SIN_TILDE), function="TRANSLATE")
    return IContains(sin_tildes, quitar_tildes(texto))


def clientes_sin_documento():
    """Clientes activos a los que todavía no se les ha escrito la cédula o NIT."""
    return Cliente.objects.filter(activo=True, documento="")


def tarifa_propuesta(cliente, tipo_servicio) -> Decimal | None:
    """Valor de la tarifa vigente del cliente para ese tipo de servicio, o None si no hay.

    Solo es una propuesta: quien registra el cobro puede ajustarla.
    """
    return (
        Tarifa.objects.filter(
            cliente=cliente, tipo_servicio=TipoServicio(tipo_servicio), vigente=True
        )
        .values_list("valor", flat=True)
        .first()
    )
