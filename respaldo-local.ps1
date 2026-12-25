# Respaldo de la base y las fotos de ESTE computador a otro disco (el del servidor es despliegue/).
#
#   powershell -ExecutionPolicy Bypass -File .\respaldo-local.ps1              # hacer la copia ahora
#   powershell -ExecutionPolicy Bypass -File .\respaldo-local.ps1 -Programar   # dejarla cada dia
#
# La base queda en DESTINO\base (un archivo por dia, los ultimos 14) y las fotos y documentos en
# DESTINO\media (solo se agregan archivos: nunca se borra ninguno). Sin tildes a proposito:
# PowerShell 5.1 las lee mal si el archivo no tiene marca UTF-8.
param(
    [string]$Destino = 'D:\respaldos-arribo',
    [int]$Conservar = 14,
    [string]$Hora = '12:30',
    [switch]$Programar,
    [switch]$SinAviso
)
$ErrorActionPreference = 'Stop'
$tarea = 'Arribo - respaldo diario'
$backend = Join-Path $PSScriptRoot 'backend'

if ($Programar) {
    $accion = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument (
        '-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "{0}" -Destino "{1}" -Conservar {2}' -f
        $PSCommandPath, $Destino, $Conservar)
    # Si el computador estaba apagado a esa hora, corre cuando se vuelva a encender.
    $opciones = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
        -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 1)
    Register-ScheduledTask -TaskName $tarea -Action $accion -Settings $opciones -Force `
        -Trigger (New-ScheduledTaskTrigger -Daily -At $Hora) | Out-Null
    Write-Host "Programado cada dia a las $Hora."
    exit 0
}

$temporal = $null
try {
    $disco = Split-Path -Qualifier $Destino
    if (-not (Test-Path "$disco\")) { throw "El disco $disco no esta conectado." }
    $base = Join-Path $Destino 'base'
    New-Item -ItemType Directory -Force $base | Out-Null

    $linea = Get-Content (Join-Path $backend '.env') |
        Where-Object { $_ -match '^\s*DATABASE_URL\s*=' } | Select-Object -First 1
    if (-not $linea) { throw 'Falta DATABASE_URL en backend\.env.' }
    $url = [uri](($linea -replace '^[^=]*=', '').Trim().Trim('"', "'"))
    $usuario, $clave = $url.UserInfo.Split(':', 2) | ForEach-Object { [uri]::UnescapeDataString($_) }
    $puerto = if ($url.Port -gt 0) { $url.Port } else { 5432 }
    $bin = Get-ChildItem "$env:ProgramFiles\PostgreSQL\*\bin\pg_dump.exe" -ErrorAction SilentlyContinue |
        Sort-Object { [int]$_.Directory.Parent.Name } | Select-Object -Last 1 | ForEach-Object DirectoryName
    if (-not $bin) { throw 'No se encontro PostgreSQL.' }

    # Se escribe aparte y solo reemplaza a la copia del dia cuando esta completa y se puede leer.
    $final = Join-Path $base ('arribo-{0:yyyy-MM-dd}.dump' -f (Get-Date))
    $temporal = "$final.incompleto"
    $env:PGPASSWORD = $clave
    & "$bin\pg_dump.exe" -w -h $url.Host -p $puerto -U $usuario -Fc -f $temporal $url.AbsolutePath.Trim('/')
    if ($LASTEXITCODE -ne 0) { throw "No se pudo copiar la base (pg_dump $LASTEXITCODE)." }
    & "$bin\pg_restore.exe" --list $temporal | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'La copia de la base no se puede leer.' }
    Move-Item -Force $temporal $final

    $media = Join-Path $backend 'media'
    if (Test-Path $media) {
        robocopy $media (Join-Path $Destino 'media') /E /COPY:DAT /R:2 /W:2 /NP /NFL /NDL /NJH /NJS | Out-Null
        if ($LASTEXITCODE -ge 8) { throw "No se pudieron copiar las fotos (robocopy $LASTEXITCODE)." }
    }

    # Solo se quitan copias de la base hechas por este script, y solo si hay mas de las que se guardan.
    Get-ChildItem $base -File | Where-Object { $_.Name -match '^arribo-\d{4}-\d{2}-\d{2}\.dump$' } |
        Sort-Object Name -Descending | Select-Object -Skip ([Math]::Max($Conservar, 1)) | Remove-Item -Force

    $mensaje = 'OK {0} ({1:N0} KB)' -f $final, ((Get-Item $final).Length / 1KB)
    Add-Content (Join-Path $Destino 'registro.log') ('{0:yyyy-MM-dd HH:mm} {1}' -f (Get-Date), $mensaje)
    Write-Host $mensaje
    exit 0
} catch {
    $falla = $_.Exception.Message
    if ($temporal -and (Test-Path $temporal)) { Remove-Item -Force $temporal }
    Write-Host "FALLO: $falla"
    if (-not $SinAviso) {
        # Una falla callada es peor que no tener respaldo: se avisa en pantalla.
        (New-Object -ComObject WScript.Shell).Popup(
            "No se hizo el respaldo de Arribo.`n`n$falla", 0, 'Arribo', 48) | Out-Null
    }
    exit 1
} finally {
    $env:PGPASSWORD = $null
}
