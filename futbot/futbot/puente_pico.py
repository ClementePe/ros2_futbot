"""Nodo /puente_pico (corre en la Raspberry Pi 4 del robot): ROS 2 -> Pico W por Wi-Fi.

QUE ES: el equipo real de /puente_webots. En la simulacion, /puente_webots movia los motores
de Webots; aqui, /puente_pico se conecta por TCP a la Pico W (codigo del equipo,
SimplifyRepo_FutbolTito) y le manda 20 veces por segundo la misma linea que el control WASD:

    "vl,vr,sol,rod\\n"     (% de PWM de cada rueda, pateador, % del rodillo; ver protocolo.py)

CINEMATICA (lo que la Pico no hace): /cmd_vel trae (v, w) del robot. Se pasa a velocidad de
cada rueda con la formula del robot diferencial (cinematica.py, la de la simulacion), luego a
RPM y luego a % de PWM con la recta calibrada (rpm_a_duty): duty_min..duty_max <-> 0..rpm_max.
Despues se aplican la rampa y la compensacion de cada rueda (trim), como en wasd/main_no_camera.py.

ENTRADAS ROS
  /cmd_vel  (geometry_msgs/Twist)   linear.x (m/s) y angular.z (rad/s)
  /patear   (std_msgs/Bool)         True = una patada (sol=1 unos ciclos y luego 0: flanco)
  /rodillo  (std_msgs/Float32)      % del rodillo, -100..100 (0 = apagado)
SALIDA ROS
  /ruedas/duty (std_msgs/Float32MultiArray)  [vl, vr] enviados a la Pico (para revisar y calibrar)

SEGURIDAD (tres capas)
  - Aqui: si /cmd_vel deja de llegar durante `timeout_cmd_vel` s, se envia velocidad cero.
  - En la Pico: si deja de recibir lineas durante 500 ms, se detiene sola (watchdog de main.py).
  - En la Pico (fork): si no llega nada en 3 s, cierra la conexion y espera otra (reconexion limpia).
"""
import time

import rclpy
from geometry_msgs.msg import Twist
from rclpy.node import Node
from std_msgs.msg import Bool, Float32, Float32MultiArray

from futbot.cinematica import RAD_S_A_RPM, rampa, rpm_a_duty, twist_a_ruedas
from futbot.enlace_pico import EnlacePico


class PuentePico(Node):

    def __init__(self):
        super().__init__('puente_pico')
        self.declare_parameter('ip_pico', '172.20.10.12')       # IP de la Pico W en la zona Wi-Fi
        self.declare_parameter('puerto_pico', 8080)
        self.declare_parameter('hz_envio', 20.0)                # lineas por segundo (watchdog de la Pico: 500 ms)
        self.declare_parameter('timeout_cmd_vel', 0.5)          # s sin /cmd_vel -> velocidad cero
        self.declare_parameter('radio_rueda', 0.0222)           # m (CAD del Futbot 2000)
        self.declare_parameter('semi_distancia_ruedas', 0.0708)  # m (CAD del Futbot 2000)
        self.declare_parameter('rpm_max', 120.0)                # RPM con duty_max (MEDIR: calibrar_velocidad.py)
        self.declare_parameter('duty_max', 60.0)                # % tope de las ruedas (el WASD llega a 35+25)
        self.declare_parameter('duty_min', 25.0)                # % con el que la rueda arranca (MEDIR)
        self.declare_parameter('rpm_zona_muerta', 2.0)
        self.declare_parameter('rampa_duty', 6.0)               # % por ciclo, como RAMP del WASD
        self.declare_parameter('trim_izq', 1.0)                 # como TRIM_L / TRIM_R del WASD
        self.declare_parameter('trim_der', 1.0)
        self.declare_parameter('ciclos_patada', 3)              # ciclos con sol=1 (3 x 50 ms)
        p = lambda n: self.get_parameter(n).value  # noqa: E731

        self.enlace = EnlacePico(p('ip_pico'), p('puerto_pico'), log=self.get_logger().info)
        self.orden = Twist()
        self.t_orden = None
        self.duty = [0.0, 0.0]
        self.rodillo = 0.0
        self.patada = 0          # ciclos que faltan con sol=1
        self.ultimo_log = None
        self.t_log = 0.0
        self.create_subscription(Twist, '/cmd_vel', self.al_recibir_cmd_vel, 10)
        self.create_subscription(Bool, '/patear', self.al_recibir_patear, 10)
        self.create_subscription(Float32, '/rodillo', self.al_recibir_rodillo, 10)
        self.pub_duty = self.create_publisher(Float32MultiArray, '/ruedas/duty', 10)
        self.create_timer(1.0 / float(p('hz_envio')), self.ciclo)
        self.get_logger().info(f'Puente listo: Pico W en {p("ip_pico")}:{p("puerto_pico")}')

    # ------------------------------------------------------------------ ROS
    def al_recibir_cmd_vel(self, msg):
        self.orden = msg
        self.t_orden = self.get_clock().now()

    def al_recibir_patear(self, msg):
        if msg.data:
            self.patada = int(self.get_parameter('ciclos_patada').value)
            self.get_logger().info('Patada')

    def al_recibir_rodillo(self, msg):
        self.rodillo = float(msg.data)
        self.get_logger().info(f'Rodillo al {msg.data:.0f} %')

    # ------------------------------------------------------------------ cinematica
    def duty_objetivo(self):
        """(v, w) del /cmd_vel -> % de PWM de cada rueda (antes de la rampa)."""
        p = lambda n: float(self.get_parameter(n).value)  # noqa: E731
        orden = self.orden
        if self.t_orden is None or (self.get_clock().now() - self.t_orden).nanoseconds / 1e9 > p('timeout_cmd_vel'):
            orden = Twist()  # nadie esta mandando ordenes: quieto
        izq, der = twist_a_ruedas(orden.linear.x, orden.angular.z, p('rpm_max') / RAD_S_A_RPM,
                                  p('radio_rueda'), p('semi_distancia_ruedas'))
        d = [rpm_a_duty(w * RAD_S_A_RPM, p('rpm_max'), p('duty_min'), p('duty_max'), p('rpm_zona_muerta'))
             for w in (izq, der)]
        return d[0] * p('trim_izq'), d[1] * p('trim_der')

    def ciclo(self):
        paso = float(self.get_parameter('rampa_duty').value)
        objetivo = self.duty_objetivo()
        self.duty = [rampa(self.duty[i], objetivo[i], paso) for i in (0, 1)]
        sol = 1 if self.patada > 0 else 0
        if self.patada > 0:
            self.patada -= 1
        if self.enlace.conectar_si_toca():
            self.enlace.enviar(self.duty[0], self.duty[1], sol, self.rodillo)
        self.pub_duty.publish(Float32MultiArray(data=[float(round(self.duty[0])), float(round(self.duty[1]))]))
        actual = (round(self.duty[0]), round(self.duty[1]), round(self.rodillo))
        # Como mucho un mensaje cada 0,5 s, y solo se anota lo que de verdad se imprimio:
        # asi el valor final de una rampa (p. ej. 31 tras pasar por 6, 12, 18...) siempre aparece.
        ahora = time.monotonic()
        if actual != self.ultimo_log and ahora - self.t_log >= 0.5:
            self.get_logger().info(f'-> vl={actual[0]} vr={actual[1]} rod={actual[2]}')
            self.ultimo_log = actual
            self.t_log = ahora

    def destroy_node(self):
        self.enlace.cerrar(parar=True)  # dejar el robot quieto al salir
        super().destroy_node()


def main():
    rclpy.init()
    nodo = PuentePico()
    try:
        rclpy.spin(nodo)
    except KeyboardInterrupt:
        pass
    finally:
        nodo.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
