"""Genera el tono de los avisos de Arribo (no es de ninguna biblioteca de sonidos).

    python crear-tono.py mezcla                      # lo deja puesto en la app
    python crear-tono.py trompeta C:/ruta/tono.wav   # lo guarda en otra parte, para oírlo

Versiones: trompeta, cadenas (las de encarrar un vehículo) y mezcla (cadenas y luego trompeta).
Al cambiar el tono de la app hay que cambiar también el id del canal (ver ArriboApplication.kt).
"""
import math
import random
import struct
import sys
import wave
from pathlib import Path

DE_LA_APP = Path(__file__).parent / "android/app/src/main/res/raw/tono_arribo.wav"
MUESTRAS = 44100
DO, SOL, DO_AGUDO = 523.25, 783.99, 1046.50
# Llamado de trompeta: (cuándo empieza, cuánto dura, nota, segunda voz)
LLAMADO = (
    (0.00, 0.11, DO, DO * 0.75),
    (0.15, 0.11, DO, DO * 0.75),
    (0.30, 0.50, SOL, SOL * 0.75),
    (0.90, 0.11, DO, DO * 0.75),
    (1.05, 0.11, SOL, SOL * 0.75),
    (1.20, 1.15, DO_AGUDO, DO_AGUDO * 0.75),
)


def silencio(segundos: float) -> list[float]:
    return [0.0] * int(MUESTRAS * segundos)


def nota_de_trompeta(onda, inicio, dura, nota, volumen):
    """Metal: los armónicos altos entran cuando sube el volumen, y la nota larga vibra."""
    armonicos = range(1, min(16, int(12000 / nota)) + 1)
    fase = 0.0
    desde = int(inicio * MUESTRAS)
    for i in range(int((dura + 0.06) * MUESTRAS)):
        t = i / MUESTRAS
        ataque = min(1.0, t / 0.025)
        cierre = 1.0 if t < dura else math.exp(-(t - dura) / 0.018)
        fuerza = ataque * cierre * (0.85 + 0.15 * math.exp(-t / 0.08))
        vibrato = 0.006 * min(1.0, max(0.0, t - 0.25) / 0.3) * math.sin(2 * math.pi * 5.5 * t)
        entrada = -0.03 * math.exp(-t / 0.015)  # la nota llega desde un poco más abajo
        fase += 2 * math.pi * nota * (1 + vibrato + entrada) / MUESTRAS
        brillo = 0.55 + 0.33 * fuerza
        valor = sum(brillo ** (k - 1) * math.sin(k * fase) for k in armonicos)
        if desde + i < len(onda):
            onda[desde + i] += volumen * fuerza * valor


def trompeta() -> list[float]:
    onda = silencio(2.55)
    for inicio, dura, nota, segunda in LLAMADO:
        nota_de_trompeta(onda, inicio, dura, nota, 1.0)
        nota_de_trompeta(onda, inicio, dura, segunda * 1.002, 0.55)
    return onda


def golpe_de_metal(onda, azar, inicio, volumen, graves, agudos, apagado, modos):
    """Un eslabón contra otro: tonos que no son armónicos entre sí y se apagan rápido."""
    tonos = [
        (azar.uniform(graves, agudos), azar.uniform(0.4, 1.0), apagado * azar.uniform(0.5, 1.4))
        for _ in range(modos)
    ]
    desde = int(inicio * MUESTRAS)
    for i in range(int(apagado * 6 * MUESTRAS)):
        if desde + i >= len(onda):
            break
        t = i / MUESTRAS
        valor = sum(
            f * math.exp(-t / a) * math.sin(2 * math.pi * hz * t) for hz, f, a in tonos
        )
        chasquido = azar.uniform(-1, 1) * 1.5 * math.exp(-t / 0.002)
        onda[desde + i] += volumen * (valor + chasquido)


def cadenas(tirones=((0.0, 0.75), (0.95, 0.75), (1.9, 0.75)), total=3.2) -> list[float]:
    """Cada tirón: los eslabones corren cada vez más seguido y el gancho cierra con un golpe."""
    azar = random.Random(10)
    onda = silencio(total)
    for inicio, dura in tirones:
        t = 0.0
        while t < dura - 0.06:
            avance = t / dura
            golpe_de_metal(
                onda, azar, inicio + t, 0.35 + 0.35 * avance * azar.uniform(0.6, 1.2),
                1800, 7500, 0.022, 6,
            )
            t += (0.055 - 0.025 * avance) * azar.uniform(0.6, 1.4)
        golpe_de_metal(onda, azar, inicio + dura, 1.3, 420, 1500, 0.09, 5)
        golpe_de_metal(onda, azar, inicio + dura, 1.0, 1800, 5200, 0.06, 7)
    return onda


def nivelar(onda, empuje):
    """Al tope de volumen: iguala el pico y luego aprieta, para que suene más fuerte."""
    tope = max(abs(v) for v in onda)
    apretada = [math.tanh(v / tope * empuje) for v in onda]
    tope = max(abs(v) for v in apretada)
    final = int(0.03 * MUESTRAS)
    return [
        v / tope * 0.98 * min(1.0, (len(onda) - i) / final) for i, v in enumerate(apretada)
    ]


def mezcla() -> list[float]:
    ruido = nivelar(cadenas(tirones=((0.0, 0.42), (0.55, 0.55)), total=1.5), 9.0)
    llamado = nivelar(trompeta(), 2.2)
    entra = int(1.22 * MUESTRAS)
    onda = silencio(1.22) + llamado
    for i, v in enumerate(ruido):
        onda[i] += v if i < entra else v * 0.6
    return onda


VERSIONES = {
    "trompeta": lambda: nivelar(trompeta(), 2.2),
    "cadenas": lambda: nivelar(cadenas(), 9.0),
    "mezcla": lambda: nivelar(mezcla(), 1.2),
}


def main():
    version = sys.argv[1] if len(sys.argv) > 1 else ""
    if version not in VERSIONES:
        sys.exit(f"Diga cuál versión: {', '.join(VERSIONES)}")
    destino = Path(sys.argv[2]) if len(sys.argv) > 2 else DE_LA_APP
    onda = VERSIONES[version]()
    destino.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(destino), "wb") as archivo:
        archivo.setnchannels(1)
        archivo.setsampwidth(2)
        archivo.setframerate(MUESTRAS)
        archivo.writeframes(b"".join(struct.pack("<h", int(v * 32767)) for v in onda))
    print(f"{destino} ({len(onda) / MUESTRAS:.1f} s)")


if __name__ == "__main__":
    main()
