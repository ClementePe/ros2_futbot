"""Nodo de demostracion: la "logica" que antes vivia en blank_controller.py.

QUE ES: un nodo ROS 2 (/demo_cmd) que publica ordenes de movimiento en /cmd_vel.

PARA QUE SE NECESITA: es el "mando a distancia automatico". blank_controller
avanzaba y retrocedia tocando los motores directamente; ahora esa decision vive
en un nodo independiente que NO sabe nada del hardware: lo mismo movia el robot
de Webots y ahora mueve el robot real (a traves de /puente_pico).

Secuencia (en bucle): avanzar -> retroceder -> girar -> parar.
Parametros configurables al lanzar (--ros-args -p nombre:=valor):
  velocidad (m/s), giro (rad/s), duracion (segundos por tramo).
"""
import rclpy
from geometry_msgs.msg import Twist
from rclpy.node import Node


class DemoCmd(Node):

    def __init__(self):
        super().__init__('demo_cmd')  # nombre del nodo en ROS: /demo_cmd

        # Parametros ROS: tienen un valor por defecto, pero se pueden cambiar
        # sin tocar el codigo, p. ej.: ros2 run futbot demo_cmd --ros-args -p velocidad:=0.12
        v = self.declare_parameter('velocidad', 0.08).value
        w = self.declare_parameter('giro', 1.0).value
        self.duracion = self.declare_parameter('duracion', 2.0).value

        # El "guion" del movimiento: (nombre del tramo, v lineal, w angular).
        self.plan = [
            ('avanzar', v, 0.0),
            ('retroceder', -v, 0.0),
            ('girar', 0.0, w),
            ('parar', 0.0, 0.0),
        ]
        self.tramo = 0                              # indice del tramo actual
        self.inicio_tramo = self.get_clock().now()  # cuando empezo el tramo actual

        # Publicador en /cmd_vel: el canal que escucha /puente_pico.
        self.pub = self.create_publisher(Twist, '/cmd_vel', 10)
        # Temporizador: ROS llamara a tick() cada 0,1 s (10 Hz).
        self.create_timer(0.1, self.tick)
        self.get_logger().info(f'Tramo: {self.plan[0][0]}')

    def tick(self):
        """Se ejecuta 10 veces por segundo: decide el tramo y publica la orden."""
        # Segundos transcurridos desde que empezo el tramo actual.
        transcurrido = (self.get_clock().now() - self.inicio_tramo).nanoseconds / 1e9
        if transcurrido >= self.duracion:
            # Pasar al siguiente tramo (el % hace que vuelva al primero al final).
            self.tramo = (self.tramo + 1) % len(self.plan)
            self.inicio_tramo = self.get_clock().now()
            self.get_logger().info(f'Tramo: {self.plan[self.tramo][0]}')

        # Construir y publicar el mensaje Twist del tramo actual.
        _, v, w = self.plan[self.tramo]
        msg = Twist()
        msg.linear.x = v   # avanzar (+) o retroceder (-)
        msg.angular.z = w  # girar a la izquierda (+) o a la derecha (-)
        self.pub.publish(msg)


def main():
    rclpy.init()        # inicializa ROS 2 en este proceso
    nodo = DemoCmd()
    try:
        rclpy.spin(nodo)  # bucle de ROS: atiende el timer hasta que se pulse Ctrl+C
    except KeyboardInterrupt:
        pass
    finally:
        try:
            nodo.pub.publish(Twist())  # al salir, mandar "todo a cero" para dejar el robot quieto
        except Exception:
            pass  # con Ctrl+C el contexto ROS puede estar ya cerrado
        nodo.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
