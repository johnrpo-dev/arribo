# Montar Arribo para otra empresa

Cada empresa cliente tiene su propia instalación: su servidor, su dominio, su base de datos y sus
fotos. El código es el mismo para todas y no se copia ni se cambia. Así los datos de una empresa no
se cruzan con los de otra, y si un servidor falla las demás siguen trabajando.

El nombre de la empresa no está en el código: se escribe en el panel de su instalación.

## Pasos

1. **Servidor y dominio.** Un VPS y un subdominio para esa empresa, por ejemplo
   `gruasdelnorte.sudominio.co`. No use el servidor de otra empresa: esta configuración ocupa los
   puertos 80 y 443 y espera un solo dominio.
2. **Instalar.** Los pasos 2 y 3 de [despliegue.md](despliegue.md), completos, en ese servidor. Su `.env`
   lleva una clave y una contraseña de base **nuevas**: nunca copie las de otra empresa.
3. **Los datos de la empresa.** Entre al panel como administrador → Configuración → Facturación:
   nombre, NIT, dirección, teléfono y logo. Con eso salen el panel, el ingreso y todas sus
   órdenes de facturación. Revise
   también el resto de la configuración (con qué cobra la empresa, IVA, fotos, alertas, horario nocturno).
4. **Usuarios, grúas y conductores**, desde Flota y personal.
5. **La app de sus conductores.** Se compila una vez por empresa, porque la app lleva por dentro la
   dirección del servidor:

   ```
   powershell -ExecutionPolicy Bypass -File .\compilar-apk.ps1 -Servidor https://DOMINIO-DE-LA-EMPRESA
   powershell -ExecutionPolicy Bypass -File .\publicar-apk.ps1 -Servidor https://DOMINIO-DE-LA-EMPRESA -Ssh root@IP-DE-SU-SERVIDOR
   ```

   Cada APK queda en una carpeta con el nombre de su servidor (`conductor\build\DOMINIO\`), y
   `publicar-apk.ps1` solo publica el que se compiló para ese servidor. Sirven la misma llave de firma
   y el mismo proyecto de Firebase.
6. **Comprobar** con el paso 5 de [despliegue.md](despliegue.md) e imprimir una orden de prueba.

## Lista de empresas

Lleve una lista, fuera del repositorio: empresa, dominio, IP, fecha de instalación y dónde está
guardado su `.env`. Las contraseñas van en un gestor de contraseñas, no en la lista.

## Actualizar

Cada servidor se actualiza por separado con `./desplegar.sh`. Actualice primero uno, compruébelo y
siga con los demás. Si cambió la app, compile y publique la de cada empresa.

## Lo que hoy es igual para todas

- El panel y la app dicen «Arribo», que es el nombre del producto. El nombre y el logo de cada empresa
  salen en su panel, en el ingreso, en la página para descargar la app y en sus órdenes de facturación.
  Dentro de la app del celular todavía no.
- Un celular solo puede tener la app de una empresa a la vez.

## Hasta cuándo sirve así

Hasta unas 5 empresas (`docs/arquitectura.md`). Con más, actualizar servidor por servidor cuesta más que
cambiar a un solo sistema para varias empresas, que es otro proyecto.
