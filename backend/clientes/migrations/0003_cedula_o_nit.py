"""Deja la cédula o NIT de los clientes ya guardados solo con el número, antes de hacerla única.

No se pierde nada: si un documento no se puede leer, o ya lo tiene otro cliente, queda escrito en las
notas del cliente y el campo queda vacío para que la oficina lo corrija.
"""
from django.db import migrations

from nucleo.identificacion import DocumentoInvalido, normalizar_documento


def dejar_solo_el_numero(apps, schema_editor):
    Cliente = apps.get_model("clientes", "Cliente")
    usados = set()
    for cliente in Cliente.objects.exclude(documento="").order_by("pk"):
        anterior = cliente.documento
        try:
            cliente.documento = normalizar_documento(anterior)
        except DocumentoInvalido:
            cliente.documento = ""
        if cliente.documento in usados:
            cliente.documento = ""
        if cliente.documento:
            usados.add(cliente.documento)
        elif anterior.strip():
            nota = f"Cédula o NIT por revisar: {anterior.strip()}"
            cliente.notas = f"{cliente.notas}\n{nota}".strip()
        cliente.save(update_fields=["documento", "notas"])


class Migration(migrations.Migration):
    dependencies = (("clientes", "0002_datos_de_facturacion"),)

    operations = (migrations.RunPython(dejar_solo_el_numero, migrations.RunPython.noop),)
