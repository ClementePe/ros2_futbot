#!/usr/bin/env python3
"""Prueba la conexion Raspberry Pi 4 <-> Pico W por Wi-Fi SIN ROS (paso intermedio antes de usar ROS).

Se corre en la Raspberry (por SSH) o en el PC, conectados a la misma zona Wi-Fi que la Pico.
Usa el mismo protocolo que el control WASD del equipo ("vl,vr,sol,rod") y el mismo codigo
de conexion que /puente_pico (futbot/enlace_pico.py).

    python3 prueba_pico_wifi.py                       # prueba automatica (ROBOT LEVANTADO)
    python3 prueba_pico_wifi.py --manual              # escribir ordenes a mano: 35 35 0 0
    python3 prueba_pico_wifi.py --ip 192.168.4.1      # Pico en modo "ap" (red FutBot_1)

IMPORTANTE: la Pico atiende UNA conexion a la vez. Detener antes /puente_pico (robot.launch.py)
y el control WASD.
"""
import argparse
import os
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'futbot'))
from futbot.enlace_pico import EnlacePico  # noqa: E402

IP_POR_DEFECTO = '172.20.10.12'


class Envio:
    """Reenvia la orden actual 20 veces por segundo (el watchdog de la Pico corta a los 500 ms)."""

    def __init__(self, enlace):
        self.enlace = enlace
        self.orden = (0, 0, 0, 0)
        self.pausa = False
        self.vivo = True
        threading.Thread(target=self._bucle, daemon=True).start()

    def _bucle(self):
        while self.vivo:
            if not self.pausa:
                if not self.enlace.conectar_si_toca():
                    time.sleep(0.2)
                    continue
                self.enlace.enviar(*self.orden)
            time.sleep(0.05)

    def poner(self, vl=0, vr=0, sol=0, rod=0, texto=None):
        self.orden = (vl, vr, sol, rod)
        print('  -> %d,%d,%d,%d  %s' % (vl, vr, sol, rod, texto or ''))

    def cerrar(self):
        self.poner(0, 0, 0, 0)
        time.sleep(0.2)
        self.vivo = False
        self.enlace.cerrar(parar=True)


def automatica(e, duty):
    pasos = [
        ('1) Rueda IZQUIERDA adelante', duty, 0),
        ('2) Rueda DERECHA adelante', 0, duty),
        ('3) Las dos adelante (avanza recto)', duty, duty),
        ('4) Las dos atras', -duty, -duty),
        ('5) Giro a la izquierda en el lugar', -duty, duty),
    ]
    for texto, vl, vr in pasos:
        print(texto)
        e.poner(vl, vr)
        time.sleep(2.0)
        e.poner(0, 0)
        time.sleep(0.7)
    print('6) Rodillo al 80 % (2 s)')
    e.poner(rod=80)
    time.sleep(2.0)
    e.poner()
    print('7) Patada (sol 0 -> 1 -> 0)')
    e.poner(sol=1)
    time.sleep(0.25)
    e.poner()
    time.sleep(0.8)
    print('8) Watchdog: las ruedas giran y se deja de enviar 1,5 s -> deben parar a los 0,5 s')
    e.poner(duty, duty)
    time.sleep(1.0)
    e.pausa = True
    print('   (sin enviar)')
    time.sleep(1.5)
    e.poner(0, 0)
    e.pausa = False
    time.sleep(0.5)
    print('Listo.')


def manual(e):
    print('Escribe: vl vr [sol] [rod]   (por ejemplo: 35 35   |  -25 25  |  0 0 1  |  0 0 0 80)')
    print('Enter vacio = parar. q = salir. La orden se repite sola 20 veces por segundo.')
    while True:
        linea = input('> ').strip()
        if linea in ('q', 'salir'):
            break
        try:
            numeros = [int(x) for x in linea.replace(',', ' ').split()] if linea else []
        except ValueError:
            print('  numeros enteros, por favor')
            continue
        numeros = (numeros + [0, 0, 0, 0])[:4]
        e.poner(*numeros)
        if numeros[2]:                      # la patada es un flanco: volver sol a 0
            time.sleep(0.25)
            e.poner(numeros[0], numeros[1], 0, numeros[3])


def main():
    a = argparse.ArgumentParser()
    a.add_argument('--ip', default=IP_POR_DEFECTO, help='IP de la Pico (por defecto %s)' % IP_POR_DEFECTO)
    a.add_argument('--puerto', type=int, default=8080)
    a.add_argument('--duty', type=int, default=35, help='%% de PWM de la prueba (el WASD usa 35)')
    a.add_argument('--manual', action='store_true')
    args = a.parse_args()
    enlace = EnlacePico(args.ip, args.puerto, timeout_conexion=3.0)
    if not enlace.conectar():
        sys.exit('No hay conexion. Revisar: la Pico encendida y en la zona Wi-Fi (consola de Thonny), '
                 'la IP (--ip), y que /puente_pico o el WASD no esten conectados a la Pico.')
    e = Envio(enlace)
    try:
        manual(e) if args.manual else automatica(e, args.duty)
    except KeyboardInterrupt:
        pass
    finally:
        e.cerrar()


if __name__ == '__main__':
    main()
