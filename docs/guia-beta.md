# Poner Arribo en internet para la beta

Para una persona y una grúa, en el servidor más barato. Se hace una sola vez y toma cerca de una hora.
Todos los comandos se corren en **su computador**, en una ventana de PowerShell abierta en
`C:\Users\USER\proyectos\arribo`. Vaya en orden: cada paso dice qué debe ver. Si ve otra cosa, pare ahí
y copie el mensaje.

En los comandos cambie estas dos cosas:

| Donde dice | Escriba |
|---|---|
| `IP` | el número del servidor, por ejemplo `203.0.113.10` |
| `DOMINIO` | la dirección que eligió, sin `https://`, por ejemplo `migrua.duckdns.org` |

El `22022` es la puerta de entrada (puerto SSH) de los servidores de Spaceship. Si su panel muestra otro,
use ese.

## 1. Contratar el servidor

En Spaceship, sección de máquinas virtuales: plan **Standard 1** (1 núcleo, 2 GB, 25 GB), sistema
**Ubuntu 24.04**, pago mensual. Al terminar le dan la **IP** y la clave del usuario `root`. No comparta esa
clave ni la pegue en un chat.

## 2. Elegir la dirección

- **Gratis, para la beta:** entre a <https://www.duckdns.org>, escriba un nombre, pulse *add domain*,
  ponga la IP del servidor y pulse *update ip*. Queda `nombre.duckdns.org`.
- **Propia:** compre un dominio y cree en su DNS un registro **A** con la IP del servidor.

Empezar con la gratis tiene un costo: la app lleva la dirección por dentro. Al pasar a un dominio propio hay
que compilarla otra vez e instalarla en cada celular. Con un solo celular es poca cosa. No use nailslu.com.

## 3. Preparar el servidor

Lleve dos archivos: el programa que lo prepara y la credencial de los avisos al celular. La primera vez
pregunta si confía en el servidor: escriba `yes`. Al escribir la clave no se ve nada en pantalla; es normal.

```powershell
scp -P 22022 despliegue\preparar-servidor.sh root@IP:/root/
```

```powershell
scp -P 22022 (Get-Item "$HOME\arribo-credenciales\*firebase-adminsdk*.json").FullName root@IP:/root/cuenta-de-servicio.json
```

Y córralo:

```powershell
ssh -t -p 22022 root@IP "sh preparar-servidor.sh DOMINIO"
```

**Debe ver** «Avisos al celular: listos», que la dirección «ya apunta a este servidor» y «Servidor
preparado». Si dice que apunta a otra parte, corrija el paso 2, espere unos minutos y córralo de nuevo:
se puede repetir sin dañar nada.

## 4. Ponerlo en marcha

```powershell
ssh -t -p 22022 root@IP "cd /opt/arribo/codigo/despliegue && ./desplegar.sh"
```

La primera vez demora varios minutos. **Debe ver** «El PDF funciona» y «Arribo desplegado en
https://DOMINIO/». Es el mismo comando para actualizar Arribo más adelante.

Cree su usuario del panel:

```powershell
ssh -t -p 22022 root@IP "cd /opt/arribo/codigo/despliegue && docker compose exec web python manage.py createsuperuser"
```

Entre a `https://DOMINIO/`. Arribo empieza **vacío**: los datos de este computador no pasan solos. Complete
los datos de la empresa en Configuración, y la grúa y el conductor en Flota y personal.

## 5. La app del celular

Cree la llave que firma la app, una sola vez. Guarde fuera del computador el archivo `.jks` que deja en
`Documentos\arribo` y su clave: sin ellos no se puede actualizar la app instalada.

```powershell
powershell -ExecutionPolicy Bypass -File .\conductor\crear-llave.ps1
```

```powershell
powershell -ExecutionPolicy Bypass -File .\conductor\compilar-apk.ps1 -Servidor https://DOMINIO
```

```powershell
powershell -ExecutionPolicy Bypass -File .\conductor\publicar-apk.ps1 -Servidor https://DOMINIO -Ssh root@IP -Puerto 22022
```

En el celular abra `https://DOMINIO/app/` y siga los pasos. Un celular que tenga la versión de prueba
instalada por cable debe desinstalarla antes, **después de comprobar que no tenga nada por enviar**.

## 6. La copia diaria en su computador

Con el disco D conectado:

```powershell
powershell -ExecutionPolicy Bypass -File .\respaldo-servidor.ps1 -Ssh root@IP -Puerto 22022 -Preparar
```

**Debe ver** una línea que empieza por `OK` y «Programado cada dia a las 13:00». Baja la base y las fotos
nuevas a `D:\respaldos-arribo-servidor`. Si el computador estaba apagado, corre al encenderlo; si falla,
sale un aviso en pantalla. Para guardarla en otra parte agregue `-Destino "C:\otra\carpeta"`.

La copia corre con una llave que solo sirve para bajar respaldos: no permite entrar al servidor.

## 7. Comprobar

1. `https://DOMINIO/` abre con el candado, y el conductor entra en la app **sin cable y con datos móviles**.
2. Asigne un servicio: suena el celular.
3. Complete el servicio con fotos: se ven en el panel.
4. Genere la cuenta de cobro y pulse el botón de WhatsApp: descarga el PDF y abre el chat. En el servidor el
   PDF no queda copiado para Ctrl + V; se arrastra desde Descargas.
5. Mire la memoria:

```powershell
ssh -p 22022 root@IP "free -h && df -h / && docker stats --no-stream"
```

En la fila `Mem`, `available` debería quedar por encima de unos 300 MB. Si baja de ahí o el panel se siente
lento, el paso siguiente es un servidor de 4 GB.

## Si algo falla

| Qué pasa | Qué mirar |
|---|---|
| «No responde» al desplegar | Casi siempre la dirección no apunta al servidor: repita el paso 3 |
| Ver los mensajes de error | `ssh -p 22022 root@IP "cd /opt/arribo/codigo/despliegue && docker compose logs --tail 100 web caddy"` |
| El servidor es nuevo y dice que la huella cambió | `ssh-keygen -R "[IP]:22022"` y vuelva a entrar |
| Recuperar una copia | [despliegue.md](despliegue.md), «Restaurar» |

Para 10 grúas, el mínimo calculado es 2 núcleos, 4 GB y 60 GB, con `ARRIBO_PROCESOS=3` en el `.env` del
servidor.
