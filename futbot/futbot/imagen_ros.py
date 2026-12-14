"""Conversion entre imagenes de ROS y arrays de numpy (sin depender de cv_bridge).

cv_bridge no siempre esta disponible en un ROS compilado desde fuente; para imagenes
bgr8/bgra8/rgb8 la conversion es un simple reinterpretado de bytes. Las imagenes
comprimidas (JPEG, sensor_msgs/CompressedImage) se codifican y decodifican con OpenCV.
"""
import array

import cv2
import numpy as np
from sensor_msgs.msg import CompressedImage, Image

CANALES = {'bgr8': 3, 'rgb8': 3, 'bgra8': 4, 'rgba8': 4, 'mono8': 1}


def a_numpy(msg):
    """sensor_msgs/Image -> array (alto, ancho, canales) en BGR. Devuelve None si el formato no se soporta."""
    canales = CANALES.get(msg.encoding)
    if canales is None:
        return None
    datos = np.frombuffer(msg.data, dtype=np.uint8)
    # `step` puede traer relleno al final de cada fila: se recorta.
    img = datos.reshape(msg.height, msg.step)[:, :msg.width * canales].reshape(msg.height, msg.width, canales)
    if msg.encoding == 'rgb8':
        img = img[:, :, ::-1]
    elif msg.encoding == 'rgba8':
        img = img[:, :, 2::-1]
    elif msg.encoding == 'bgra8':
        img = img[:, :, :3]
    elif msg.encoding == 'mono8':
        img = np.repeat(img, 3, axis=2)
    return np.ascontiguousarray(img)


def a_mensaje(img_bgr, stamp, frame_id):
    """Array BGR (alto, ancho, 3) -> sensor_msgs/Image bgr8."""
    msg = Image()
    msg.header.stamp = stamp
    msg.header.frame_id = frame_id
    msg.height, msg.width = img_bgr.shape[:2]
    msg.encoding = 'bgr8'
    msg.is_bigendian = 0
    msg.step = msg.width * 3
    msg.data = array.array('B', np.ascontiguousarray(img_bgr).tobytes())
    return msg


def a_mensaje_comprimido(img_bgr, stamp, frame_id, calidad=70):
    """Array BGR -> sensor_msgs/CompressedImage en JPEG (para mandar por Wi-Fi). None si falla."""
    ok, jpeg = cv2.imencode('.jpg', img_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), int(calidad)])
    if not ok:
        return None
    msg = CompressedImage()
    msg.header.stamp = stamp
    msg.header.frame_id = frame_id
    msg.format = 'jpeg'
    msg.data = array.array('B', jpeg.tobytes())
    return msg


def comprimido_a_numpy(msg):
    """sensor_msgs/CompressedImage -> array BGR. None si no se puede decodificar."""
    datos = np.frombuffer(msg.data, dtype=np.uint8)
    return cv2.imdecode(datos, cv2.IMREAD_COLOR)
