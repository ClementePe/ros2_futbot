"""Nodo /controlador: ejecuta las rutinas de las Entregas 3 y 4 y publica /cmd_vel.

ENTRADAS
  /percepcion/robot  (geometry_msgs/Pose2D)  pose del robot en px (de /percepcion)
  /percepcion/pelota (geometry_msgs/Point)   pelota en px
SALIDAS
  /cmd_vel            (geometry_msgs/Twist)  orden de velocidad para el puente (Webots o robot real)
  /controlador/estado (std_msgs/String)      "rutina:fase", util para la presentacion y para rosbag

La logica esta en rutinas.py (sin ROS). Este nodo:
  1. guarda la ultima pose y pelota recibidas (y cuando llegaron),
  2. cada 1/frecuencia s llama a Planificador.paso() y publica el Twist resultante,
  3. si los datos tienen mas de `timeout_datos` s, para el robot por seguridad,
  4. permite cambiar de rutina sin reiniciar:  ros2 param set /controlador rutina empujar_al_arco
"""
import rclpy
from geometry_msgs.msg import Point, Pose2D, Twist
from rcl_interfaces.msg import SetParametersResult
from rclpy.node import Node
from std_msgs.msg import String

from futbot.pid import ORIGEN as ORIGEN_PID
from futbot.rutinas import RUTINAS, Config, Planificador, config_desde_dict


class Controlador(Node):

    def __init__(self):
        super().__init__('controlador')
        self.declare_parameter('rutina', 'detenido')
        self.declare_parameter('frecuencia', 20.0)     # Hz del lazo de control
        self.declare_parameter('timeout_datos', 0.5)   # s sin percepcion -> parar
        # Un parametro ROS por cada campo de Config (mismos nombres y valores por defecto).
        por_defecto = Config()
        for nombre in Config.nombres():
            valor = getattr(por_defecto, nombre)
            self.declare_parameter(nombre, list(valor) if isinstance(valor, tuple) else float(valor))

        self.pose = None
        self.pelota = None
        self.t_pose = None
        self.t_pelota = None
        self.planificador = None
        self._pendiente = True  # hay que (re)crear el planificador en el proximo ciclo

        self.create_subscription(Pose2D, '/percepcion/robot', self.al_recibir_robot, 10)
        self.create_subscription(Point, '/percepcion/pelota', self.al_recibir_pelota, 10)
        self.pub_cmd = self.create_publisher(Twist, '/cmd_vel', 10)
        self.pub_estado = self.create_publisher(String, '/controlador/estado', 10)
        # Cualquier cambio de parametro (rutina o ganancias) reinicia la rutina con los valores nuevos.
        self.add_on_set_parameters_callback(self.al_cambiar_parametros)
        self.create_timer(1.0 / float(self.get_parameter('frecuencia').value), self.ciclo)
        self.get_logger().info(f'Controlador listo (PID: {ORIGEN_PID}). Rutinas: {", ".join(RUTINAS)}')

    # ------------------------------------------------------------------ callbacks
    def ahora(self):
        return self.get_clock().now().nanoseconds / 1e9

    def al_recibir_robot(self, msg):
        self.pose = (msg.x, msg.y, msg.theta)
        self.t_pose = self.ahora()

    def al_recibir_pelota(self, msg):
        self.pelota = (msg.x, msg.y)
        self.t_pelota = self.ahora()

    def al_cambiar_parametros(self, parametros):
        for p in parametros:
            if p.name == 'rutina' and p.value not in RUTINAS:
                return SetParametersResult(successful=False, reason=f'Rutina desconocida. Opciones: {RUTINAS}')
        self._pendiente = True
        return SetParametersResult(successful=True)

    # ------------------------------------------------------------------ lazo de control
    def crear_planificador(self):
        rutina = self.get_parameter('rutina').value
        valores = {n: self.get_parameter(n).value for n in Config.nombres()}
        self.planificador = Planificador(rutina, config_desde_dict(valores), time_fn=self.ahora)
        self._pendiente = False
        self.get_logger().info(f'Rutina activa: {rutina}')

    def fresco(self, t):
        return t is not None and self.ahora() - t < float(self.get_parameter('timeout_datos').value)

    def ciclo(self):
        if self._pendiente:
            self.crear_planificador()
        pose = self.pose if self.fresco(self.t_pose) else None
        pelota = self.pelota if self.fresco(self.t_pelota) else None

        salida = self.planificador.paso(pose, pelota)
        for evento in self.planificador.eventos:
            self.get_logger().info(evento)
        self.planificador.eventos.clear()

        cmd = Twist()
        cmd.linear.x = salida.v
        cmd.angular.z = salida.w
        self.pub_cmd.publish(cmd)
        self.pub_estado.publish(String(data=f'{self.planificador.rutina}:{salida.fase}'))

    def parar(self):
        self.pub_cmd.publish(Twist())


def main():
    rclpy.init()
    nodo = Controlador()
    try:
        rclpy.spin(nodo)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            nodo.parar()  # dejar el robot quieto al salir
        except Exception:
            pass
        nodo.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
