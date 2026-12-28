"""Genera el tono de los avisos de Arribo (no es de ninguna biblioteca de sonidos).

Tres campanadas que suben, dos veces, en las frecuencias que mejor se oyen con el motor encendido.
Solo hace falta correrlo para cambiar el tono: python crear-tono.py
"""
import math
import struct
import wave
from pathlib import Path

DESTINO = Path(__file__).parent / "android/app/src/main/res/raw/tono_arribo.wav"
MUESTRAS = 44100
DURACION = 2.1
MI, SI, MI_AGUDO = 659.26, 987.77, 1318.51
# (cuándo empieza, nota, volumen, cuánto tarda en apagarse)
NOTAS = (
    (0.00, MI, 0.8, 0.16),
    (0.13, SI, 0.9, 0.18),
    (0.26, MI_AGUDO, 1.0, 0.34),
    (0.95, MI, 0.8, 0.16),
    (1.08, SI, 0.9, 0.18),
    (1.21, MI_AGUDO, 1.0, 0.42),
)
# Armónicos de una campana: (múltiplo, volumen, qué tan rápido se apaga frente a la nota).
ARMONICOS = ((1, 1.0, 1.0), (2, 0.55, 1.4), (3, 0.28, 2.0), (4.2, 0.14, 3.0))


def muestra(t: float) -> float:
    total = 0.0
    for inicio, nota, volumen, apagado in NOTAS:
        dt = t - inicio
        if dt < 0:
            continue
        golpe = min(1.0, dt / 0.004)  # sin este ataque corto, el inicio suena como un clic
        for multiplo, fuerza, rapidez in ARMONICOS:
            total += (
                volumen * golpe * fuerza * math.exp(-dt * rapidez / apagado)
                * math.sin(2 * math.pi * nota * multiplo * dt)
            )
    return total * min(1.0, (DURACION - t) / 0.05)


def main():
    onda = [muestra(i / MUESTRAS) for i in range(int(MUESTRAS * DURACION))]
    tope = max(abs(v) for v in onda)
    DESTINO.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(DESTINO), "wb") as archivo:
        archivo.setnchannels(1)
        archivo.setsampwidth(2)
        archivo.setframerate(MUESTRAS)
        archivo.writeframes(b"".join(struct.pack("<h", int(v / tope * 0.9 * 32767)) for v in onda))
    print(DESTINO, DESTINO.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
