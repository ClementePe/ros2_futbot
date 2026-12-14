"""Nodo de camara USB (se usa DOS veces, con distinto nombre y parametros).

  /camara_cenital  (en el PC)              webcam del techo   -> /camara_cenital/image_raw   (Image)
  /camara_frontal  (en la Raspberry Pi 4)  camara USB del robot -> /camara_frontal/image_raw/compressed (CompressedImage)
                   (con la Camera Module 2 se usa camera_rpil_ros, que publica en ese mismo topic)

Sustituye a las camaras de Webots: la cenital publica en el MISMO topic que en la simulacion,
asi que /percepcion funciona sin cambios. Es la version ROS 2 de cv2.VideoCapture.

POR QUE COMPRIMIDA LA FRONTAL: viaja por Wi-Fi desde la Raspberry Pi 4 hasta el PC. Una imagen
de 640x480 sin comprimir son ~0,9 MB; en JPEG, unos 30 KB. La cenital no sale del PC, va sin comprimir.

Parametros (config/parametros.yaml, seccion del nodo):
  dispositivo  indice (0, 1...) o ruta (/dev/video0) de la camara
  topic        donde se publica
  comprimir    true = sensor_msgs/CompressedImage en JPEG (el topic debe terminar en /compressed)
  ancho, alto, fps, calidad_jpeg, frame_id
"""
import cv2
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import CompressedImage, Image

from futbot.imagen_ros import a_mensaje, a_mensaje_comprimido


class CamaraUSB(Node):

    def __init__(self):
        super().__init__('camara_usb')  # el launch le pone el nombre real: camara_cenital o camara_frontal
        self.declare_parameter('dispositivo', '0')
        self.declare_parameter('topic', '/camara_cenital/image_raw')
        self.declare_parameter('comprimir', False)
        self.declare_parameter('calidad_jpeg', 70)
        self.declare_parameter('frame_id', 'camara')
        self.declare_parameter('fps', 15.0)
        self.declare_parameter('ancho', 1280)
        self.declare_parameter('alto', 720)
        p = lambda n: self.get_parameter(n).value  # noqa: E731

        dispositivo = str(p('dispositivo'))
        fuente = int(dispositivo) if dispositivo.isdigit() else dispositivo
        self.captura = cv2.VideoCapture(fuente)
        self.captura.set(cv2.CAP_PROP_FRAME_WIDTH, int(p('ancho')))
        self.captura.set(cv2.CAP_PROP_FRAME_HEIGHT, int(p('alto')))
        self.captura.set(cv2.CAP_PROP_FPS, float(p('fps')))
        self.captura.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # siempre la imagen mas nueva (menos retraso)
        if not self.captura.isOpened():
            self.get_logger().error(f'No se pudo abrir la camara {dispositivo} (ver: v4l2-ctl --list-devices)')

        self.comprimir = bool(p('comprimir'))
        self.calidad = int(p('calidad_jpeg'))
        self.frame_id = p('frame_id')
        tipo = CompressedImage if self.comprimir else Image
        self.pub = self.create_publisher(tipo, p('topic'), 2)
        self.create_timer(1.0 / float(p('fps')), self.capturar)
        ancho = int(self.captura.get(cv2.CAP_PROP_FRAME_WIDTH))
        alto = int(self.captura.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self.get_logger().info(f'Camara {dispositivo}: {ancho}x{alto} -> {p("topic")}'
                               f'{" (JPEG)" if self.comprimir else ""}')

    def capturar(self):
        ok, img = self.captura.read()
        if not ok:
            self.get_logger().warn('La camara no entrego imagen', throttle_duration_sec=5.0)
            return
        stamp = self.get_clock().now().to_msg()
        if self.comprimir:
            msg = a_mensaje_comprimido(img, stamp, self.frame_id, self.calidad)
            if msg is not None:
                self.pub.publish(msg)
        else:
            self.pub.publish(a_mensaje(img, stamp, self.frame_id))

    def destroy_node(self):
        self.captura.release()
        super().destroy_node()


def main():
    rclpy.init()
    nodo = CamaraUSB()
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
