# Publica en el servidor el APK que dejó compilar-apk.ps1, para que se descargue en /app/ y la app
# ya instalada avise que hay una versión nueva. Desde conductor/:
#
#   powershell -ExecutionPolicy Bypass -File .\publicar-apk.ps1 -Servidor https://arribo.suempresa.co -Ssh root@IP-DEL-VPS
#
# Publica la versión que dice pubspec.yaml. Se copia con otro nombre y se renombra al final: nadie
# descarga un archivo a medias. Las versiones anteriores quedan en la carpeta; se ofrece la última.
param(
    [Parameter(Mandatory = $true)][string]$Servidor,
    [Parameter(Mandatory = $true)][string]$Ssh,
    [string]$Carpeta = "/opt/arribo/app",
    [int]$Puerto = 22   # el de SSH; Spaceship usa el 22022
)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$Servidor = $Servidor.TrimEnd("/")
if ($Servidor -notmatch "^https://[A-Za-z0-9.-]+(:\d+)?$") {
    Write-Host "El servidor va como https://dominio, sin ruta (por ejemplo https://arribo.suempresa.co)." -ForegroundColor Red
    exit 1
}
if ($Ssh -notmatch "^[A-Za-z0-9_][A-Za-z0-9_.-]*@[A-Za-z0-9][A-Za-z0-9.-]*$") {
    Write-Host "El acceso va como usuario@IP (por ejemplo root@203.0.113.10)." -ForegroundColor Red
    exit 1
}
if ($Carpeta -notmatch "^/[A-Za-z0-9_./-]+$") {
    Write-Host "La carpeta del servidor va completa y sin espacios (por ejemplo /opt/arribo/app)." -ForegroundColor Red
    exit 1
}

$version = (Select-String -Path pubspec.yaml -Pattern "^version:\s*(\d+\.\d+\.\d+\+\d+)\s*$").Matches[0].Groups[1].Value
$nombre = "arribo-conductor-$($version -replace '\+', '-').apk"
# La carpeta del servidor para el que se compiló: así no se le publica a una empresa el de otra.
$apk = "build\$($Servidor -replace '^https://', '' -replace ':', '-')\$nombre"
$compilacion = [int]($version -split "\+")[1]
if (-not (Test-Path $apk)) {
    Write-Host "Falta $apk. Compile primero con .\compilar-apk.ps1 -Servidor $Servidor" -ForegroundColor Red
    exit 1
}

try {
    $publicada = (Invoke-RestMethod "$Servidor/api/v1/app/" -TimeoutSec 15).app
} catch {
    Write-Host "El servidor no responde en $Servidor/api/v1/app/. Despliéguelo primero (docs/despliegue.md)." -ForegroundColor Red
    exit 1
}
if ($publicada -and $compilacion -le $publicada.compilacion) {
    Write-Host "Ya está publicada la $($publicada.nombre_version)+$($publicada.compilacion) y esta es la $version." -ForegroundColor Red
    Write-Host "Suba el número después del + en pubspec.yaml y en lib\version.dart, y compile de nuevo."
    exit 1
}

scp -P $Puerto $apk "${Ssh}:$Carpeta/$nombre.subiendo"
if ($LASTEXITCODE -ne 0) {
    Write-Host "No se pudo copiar. Revise el acceso por SSH y que exista $Carpeta en el servidor." -ForegroundColor Red
    exit 1
}
ssh -p $Puerto $Ssh "chmod 644 $Carpeta/$nombre.subiendo && mv $Carpeta/$nombre.subiendo $Carpeta/$nombre"
if ($LASTEXITCODE -ne 0) {
    Write-Host "Se copió, pero no se pudo publicar. Corra este script de nuevo." -ForegroundColor Red
    exit 1
}

$publicada = (Invoke-RestMethod "$Servidor/api/v1/app/" -TimeoutSec 15).app
if (-not $publicada -or $publicada.compilacion -ne $compilacion) {
    Write-Host "El archivo quedó en el servidor, pero $Servidor/app/ no lo ofrece. Revise ARRIBO_APP en despliegue/.env." -ForegroundColor Red
    exit 1
}
Write-Host ""
Write-Host "Publicada la versión $version en $Servidor/app/" -ForegroundColor Green
