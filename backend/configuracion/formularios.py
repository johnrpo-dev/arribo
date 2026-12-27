from typing import ClassVar

from django import forms
from django.core.files.uploadedfile import UploadedFile

from nucleo.documentos import LARGO_DE_MARCA, tipo_de_archivo
from nucleo.identificacion import DocumentoInvalido, documento_visible, normalizar_documento

from .models import COSTO_MENSUAL_RETENCION, MAXIMO_FOTOS, Configuracion

UMBRALES = (
    "alerta_sin_asignar_minutos",
    "alerta_programado_sin_asignar_horas",
    "alerta_sin_en_camino_minutos",
    "alerta_recogido_sin_entregado_horas",
    "alerta_sin_facturar_dias",
    "alerta_sin_pagar_dias",
)


# Límites técnicos del logo. PNG o JPG según su contenido: un SVG puede traer código adentro.
TAMANO_MAXIMO_LOGO = 5 * 1024 * 1024  # bytes
EXTENSION_DE_LOGO = {"png": "png", "jpeg": "jpg"}

# Al recoger y al entregar se piden por separado: la entrega puede dejarse opcional.
MINIMOS_DE_FOTOS = ("minimo_fotos", "minimo_fotos_entrega")


class HoraInput(forms.TimeInput):
    input_type = "time"

    def __init__(self, attrs=None):
        super().__init__(attrs, format="%H:%M")


class FormularioConfiguracion(forms.ModelForm):
    # El administrador siempre ve valores: se muestra marcado y deshabilitado, y no se guarda desde
    # el formulario (el campo del modelo no es editable y la base lo exige verdadero).
    ven_valores_administrador = forms.BooleanField(
        label="Administrador", required=False, disabled=True, initial=True
    )

    class Meta:
        model = Configuracion
        fields = (
            "momento_placa_vin",
            *MINIMOS_DE_FOTOS,
            "ven_valores_logistica",
            "ven_valores_facturacion",
            "retencion_fotos",
            *UMBRALES,
            "nocturno_inicio",
            "nocturno_fin",
            "formato_exportacion",
            "documento_cobro",
            "porcentaje_iva",
            "empresa_nombre",
            "empresa_nit",
            "empresa_direccion",
            "empresa_telefono",
            "empresa_datos_pago",
            "empresa_logo",
        )
        labels: ClassVar[dict] = {
            "ven_valores_logistica": "Logística",
            "ven_valores_facturacion": "Facturación",
            "nocturno_inicio": "Inicio",
            "nocturno_fin": "Fin",
        }
        widgets: ClassVar[dict] = {
            "momento_placa_vin": forms.RadioSelect,
            "retencion_fotos": forms.RadioSelect,
            "documento_cobro": forms.RadioSelect,
            **{
                nombre: forms.NumberInput(attrs={"min": 0, "max": MAXIMO_FOTOS})
                for nombre in MINIMOS_DE_FOTOS
            },
            **{nombre: forms.NumberInput(attrs={"min": 1}) for nombre in UMBRALES},
            "nocturno_inicio": HoraInput,
            "empresa_logo": forms.ClearableFileInput(attrs={"accept": "image/png,image/jpeg"}),
            "nocturno_fin": HoraInput,
            "porcentaje_iva": forms.NumberInput(attrs={"min": 0, "max": 100, "step": "0.01"}),
        }
        help_texts: ClassVar[dict] = {
            "empresa_logo": "PNG o JPG de hasta 5 MB. Sale en el panel, en el ingreso y en las órdenes de facturación. Si tiene letras oscuras, súbalo con fondo blanco: el menú es oscuro.",
            "formato_exportacion": "Excel con diseño: con logo, resumen y totales, para enviarlo al pagador. Excel/CSV genérico: solo los datos, para importarlos en un programa contable.",
            "empresa_nit": "O la cédula, si es una persona natural.",
            "empresa_datos_pago": "Sale en la cuenta de cobro. Por ejemplo: Bancolombia ahorros 123-456789-00",
            "porcentaje_iva": "Los valores de cobro son sin IVA: este porcentaje se suma al facturar.",
        }
        error_messages: ClassVar[dict] = {
            "empresa_logo": {
                "contradiction": "Elija un logo nuevo o quite el actual, no las dos cosas.",
                "empty": "El archivo está vacío.",
            },
            **{
                nombre: {
                    "min_value": f"El mínimo de fotos va de 0 a {MAXIMO_FOTOS}.",
                    "max_value": f"El mínimo de fotos va de 0 a {MAXIMO_FOTOS}.",
                }
                for nombre in MINIMOS_DE_FOTOS
            },
            **{nombre: {"min_value": "Escriba un número mayor que cero."} for nombre in UMBRALES},
            "porcentaje_iva": {
                "min_value": "El IVA va de 0 a 100.",
                "max_value": "El IVA va de 0 a 100.",
            },
        }

    def clean_empresa_nit(self):
        """Sale en la orden de facturación: se revisa como el de un cliente y se guarda completo."""
        texto = self.cleaned_data["empresa_nit"]
        if not texto.strip():
            return ""
        try:
            return documento_visible(normalizar_documento(texto))
        except DocumentoInvalido as error:
            raise forms.ValidationError(str(error)) from error

    def clean_empresa_logo(self):
        """El tipo lo dice el contenido, no el nombre. Sin archivo nuevo, se conserva el que hay."""
        archivo = self.cleaned_data["empresa_logo"]
        if not isinstance(archivo, UploadedFile):
            return archivo
        if archivo.size > TAMANO_MAXIMO_LOGO:
            raise forms.ValidationError("El logo pesa más de 5 MB.")
        archivo.seek(0)
        extension = EXTENSION_DE_LOGO.get(tipo_de_archivo(archivo.read(LARGO_DE_MARCA)))
        archivo.seek(0)
        if extension is None:
            raise forms.ValidationError("El logo debe ser una imagen PNG o JPG.")
        archivo.name = f"logo.{extension}"
        return archivo

    def clean(self):
        datos = super().clean()
        inicio, fin = datos.get("nocturno_inicio"), datos.get("nocturno_fin")
        if inicio is not None and fin is not None and inicio == fin:
            self.add_error("nocturno_fin", "El fin debe ser distinto del inicio.")
        return datos

    def campos_umbral(self):
        return [self[nombre] for nombre in UMBRALES]

    def opciones_retencion(self):
        """Cada opción de retención con su costo mensual estimado."""
        return [
            (opcion, COSTO_MENSUAL_RETENCION[opcion.data["value"]])
            for opcion in self["retencion_fotos"]
        ]
