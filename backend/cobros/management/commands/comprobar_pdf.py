"""Comprueba que este equipo puede crear el PDF de la cuenta de cobro. No toca datos."""
import time

from django.core.management.base import BaseCommand, CommandError

from cobros import pdf


class Command(BaseCommand):
    help = "Crea un PDF de prueba y dice cuánto tardó."

    def handle(self, *args, **options):
        inicio = time.monotonic()
        try:
            contenido = pdf.crear_pdf('<!doctype html><meta charset="utf-8"><h1>Prueba de Arribo</h1>')
        except pdf.PdfNoDisponible as error:
            raise CommandError(str(error)) from error
        segundos = time.monotonic() - inicio
        self.stdout.write(f"El PDF funciona: {len(contenido) // 1024} KB en {segundos:.1f} segundos.")
