#!/bin/sh
# Prepara un servidor Ubuntu recién creado para Arribo. Se corre como root, en el servidor:
#   sh preparar-servidor.sh DOMINIO        (por ejemplo: sh preparar-servidor.sh migrua.duckdns.org)
# Se puede repetir: lo que ya está hecho no se toca. También sirve para cambiar el dominio.
# No despliega: al final dice cómo hacerlo. La guía es docs/guia-beta.md.
set -eu
raiz=${ARRIBO_RAIZ:-/opt/arribo}
repositorio=https://github.com/johnrpo-dev/arribo.git
repositorio_ssh=git@github.com:johnrpo-dev/arribo.git

fallar() { echo "FALTA: $1" >&2; exit 1; }
paso() { echo; echo "== $1"; }

[ "$(id -u)" = 0 ] || fallar "entre al servidor como root."
dominio=${1:-}
echo "$dominio" | grep -Eq '^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}$' \
    || fallar "escriba el dominio en minúsculas y sin https://, por ejemplo: sh $0 migrua.duckdns.org"

paso "Memoria de intercambio"
if [ -n "$(swapon --show --noheadings)" ]; then
    echo "Ya tiene."
else
    # Con 2 GB, construir la imagen y crear PDF necesita este margen.
    fallocate -l 4G /swapfile
    chmod 600 /swapfile
    mkswap /swapfile > /dev/null
    swapon /swapfile
    grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
    echo 'vm.swappiness=10' > /etc/sysctl.d/90-arribo.conf
    sysctl -q -p /etc/sysctl.d/90-arribo.conf
    echo "Lista: 4 GB."
fi

paso "Programas"
command -v git > /dev/null && command -v curl > /dev/null && command -v ufw > /dev/null \
    || { apt-get update -q; apt-get install -y -q git curl ufw; }
if command -v docker > /dev/null; then
    echo "Docker ya está."
else
    curl -fsSL https://get.docker.com -o /tmp/instalar-docker.sh
    sh /tmp/instalar-docker.sh
    rm -f /tmp/instalar-docker.sh
fi

paso "Cortafuegos"
# Primero el puerto por el que se entró: si se cierra, no se puede volver a entrar.
puertos=$(printf '%s\n' "${SSH_CONNECTION:-}" | awk '{print $4}'; sshd -T 2> /dev/null | awk '$1 == "port" {print $2}')
puertos=$(printf '%s\n' "$puertos" | grep -E '^[0-9]+$' | sort -u || true)
[ -n "$puertos" ] || fallar "no se pudo saber el puerto de SSH; el cortafuegos no se activó."
for puerto in $puertos; do ufw allow "$puerto/tcp" > /dev/null; done
ufw allow 80/tcp > /dev/null
ufw allow 443 > /dev/null
ufw --force enable > /dev/null
echo "Abiertos: SSH ($(echo "$puertos" | tr '\n' ' ' | sed 's/ $//')), 80 y 443."

paso "Código de Arribo"
mkdir -p "$raiz/secretos" "$raiz/respaldos" "$raiz/app"
if [ -d "$raiz/codigo/.git" ]; then
    echo "Ya está."
elif ! GIT_TERMINAL_PROMPT=0 git clone -q "$repositorio" "$raiz/codigo" 2> /dev/null; then
    # Repositorio privado: el servidor entra con una llave propia que solo puede leer.
    llave=$HOME/.ssh/arribo_codigo
    mkdir -p -m 700 "$HOME/.ssh"
    [ -f "$llave" ] || ssh-keygen -q -t ed25519 -N '' -C "servidor de arribo" -f "$llave"
    export GIT_SSH_COMMAND="ssh -i $llave -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new"
    if ! git clone -q "$repositorio_ssh" "$raiz/codigo"; then
        echo "GitHub no dejó leer el código. En la página del repositorio: Settings, Deploy keys,"
        echo "Add deploy key. Pegue esta línea, sin marcar «Allow write access»:"
        echo
        cat "$llave.pub"
        echo
        fallar "agregue la llave en GitHub y corra este programa otra vez."
    fi
    git -C "$raiz/codigo" config core.sshCommand "$GIT_SSH_COMMAND"
fi

paso "Configuración"
entorno=$raiz/codigo/despliegue/.env
poner() { sed -i "s|^$1=.*|$1=$2|" "$entorno"; }
if [ ! -f "$entorno" ]; then
    # Las claves se crean aquí y no se muestran. Se arma aparte para no dejar un archivo a medias.
    (umask 077; cp "$raiz/codigo/despliegue/.env.ejemplo" "$entorno.nuevo")
    chmod 600 "$entorno.nuevo"
    definitivo=$entorno
    entorno=$entorno.nuevo
    poner ARRIBO_SECRET_KEY "$(openssl rand -hex 48)"
    poner POSTGRES_PASSWORD "$(openssl rand -hex 24)"
    [ "$(nproc)" -gt 1 ] || poner ARRIBO_PROCESOS 2
    mv "$entorno" "$definitivo"
    entorno=$definitivo
    echo "Claves creadas."
fi
poner ARRIBO_DOMINIO "$dominio"
# La guía la deja en la carpeta de root, porque la de secretos todavía no existe en ese momento.
if [ -f "$HOME/cuenta-de-servicio.json" ]; then
    mv "$HOME/cuenta-de-servicio.json" "$raiz/secretos/"
fi
if [ -f "$raiz/secretos/cuenta-de-servicio.json" ]; then
    poner ARRIBO_FIREBASE_CREDENCIALES /run/secretos/cuenta-de-servicio.json
    chmod 600 "$raiz/secretos/cuenta-de-servicio.json"
    echo "Avisos al celular: listos."
else
    echo "Avisos al celular: falta copiar cuenta-de-servicio.json a $raiz/secretos."
fi
chown -R 10001 "$raiz/secretos"
chmod 700 "$raiz/secretos"

paso "Dirección"
propia=$(ip -4 route get 1.1.1.1 | sed -n 's/.* src \([0-9.]*\).*/\1/p')
apunta=$(getent ahostsv4 "$dominio" | awk 'NR == 1 {print $1}' || true)
if [ "$propia" = "$apunta" ]; then
    echo "$dominio ya apunta a este servidor ($propia)."
else
    echo "OJO: $dominio apunta a «${apunta:-nada}» y este servidor es $propia."
    echo "Corríjalo en el proveedor del dominio y espere unos minutos antes de desplegar."
fi

echo
echo "Servidor preparado. Para poner Arribo en marcha:"
echo "  cd $raiz/codigo/despliegue && ./desplegar.sh"
