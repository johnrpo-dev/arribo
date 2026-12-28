from django.apps import AppConfig


class ApiConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "api"
    verbose_name = "API del conductor"

    def ready(self):
        # solicitudes no importa api: avisa con la señal y api encola los avisos push (1a-14).
        from solicitudes.models import Servicio
        from solicitudes.senales import servicio_asignado, vehiculo_cambiado

        from .receptores import encolar_aviso_de_cambio, encolar_avisos_push

        servicio_asignado.connect(
            encolar_avisos_push,
            sender=Servicio,
            dispatch_uid="api.encolar_avisos_push",
        )
        vehiculo_cambiado.connect(
            encolar_aviso_de_cambio,
            sender=Servicio,
            dispatch_uid="api.encolar_aviso_de_cambio",
        )
