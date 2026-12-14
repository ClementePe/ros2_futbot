"""Protocolo entre la Raspberry Pi 4 (nodo /puente_pico) y la Pico W: el del equipo.

Es el mismo que usa el control WASD del repositorio SimplifyRepo_FutbolTito
(wasd/client.py -> pico/main.py), por TCP al puerto 8080 de la Pico:

    "vl,vr,sol,rod\\n"     una linea por mensaje (termina en salto de linea)

    vl, vr   % de PWM de la rueda izquierda y derecha, enteros de -100 a 100
             (positivo = hacia adelante; hw.py aplica LEFT_SIGN / RIGHT_SIGN)
    sol      pateador: la Pico patea cuando sol pasa de 0 a 1 (flanco de subida)
    rod      % de PWM del rodillo (dribbler), entero (el WASD usa 0 u 80)

La Pico no responde nada. Si no recibe una linea en 500 ms, detiene todo (watchdog).
"""

PUERTO = 8080


def _entero(x, minimo=-100, maximo=100):
    return int(max(minimo, min(maximo, round(x))))


def linea(vl, vr, sol=0, rod=0):
    """Texto de un mensaje, listo para enviar (ya recortado a -100..100)."""
    return '%d,%d,%d,%d\n' % (_entero(vl), _entero(vr), 1 if sol else 0, _entero(rod))


def interpretar(linea_bytes):
    """Lo mismo que hace pico/main.py con cada linea: (vl, vr, sol, rod) o None si no es valida."""
    partes = linea_bytes.strip().split(b',')
    if len(partes) != 4:
        return None
    try:
        return tuple(int(p) for p in partes)
    except ValueError:
        return None
