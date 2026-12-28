package co.arribo.arribo_conductor

import android.app.Application
import android.app.NotificationChannel
import android.app.NotificationManager
import android.media.AudioAttributes
import android.net.Uri

/**
 * Crea el canal de los avisos de servicios, con el tono propio de Arribo.
 *
 * Va aquí y no en MainActivity: un aviso puede llegar con la app cerrada y sin haberla abierto desde
 * que se instaló la versión nueva; Android arranca el proceso para recibirlo y pasa por aquí antes.
 *
 * El canal lo usa Firebase por defecto (`default_notification_channel_id` en el manifiesto).
 * Android no deja cambiarle el sonido a un canal ya creado: para cambiar el tono, además del
 * archivo, se cambia el id aquí y en el manifiesto, y el anterior pasa a CANALES_ANTERIORES.
 * El conductor puede ajustarlo en los Ajustes.
 */
class ArriboApplication : Application() {
    override fun onCreate() {
        super.onCreate()
        val canal = NotificationChannel(
            CANAL_DE_SERVICIOS,
            "Servicios",
            NotificationManager.IMPORTANCE_HIGH,
        )
        canal.description = "Servicios asignados, reasignados o con cambio de vehículo"
        canal.setSound(
            tono(),
            AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_NOTIFICATION)
                .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                .build(),
        )
        val avisos = getSystemService(NotificationManager::class.java)
        avisos.createNotificationChannel(canal)
        CANALES_ANTERIORES.forEach(avisos::deleteNotificationChannel)
    }

    /** Por nombre y no por número: el número de un recurso cambia entre versiones de la app. */
    private fun tono(): Uri {
        val nombre = resources.getResourceEntryName(R.raw.tono_arribo)
        return Uri.parse("android.resource://$packageName/raw/$nombre")
    }

    companion object {
        const val CANAL_DE_SERVICIOS = "servicios_2"

        /** Los de tonos anteriores: se quitan para que no salgan repetidos en los Ajustes. */
        val CANALES_ANTERIORES = listOf("servicios")
    }
}
