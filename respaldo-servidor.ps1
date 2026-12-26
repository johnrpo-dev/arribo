# Baja a ESTE computador la copia diaria del servidor de Arribo: la base completa y las fotos nuevas.
# (respaldo-local.ps1 es otra cosa: copia el Arribo que corre en este computador.)
#
#   powershell -ExecutionPolicy Bypass -File .\respaldo-servidor.ps1 -Ssh root@IP -Puerto 22022 -Preparar
#       una sola vez: crea la llave, la registra en el servidor, hace la primera copia y la programa
#   powershell -ExecutionPolicy Bypass -File .\respaldo-servidor.ps1 -Ssh root@IP -Puerto 22022
#       hacer la copia ahora
#
# La base queda en DESTINO\base (un archivo por dia, los ultimos 14) y las fotos y documentos en
# DESTINO\media (solo se agregan: nunca se borra ninguno). La llave solo sirve para bajar respaldos
# (despliegue/entregar-respaldo.sh). Sin tildes a proposito: ver respaldo-local.ps1.
param(
    [Parameter(Mandatory = $true)][string]$Ssh,
    [int]$Puerto = 22,
    [string]$Destino = 'D:\respaldos-arribo-servidor',
    [int]$Conservar = 14,
    [string]$Hora = '13:00',
    [string]$Llave = (Join-Path $env:USERPROFILE '.ssh\arribo_respaldo'),
    [switch]$Preparar,
    [switch]$SinAviso
)
$ErrorActionPreference = 'Stop'
$tarea = 'Arribo - respaldo del servidor'
$temporales = @()

function Get-DelServidor([string]$Pedido, [string]$Archivo) {
    # PowerShell 5.1 estropea los archivos binarios al redirigirlos: se copian los bytes tal como llegan.
    $inicio = New-Object Diagnostics.ProcessStartInfo
    $inicio.FileName = (Get-Command ssh.exe).Source
    $inicio.Arguments = ('-n -p {0} -i "{1}" -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=20 ' +
        '-o ServerAliveInterval=30 {2} {3}') -f $Puerto, $Llave, $Ssh, $Pedido
    $inicio.UseShellExecute = $false
    $inicio.RedirectStandardOutput = $true
    $proceso = [Diagnostics.Process]::Start($inicio)
    $salida = [IO.File]::Create($Archivo)
    try { $proceso.StandardOutput.BaseStream.CopyTo($salida) } finally { $salida.Dispose() }
    $proceso.WaitForExit()
    if ($proceso.ExitCode -ne 0) { throw "El servidor no entrego '$Pedido' (ssh $($proceso.ExitCode))." }
}

function Register-Llave {
    if (-not (Test-Path $Llave)) {
        New-Item -ItemType Directory -Force (Split-Path $Llave) | Out-Null
        & ssh-keygen.exe -q -t ed25519 -N '""' -C arribo-respaldo -f $Llave
        if ($LASTEXITCODE -ne 0) { throw 'No se pudo crear la llave.' }
    }
    $publica = (Get-Content "$Llave.pub" -TotalCount 1).Trim()
    $linea = 'command="sh /opt/arribo/codigo/despliegue/entregar-respaldo.sh",restrict ' + $publica
    # Quita la llave anterior de este respaldo, si la hay, y agrega la nueva en su propio renglon.
    # PowerShell antepone una marca invisible y termina en CRLF: solo pasan caracteres normales.
    $orden = 'umask 077; mkdir -p ~/.ssh; touch ~/.ssh/authorized_keys; ' +
        'sed -i -e ''/ arribo-respaldo$/d'' -e ''$a\'' ~/.ssh/authorized_keys; ' +
        'LC_ALL=C tr -cd ''\12\40-\176'' >> ~/.ssh/authorized_keys'
    Write-Host 'Registrando la llave. Si el servidor pide clave, es la suya para entrar.'
    $linea | & ssh.exe -p $Puerto $Ssh $orden
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo registrar la llave en el servidor.' }
}

function Register-Tarea {
    $accion = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument (
        ('-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "{0}" -Ssh {1} -Puerto {2} ' +
        '-Destino "{3}" -Conservar {4} -Llave "{5}"') -f
        $PSCommandPath, $Ssh, $Puerto, $Destino, $Conservar, $Llave)
    # Si el computador estaba apagado a esa hora, corre cuando se vuelva a encender.
    $opciones = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
        -DontStopIfGoingOnBatteries -RunOnlyIfNetworkAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 3)
    Register-ScheduledTask -TaskName $tarea -Action $accion -Settings $opciones -Force `
        -Trigger (New-ScheduledTaskTrigger -Daily -At $Hora) | Out-Null
    Write-Host "Programado cada dia a las $Hora."
}

try {
    if ($Ssh -notmatch '^[A-Za-z0-9_][A-Za-z0-9_.-]*@[A-Za-z0-9][A-Za-z0-9.-]*$') {
        throw 'El acceso va como usuario@IP (por ejemplo root@203.0.113.10).'
    }
    $disco = Split-Path -Qualifier $Destino
    if (-not (Test-Path "$disco\")) { throw "El disco $disco no esta conectado." }
    if ($Preparar) { Register-Llave }

    $base = Join-Path $Destino 'base'
    $media = Join-Path $Destino 'media'
    $marca = Join-Path $Destino 'fotos-hasta.txt'
    New-Item -ItemType Directory -Force $base | Out-Null

    # Primero la base y despues las fotos: asi, toda foto que la base menciona ya existe al copiarlas.
    $final = Join-Path $base ('arribo-{0:yyyy-MM-dd}.dump' -f (Get-Date))
    $temporal = "$final.incompleto"
    $temporales += $temporal
    Get-DelServidor 'base' $temporal
    $restaurador = Get-ChildItem "$env:ProgramFiles\PostgreSQL\*\bin\pg_restore.exe" -ErrorAction SilentlyContinue |
        Sort-Object { [int]$_.Directory.Parent.Name } | Select-Object -Last 1
    if (-not $restaurador) { throw 'No se encontro PostgreSQL para comprobar la copia.' }
    & $restaurador.FullName --list $temporal | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'La copia de la base no se puede leer.' }
    Move-Item -Force $temporal $final

    # Solo las fotos llegadas desde la copia anterior; si falta la carpeta o la marca, todas.
    $desde = 0
    if ((Test-Path $media) -and (Test-Path $marca)) { $desde = [long](Get-Content $marca -TotalCount 1) }
    $paquete = Join-Path $Destino 'fotos.tar.incompleto'
    $temporales += $paquete
    Get-DelServidor 'hora' $paquete
    $hasta = [long](Get-Content $paquete -TotalCount 1)
    Get-DelServidor "fotos $desde" $paquete
    New-Item -ItemType Directory -Force $media | Out-Null
    & "$env:SystemRoot\System32\tar.exe" -xf $paquete -C $media
    if ($LASTEXITCODE -ne 0) { throw 'No se pudieron guardar las fotos.' }
    # Un minuto de margen: repetir una foto no importa, perderla si.
    Set-Content -Encoding ascii $marca ($hasta - 60)

    # Solo se quitan copias de la base hechas por este script, y solo si hay mas de las que se guardan.
    Get-ChildItem $base -File | Where-Object { $_.Name -match '^arribo-\d{4}-\d{2}-\d{2}\.dump$' } |
        Sort-Object Name -Descending | Select-Object -Skip ([Math]::Max($Conservar, 1)) | Remove-Item -Force

    $fotos = (Get-ChildItem $media -File -Recurse | Measure-Object).Count
    $mensaje = 'OK {0} ({1:N0} KB) y {2} fotos y documentos' -f $final, ((Get-Item $final).Length / 1KB), $fotos
    Add-Content (Join-Path $Destino 'registro.log') ('{0:yyyy-MM-dd HH:mm} {1}' -f (Get-Date), $mensaje)
    Write-Host $mensaje
    if ($Preparar) { Register-Tarea }
    exit 0
} catch {
    $falla = $_.Exception.Message
    Write-Host "FALLO: $falla"
    if (-not $SinAviso -and -not $Preparar) {
        # Una falla callada es peor que no tener respaldo: se avisa en pantalla.
        (New-Object -ComObject WScript.Shell).Popup(
            "No se bajo el respaldo del servidor de Arribo.`n`n$falla", 0, 'Arribo', 48) | Out-Null
    }
    exit 1
} finally {
    $temporales | Where-Object { Test-Path $_ } | Remove-Item -Force
}
