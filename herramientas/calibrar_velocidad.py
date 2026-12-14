#!/usr/bin/env python3
"""Mide la recta "% de PWM -> RPM" del robot real para /puente_pico (sin ROS).

La Pico del equipo recibe % de PWM, no velocidades. Para que /cmd_vel (m/s, rad/s) se
convierta bien, /puente_pico necesita tres numeros de parametros.yaml (seccion puente_pico):
    duty_min  % con el que el robot apenas empieza a moverse
    duty_max  % tope (por defecto 60, como el WASD)
    rpm_max   RPM de las ruedas con duty_max
Este programa hace avanzar el robot EN EL PISO, en linea recta, a varios % durante unos
segundos; tu mides con una huincha cuanto avanzo y el programa calcula la recta.

    python3 calibrar_velocidad.py                          # Pico en 172.20.10.12
    python3 calibrar_velocidad.py --ip 192.168.4.1 --duties 30 40 50 60 --segundos 2

Detener antes /puente_pico (la Pico atiende una conexion a la vez). Hace falta ~2 m libres.
"""
import argparse
import math
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'futbot'))
from futbot.cinematica import rampa  # noqa: E402
from futbot.enlace_pico import EnlacePico  # noqa: E402

RADIO_RUEDA = 0.0222   # m (CAD); si se midio otro, pasar --radio


def avanzar(enlace, duty, segundos, paso_rampa=6.0):
    """Avanza recto con la misma rampa que /puente_pico. Devuelve el tiempo 'equivalente' a
    velocidad constante (descuenta la mitad del tiempo de rampa)."""
    actual = 0.0
    t0 = time.monotonic()
    while time.monotonic() - t0 < segundos:
        actual = rampa(actual, duty, paso_rampa)
        enlace.enviar(actual, actual)
        time.sleep(0.05)
    for _ in range(10):
        enlace.enviar(0, 0)
        time.sleep(0.05)
    t_rampa = (duty / paso_rampa) * 0.05
    return segundos - t_rampa / 2


def ajustar_recta(puntos):
    """Minimos cuadrados rpm = a * duty + b con los puntos (duty, rpm) donde hubo movimiento."""
    n = len(puntos)
    sx = sum(d for d, _ in puntos)
    sy = sum(r for _, r in puntos)
    sxx = sum(d * d for d, _ in puntos)
    sxy = sum(d * r for d, r in puntos)
    a = (n * sxy - sx * sy) / (n * sxx - sx * sx)
    b = (sy - a * sx) / n
    return a, b


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--ip', default='172.20.10.12')
    p.add_argument('--puerto', type=int, default=8080)
    p.add_argument('--duties', type=int, nargs='+', default=[30, 40, 50, 60])
    p.add_argument('--segundos', type=float, default=2.0)
    p.add_argument('--duty-max', type=float, default=60.0)
    p.add_argument('--radio', type=float, default=RADIO_RUEDA, help='radio de la rueda en m')
    args = p.parse_args()

    enlace = EnlacePico(args.ip, args.puerto, timeout_conexion=3.0)
    if not enlace.conectar():
        sys.exit('No hay conexion con la Pico (revisar IP y que /puente_pico este detenido).')
    puntos = []
    try:
        for duty in args.duties:
            input(f'\nPoner el robot en la marca de partida, mirando a lo largo de la huincha. '
                  f'Enter para avanzar al {duty} % durante {args.segundos} s ...')
            t = avanzar(enlace, duty, args.segundos)
            txt = input('  Distancia recorrida en cm (0 si no se movio): ').strip().replace(',', '.')
            cm = float(txt or 0)
            v = cm / 100.0 / t
            rpm = v / (2 * math.pi * args.radio) * 60
            print(f'  -> {v:.3f} m/s = {rpm:.1f} RPM')
            if cm > 0:
                puntos.append((duty, rpm))
            desvio = input('  Se desvio? i = hacia la izquierda, d = hacia la derecha, Enter = recto: ').strip().lower()
            if desvio == 'i':
                print('     La rueda DERECHA es mas rapida: bajar trim_der de a 0.03')
            elif desvio == 'd':
                print('     La rueda IZQUIERDA es mas rapida: bajar trim_izq de a 0.03')
    except KeyboardInterrupt:
        pass
    finally:
        enlace.cerrar(parar=True)

    if len(puntos) < 2:
        sys.exit('\nHacen falta al menos dos % con movimiento para calcular la recta.')
    a, b = ajustar_recta(puntos)
    duty_min = max(0.0, -b / a)
    rpm_max = a * args.duty_max + b
    print('\nduty %   RPM medidas   RPM de la recta')
    for d, r in puntos:
        print(f'  {d:4.0f}   {r:9.1f}   {a * d + b:9.1f}')
    print('\n=== Copiar en futbot/config/parametros.yaml (seccion puente_pico, en la Raspberry) ===')
    print(f'    rpm_max: {rpm_max:.1f}')
    print(f'    duty_max: {args.duty_max:.1f}')
    print(f'    duty_min: {duty_min:.1f}')
    print(f'\n(con estos valores, {args.duty_max:.0f} % = {rpm_max * 2 * math.pi * args.radio / 60:.2f} m/s)')


if __name__ == '__main__':
    main()
