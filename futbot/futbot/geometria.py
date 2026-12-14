"""Geometria en el plano de la imagen cenital (funciones puras, sin ROS ni Webots).

CONVENCION DE EJES (igual que el diagrama de la Entrega 2):
  - La imagen tiene el origen arriba a la izquierda, x hacia la derecha e y hacia ABAJO (pixeles).
  - Para los angulos usamos la convencion matematica habitual vista desde arriba:
    0 rad = hacia la derecha de la imagen y POSITIVO = giro antihorario (a la izquierda).
    Como el eje y de la imagen apunta hacia abajo, se invierte su signo al calcular angulos.
  - Asi, un angulo positivo coincide con un Twist.angular.z positivo (girar a la izquierda).
"""
import math


def normalizar_grados(angulo):
    """Lleva cualquier angulo en grados al rango [-180, 180)."""
    return (angulo + 180.0) % 360.0 - 180.0


def angulo_vector(dx, dy):
    """Angulo (rad, antihorario +) de un vector expresado en pixeles de imagen (y hacia abajo)."""
    return math.atan2(-dy, dx)


def distancia(a, b):
    """Distancia euclidiana entre dos puntos (x, y) en pixeles."""
    return math.hypot(b[0] - a[0], b[1] - a[1])


def error_angular(origen, rumbo_rad, objetivo):
    """Grados que debe girar un robot en `origen`, que mira hacia `rumbo_rad`, para apuntar a `objetivo`.

    Positivo = el objetivo esta a la izquierda (girar antihorario).
    0 = el objetivo esta justo al frente. Rango [-180, 180).
    """
    hacia_objetivo = angulo_vector(objetivo[0] - origen[0], objetivo[1] - origen[1])
    return normalizar_grados(math.degrees(hacia_objetivo - rumbo_rad))


def angulo_entre(trasero, delantero, objetivo):
    """Angulo theta de la Entrega 2, en grados.

    Es el angulo entre el vector del robot (circulo trasero -> circulo delantero) y el
    vector desde el circulo trasero hasta el objetivo. Vale 0 si el objetivo esta justo
    al frente y esta en [-180, 180). Positivo = objetivo a la izquierda del robot.
    """
    rumbo = angulo_vector(delantero[0] - trasero[0], delantero[1] - trasero[1])
    return error_angular(trasero, rumbo, objetivo)


def punto_detras(pelota, objetivo, separacion):
    """Punto situado a `separacion` px de la pelota, en la recta objetivo-pelota y del lado contrario al objetivo.

    Es donde debe colocarse el robot antes de empujar/golpear la pelota hacia `objetivo`.
    """
    dx, dy = objetivo[0] - pelota[0], objetivo[1] - pelota[1]
    norma = math.hypot(dx, dy) or 1.0
    return (pelota[0] - dx / norma * separacion, pelota[1] - dy / norma * separacion)


def punto_intermedio(desde, hasta, fraccion):
    """Punto en el segmento desde->hasta (fraccion 0 = desde, 1 = hasta)."""
    return (desde[0] + (hasta[0] - desde[0]) * fraccion, desde[1] + (hasta[1] - desde[1]) * fraccion)
