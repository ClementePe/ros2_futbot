"""Nodo /teclado: manejar el robot con el teclado (para las primeras pruebas con el robot real).

Se ejecuta en una terminal (no en un launch, porque necesita leer el teclado):
    ros2 run futbot teclado

    w / s     acelerar / frenar (y retroceder)       a / d   girar a la izquierda / derecha
    espacio   parar                                  k       patear (/patear)
    r         encender / apagar el rodillo (/rodillo) q       salir (deja el robot quieto)

Publica /cmd_vel 10 veces por segundo aunque no se pulse nada: asi /puente_pico no corta
por falta de ordenes. No hace falta instalar teleop_twist_keyboard.
"""
import select
import sys
import termios
import tty

import rclpy
from geometry_msgs.msg import Twist
from rclpy.node import Node
from std_msgs.msg import Bool, Float32

AYUDA = '''
  w / s     acelerar / frenar (y retroceder)        a / d   girar a la izquierda / derecha
  espacio   parar                                   k       patear
  r         encender / apagar el rodillo            q       salir (deja el robot quieto)
'''


class Teclado(Node):

    def __init__(self):
        super().__init__('teclado')
        self.paso_v = self.declare_parameter('paso_v', 0.03).value        # m/s por pulsacion
        self.paso_w = self.declare_parameter('paso_w', 0.3).value         # rad/s por pulsacion
        self.v_max = self.declare_parameter('v_max', 0.25).value
        self.w_max = self.declare_parameter('w_max', 2.0).value
        self.potencia_rodillo = self.declare_parameter('potencia_rodillo', 80.0).value
        self.v = 0.0
        self.w = 0.0
        self.rodillo = False
        self.pub_cmd = self.create_publisher(Twist, '/cmd_vel', 10)
        self.pub_patear = self.create_publisher(Bool, '/patear', 10)
        self.pub_rodillo = self.create_publisher(Float32, '/rodillo', 10)
        self.create_timer(0.1, self.ciclo)
        print(AYUDA)

    def tecla(self):
        """Devuelve la tecla pulsada o None (sin esperar)."""
        if select.select([sys.stdin], [], [], 0)[0]:
            return sys.stdin.read(1)
        return None

    def ciclo(self):
        t = self.tecla()
        if t == 'w':
            self.v = min(self.v_max, self.v + self.paso_v)
        elif t == 's':
            self.v = max(-self.v_max, self.v - self.paso_v)
        elif t == 'a':
            self.w = min(self.w_max, self.w + self.paso_w)
        elif t == 'd':
            self.w = max(-self.w_max, self.w - self.paso_w)
        elif t == ' ':
            self.v = self.w = 0.0
        elif t == 'k':
            self.pub_patear.publish(Bool(data=True))
        elif t == 'r':
            self.rodillo = not self.rodillo
            self.pub_rodillo.publish(Float32(data=self.potencia_rodillo if self.rodillo else 0.0))
        elif t == 'q':
            raise KeyboardInterrupt
        if t is not None:
            print(f'\rv = {self.v:+.2f} m/s   w = {self.w:+.2f} rad/s   rodillo = {"si" if self.rodillo else "no"}   ',
                  end='', flush=True)
        msg = Twist()
        msg.linear.x = self.v
        msg.angular.z = self.w
        self.pub_cmd.publish(msg)


def main():
    if not sys.stdin.isatty():
        print('teclado necesita una terminal: ejecutalo con "ros2 run futbot teclado", no desde un launch.')
        return
    configuracion = termios.tcgetattr(sys.stdin)
    tty.setcbreak(sys.stdin.fileno())  # leer tecla a tecla, sin esperar Enter
    rclpy.init()
    nodo = Teclado()
    try:
        rclpy.spin(nodo)
    except KeyboardInterrupt:
        pass
    finally:
        termios.tcsetattr(sys.stdin, termios.TCSADRAIN, configuracion)
        try:
            nodo.pub_cmd.publish(Twist())
            nodo.pub_rodillo.publish(Float32(data=0.0))
        except Exception:  # noqa: BLE001
            pass
        print()
        nodo.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
