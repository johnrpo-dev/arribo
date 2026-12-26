#!/bin/sh
# Lo único que puede pedir la llave con que el computador del dueño baja la copia de cada día
# (respaldo-servidor.ps1). SSH corre este archivo, pida lo que pida esa llave: no sirve para entrar al
# servidor, leer las claves ni cambiar nada.
#   hora           la hora del servidor, para marcar hasta dónde se copió
#   base           la base de datos de este momento
#   fotos DESDE    las fotos y documentos llegados después de esa hora
set -euf
cd "$(dirname "$0")"
# shellcheck disable=SC2086 # se separa a propósito en palabras; `set -f` evita los comodines
set -- ${SSH_ORIGINAL_COMMAND:-}
case "${1:-}" in
    hora)
        date +%s
        ;;
    base)
        docker compose exec -T db pg_dump -U arribo -d arribo --format=custom --no-owner
        ;;
    fotos)
        desde=${2:-}
        case "$desde" in
            '' | *[!0-9]*) echo "Falta desde cuándo." >&2; exit 2 ;;
        esac
        cd "$(docker volume inspect --format '{{ .Mountpoint }}' arribo_media)"
        # Por la hora en que el archivo llegó a este disco (ctime), no la que trae puesta.
        find . -type f -newerct "@$desde" -print0 | tar --null --no-recursion -T - -cf -
        ;;
    *)
        echo "Esta llave solo baja respaldos." >&2
        exit 2
        ;;
esac
