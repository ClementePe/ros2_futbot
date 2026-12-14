"""Nodo /percepcion: la Entrega 2 convertida en nodo ROS 2.

ENTRADA
  /camara_cenital/image_raw (sensor_msgs/Image)   imagen del techo (Webots o webcam real)
SALIDAS
  /percepcion/robot     (geometry_msgs/Pose2D)  centro del robot en px y rumbo en rad (antihorario +)
  /percepcion/pelota    (geometry_msgs/Point)   centro de la pelota en px
  /percepcion/angulo    (std_msgs/Float32)      theta de la E2 en grados, 0 = pelota al frente, [-180, 180)
  /percepcion/distancia (std_msgs/Float32)      d de la E2 en px (circulo trasero -> pelota)
  /percepcion/imagen_depurada (sensor_msgs/Image) imagen con bounding boxes, vector y textos

Toda la vision "de verdad" esta en vision.py (sin ROS). Este nodo solo hace de adaptador:
recibe imagenes, llama a vision.detectar() y publica los resultados.
"""
import cv2
import rclpy
from geometry_msgs.msg import Point, Pose2D
from rclpy.node import Node
from sensor_msgs.msg import Image
from std_msgs.msg import Float32

from futbot import vision
from futbot.imagen_ros import a_mensaje, a_numpy


class Percepcion(Node):

    def __init__(self):
        super().__init__('percepcion')
        # Rangos HSV (bajo y alto) de cada color. Se calibran en config/parametros.yaml.
        for color, (bajo, alto) in vision.RANGOS_POR_DEFECTO.items():  # incluye rojo_extra
            self.declare_parameter(f'hsv_{color}_bajo', list(bajo))
            self.declare_parameter(f'hsv_{color}_alto', list(alto))
        self.declare_parameter('color_frente', 'azul')     # circulo delantero (diagrama de la E2)
        self.declare_parameter('area_minima', 20.0)        # px^2: descarta manchas de ruido
        self.declare_parameter('area_maxima', 3000.0)      # px^2: descarta manchas enormes (el arco azul)
        self.declare_parameter('ignorar_x_menor', 0)       # px: alternativa de blue_robot.py (tapar columnas)
        self.declare_parameter('escala_depuracion', 0.5)   # reduce la imagen depurada para aligerar
        self.declare_parameter('mostrar_ventana', False)   # abrir ventana OpenCV (como en la E2)
        self.declare_parameter('imprimir_consola', True)   # imprimir theta y d 1 vez por segundo
        # Paralaje: el techo del robot esta mas cerca de la camara que el piso, y se ve desplazado.
        self.declare_parameter('corregir_paralaje', True)
        self.declare_parameter('altura_camara', 1.2)       # m sobre el piso (simulador: 1.2)
        self.declare_parameter('altura_marcador', 0.150)   # m: techo del Futbot 2000 (circulos)
        self.declare_parameter('altura_pelota', 0.0213)    # m: centro de la pelota de golf

        self.pub_robot = self.create_publisher(Pose2D, '/percepcion/robot', 10)
        self.pub_pelota = self.create_publisher(Point, '/percepcion/pelota', 10)
        self.pub_angulo = self.create_publisher(Float32, '/percepcion/angulo', 10)
        self.pub_distancia = self.create_publisher(Float32, '/percepcion/distancia', 10)
        self.pub_depurada = self.create_publisher(Image, '/percepcion/imagen_depurada', 2)
        # Cola de 1: si llegan imagenes mas rapido de lo que se procesan, se usa siempre la mas nueva.
        self.create_subscription(Image, '/camara_cenital/image_raw', self.al_recibir_imagen, 1)
        self.get_logger().info('Percepcion lista: esperando /camara_cenital/image_raw')

    def rangos(self):
        """Lee los rangos HSV actuales (permite recalibrar en caliente con `ros2 param set`)."""
        return {c: (self.get_parameter(f'hsv_{c}_bajo').value, self.get_parameter(f'hsv_{c}_alto').value)
                for c in vision.RANGOS_POR_DEFECTO}

    def al_recibir_imagen(self, msg):
        img = a_numpy(msg)
        if img is None:
            self.get_logger().warn(f'Formato de imagen no soportado: {msg.encoding}', throttle_duration_sec=5.0)
            return

        frente = self.get_parameter('color_frente').value
        paralaje = None
        if self.get_parameter('corregir_paralaje').value:
            paralaje = {'altura_camara': float(self.get_parameter('altura_camara').value),
                        'altura_robot': float(self.get_parameter('altura_marcador').value),
                        'altura_pelota': float(self.get_parameter('altura_pelota').value)}
        det = vision.detectar(img, self.rangos(), frente,
                              self.get_parameter('area_minima').value,
                              self.get_parameter('ignorar_x_menor').value,
                              self.get_parameter('area_maxima').value,
                              paralaje)

        # Solo se publica lo que se ha detectado: si falta algo, el controlador lo nota por el tiempo.
        if det.robot_ok:
            self.pub_robot.publish(Pose2D(x=float(det.robot_centro[0]), y=float(det.robot_centro[1]),
                                          theta=float(det.robot_rumbo)))
        if det.pelota:
            self.pub_pelota.publish(Point(x=float(det.pelota[0]), y=float(det.pelota[1]), z=0.0))
        if det.theta is not None:
            self.pub_angulo.publish(Float32(data=float(det.theta)))
            self.pub_distancia.publish(Float32(data=float(det.distancia)))
            if self.get_parameter('imprimir_consola').value:
                self.get_logger().info(f'theta = {det.theta:+6.1f} deg | d = {det.distancia:6.1f} px',
                                       throttle_duration_sec=1.0)

        # Imagen depurada (bounding boxes + vector + textos), solo si alguien la mira.
        ventana = self.get_parameter('mostrar_ventana').value
        if ventana or self.pub_depurada.get_subscription_count() > 0:
            dibujo = vision.dibujar(img, det, frente)
            escala = float(self.get_parameter('escala_depuracion').value)
            if 0 < escala < 1:
                dibujo = cv2.resize(dibujo, None, fx=escala, fy=escala, interpolation=cv2.INTER_AREA)
            if self.pub_depurada.get_subscription_count() > 0:
                self.pub_depurada.publish(a_mensaje(dibujo, msg.header.stamp, msg.header.frame_id))
            if ventana:
                cv2.imshow('percepcion', dibujo)
                cv2.waitKey(1)


def main():
    rclpy.init()
    nodo = Percepcion()
    try:
        rclpy.spin(nodo)
    except KeyboardInterrupt:
        pass
    finally:
        cv2.destroyAllWindows()
        nodo.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
