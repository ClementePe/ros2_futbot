"""Nodo /visor: muestra en una ventana cualquier topic de imagen (normal o comprimida).

POR QUE EXISTE: rqt_image_view no esta instalado en el ROS compilado desde fuente del PC.
Este visor solo usa OpenCV (ya necesario para la percepcion).

Si el topic termina en /compressed se suscribe a sensor_msgs/CompressedImage (JPEG), que es
como llega la camara frontal desde la Raspberry Pi 4 por Wi-Fi; si no, a sensor_msgs/Image.

Uso:
  ros2 run futbot visor                                                  # camara frontal del robot
  ros2 run futbot visor --ros-args -p topic:=/percepcion/imagen_depurada
  ros2 run futbot visor --ros-args -p topic:=/camara_cenital/image_raw -p escala:=0.5
Para cerrar: clic en la ventana y tecla q (o Esc), cerrar la ventana con la X, o Ctrl+C en la terminal.
"""
import cv2
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import CompressedImage, Image

from futbot.imagen_ros import a_numpy, comprimido_a_numpy


class Visor(Node):

    def __init__(self):
        super().__init__('visor')
        self.declare_parameter('topic', '/camara_frontal/image_raw/compressed')
        self.declare_parameter('escala', 1.0)
        self.topic = self.get_parameter('topic').value
        self.titulo = f'visor {self.topic}'
        self.comprimido = self.topic.endswith('/compressed')
        tipo = CompressedImage if self.comprimido else Image
        self.vista = False       # True cuando OpenCV confirmo que la ventana esta visible
        self.create_subscription(tipo, self.topic, self.al_recibir_imagen, 1)
        self.get_logger().info(f'Mostrando {self.topic} (clic en la ventana y q, la X o Ctrl+C para salir)')

    def al_recibir_imagen(self, msg):
        img = comprimido_a_numpy(msg) if self.comprimido else a_numpy(msg)
        if img is None:
            self.get_logger().warn('Imagen en un formato no soportado', throttle_duration_sec=5.0)
            return
        escala = float(self.get_parameter('escala').value)
        if escala > 0 and escala != 1.0:
            img = cv2.resize(img, None, fx=escala, fy=escala, interpolation=cv2.INTER_AREA)
        # Si la ventana estuvo visible y ya no lo esta, la cerraron con la X: salir (si no, imshow
        # la volveria a abrir). Solo se usa si OpenCV llego a confirmar que estaba visible.
        if self.vista and cv2.getWindowProperty(self.titulo, cv2.WND_PROP_VISIBLE) < 1:
            raise KeyboardInterrupt
        cv2.imshow(self.titulo, img)
        # waitKey solo recibe la tecla si la VENTANA de la imagen esta activa (no la terminal).
        tecla = cv2.waitKey(1) & 0xFF
        if not self.vista and cv2.getWindowProperty(self.titulo, cv2.WND_PROP_VISIBLE) >= 1:
            self.vista = True
        if tecla in (ord('q'), ord('Q'), 27):   # 27 = Esc
            raise KeyboardInterrupt


def main():
    rclpy.init()
    nodo = Visor()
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
