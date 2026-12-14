"""Vision por computador de la Entrega 2 (funciones puras: solo OpenCV y numpy, sin ROS).

QUE HACE: a partir de una imagen cenital BGR encuentra los dos circulos del robot
(azul y rojo) y la pelota amarilla, y calcula:
  - bounding box y centro de cada color,
  - la pose del robot (centro y rumbo),
  - theta: angulo entre el robot y la pelota (grados, 0 = pelota al frente, [-180, 180)),
  - d: distancia del circulo trasero a la pelota (pixeles).

POR QUE ASI: es el metodo pedido en la Entrega 2 (segmentacion por color en HSV).
Al no depender de ROS, estas funciones se prueban con pytest (test/test_vision.py).
"""
import math
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

import cv2
import numpy as np

from futbot import geometria

# Rangos HSV por defecto (tomados de blue_robot.py del simulador del profesor).
# OpenCV usa H en [0, 180], S y V en [0, 255]. En el laboratorio real hay que recalibrarlos.
RANGOS_POR_DEFECTO = {
    'amarillo': ((20, 100, 100), (30, 255, 255)),
    'azul': ((110, 200, 100), (120, 255, 255)),
    'rojo': ((160, 100, 100), (180, 255, 255)),
    # El rojo "da la vuelta" en el circulo de matices: H cerca de 180 Y cerca de 0.
    # Este segundo rango se suma (OR) a la mascara del rojo.
    'rojo_extra': ((0, 100, 100), (10, 255, 255)),
}
COLORES = ('amarillo', 'azul', 'rojo')


@dataclass
class Blob:
    """Una mancha de color detectada."""
    centro: Tuple[float, float]           # (x, y) en pixeles
    caja: Tuple[int, int, int, int]       # bounding box (x, y, ancho, alto)
    area: float                           # area en pixeles^2


@dataclass
class Deteccion:
    """Resultado completo de procesar una imagen."""
    blobs: Dict[str, Optional[Blob]]      # 'amarillo', 'azul', 'rojo' -> Blob o None
    robot_centro: Optional[Tuple[float, float]] = None
    robot_rumbo: Optional[float] = None   # rad, antihorario +, 0 = derecha de la imagen
    theta: Optional[float] = None         # grados, Entrega 2
    distancia: Optional[float] = None     # pixeles, Entrega 2

    @property
    def robot_ok(self):
        return self.robot_centro is not None

    @property
    def pelota(self):
        b = self.blobs.get('amarillo')
        return b.centro if b else None


def mascara(imagen_hsv, bajo, alto):
    """Mascara binaria (0/255) de los pixeles cuyo HSV esta entre `bajo` y `alto`."""
    return cv2.inRange(imagen_hsv, np.array(bajo, dtype=np.uint8), np.array(alto, dtype=np.uint8))


def mayor_mancha(mascara_binaria, area_minima=20.0, area_maxima=3000.0):
    """Devuelve la mancha (contorno) mas grande con area entre area_minima y area_maxima, o None.

    - Usar contornos (y no todos los pixeles) evita que un pixel suelto de ruido agrande la
      bounding box, que es lo que pasa con PIL.Image.getbbox().
    - area_maxima descarta manchas demasiado grandes para ser un circulo del robot o la pelota:
      por ejemplo el arco propio, que es del mismo azul (~13000 px^2 frente a ~500 px^2).
    """
    contornos, _ = cv2.findContours(mascara_binaria, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    validos = [c for c in contornos if area_minima <= cv2.contourArea(c) <= area_maxima]
    if not validos:
        return None
    mayor = max(validos, key=cv2.contourArea)
    area = cv2.contourArea(mayor)
    m = cv2.moments(mayor)
    if m['m00'] == 0:
        return None
    centro = (m['m10'] / m['m00'], m['m01'] / m['m00'])  # centroide
    return Blob(centro=centro, caja=tuple(int(v) for v in cv2.boundingRect(mayor)), area=area)


def corregir_paralaje(punto, centro_optico, altura_camara, altura_objeto):
    """Lleva al plano del piso un punto visto por una camara cenital que mira hacia abajo.

    Un objeto a `altura_objeto` metros se ve desplazado hacia afuera del centro de la imagen
    (mas cerca de la camara = mas grande y mas lejos del centro). El punto del piso que esta justo
    debajo es:  centro + (punto - centro) * (H - h) / H.
    Ejemplo: techo del Futbot 2000 a 0.15 m con la camara a 1.2 m -> el robot se ve 12.5 % mas lejos
    del centro de lo que esta; a 1 m del centro de la cancha son ~12 cm de error si no se corrige.
    """
    if altura_camara <= 0 or altura_objeto <= 0:
        return punto
    f = (altura_camara - altura_objeto) / altura_camara
    return (centro_optico[0] + (punto[0] - centro_optico[0]) * f,
            centro_optico[1] + (punto[1] - centro_optico[1]) * f)


def detectar(imagen_bgr, rangos=None, color_frente='azul', area_minima=20.0, ignorar_x_menor=0,
             area_maxima=3000.0, paralaje=None):
    """Procesa una imagen BGR y devuelve una Deteccion.

    color_frente: color del circulo DELANTERO del robot ('azul' segun el diagrama de la E2).
    ignorar_x_menor: columnas [0, ignorar_x_menor) se ignoran para el azul (lo que hace
                     blue_robot.py para no confundir el arco propio). Por defecto 0: el filtro
                     por area_maxima ya descarta el arco y permite ver al robot dentro de el.
    paralaje: None (sin corregir) o dict con altura_camara, altura_robot y altura_pelota (m).
              Corrige los centros de los circulos y de la pelota al plano del piso
              (ver corregir_paralaje); el centro optico se toma en el centro de la imagen.
    """
    rangos = rangos or RANGOS_POR_DEFECTO
    hsv = cv2.cvtColor(imagen_bgr, cv2.COLOR_BGR2HSV)

    blobs = {}
    for color in COLORES:
        bajo, alto = rangos[color]
        m = mascara(hsv, bajo, alto)
        if f'{color}_extra' in rangos:
            m = cv2.bitwise_or(m, mascara(hsv, *rangos[f'{color}_extra']))
        if color == 'azul' and ignorar_x_menor > 0:
            m[:, :int(ignorar_x_menor)] = 0
        blobs[color] = mayor_mancha(m, area_minima, area_maxima)

    if paralaje:
        alto, ancho = imagen_bgr.shape[:2]
        centro_optico = (ancho / 2.0, alto / 2.0)
        for color, blob in blobs.items():
            if blob is not None:
                h = paralaje['altura_pelota'] if color == 'amarillo' else paralaje['altura_robot']
                blob.centro = corregir_paralaje(blob.centro, centro_optico, paralaje['altura_camara'], h)

    det = Deteccion(blobs=blobs)
    color_trasero = 'rojo' if color_frente == 'azul' else 'azul'
    frente, trasero = blobs.get(color_frente), blobs.get(color_trasero)
    if frente and trasero:
        # Centro del robot = punto medio de los dos circulos; rumbo = trasero -> delantero.
        det.robot_centro = ((frente.centro[0] + trasero.centro[0]) / 2, (frente.centro[1] + trasero.centro[1]) / 2)
        det.robot_rumbo = geometria.angulo_vector(frente.centro[0] - trasero.centro[0],
                                                  frente.centro[1] - trasero.centro[1])
        if blobs.get('amarillo'):
            pelota = blobs['amarillo'].centro
            # Tal como pide la E2: theta y d se miden desde el circulo TRASERO.
            det.theta = geometria.angulo_entre(trasero.centro, frente.centro, pelota)
            det.distancia = geometria.distancia(trasero.centro, pelota)
    return det


def dibujar(imagen_bgr, det, color_frente='azul'):
    """Devuelve una copia de la imagen con bounding boxes, vector del robot, segmento a la pelota y textos."""
    salida = imagen_bgr.copy()
    colores_dibujo = {'amarillo': (0, 255, 255), 'azul': (255, 0, 0), 'rojo': (0, 0, 255)}
    for nombre, blob in det.blobs.items():
        if blob is None:
            continue
        x, y, w, h = blob.caja
        cv2.rectangle(salida, (x, y), (x + w, y + h), (0, 255, 0), 2)
        cv2.circle(salida, (int(blob.centro[0]), int(blob.centro[1])), 3, colores_dibujo.get(nombre, (255, 255, 255)), -1)
        cv2.putText(salida, nombre, (x, max(12, y - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1, cv2.LINE_AA)

    color_trasero = 'rojo' if color_frente == 'azul' else 'azul'
    frente, trasero = det.blobs.get(color_frente), det.blobs.get(color_trasero)
    if frente and trasero:
        t = (int(trasero.centro[0]), int(trasero.centro[1]))
        f = (int(frente.centro[0]), int(frente.centro[1]))
        # Vector del robot prolongado (como la linea discontinua del diagrama de la E2).
        largo = 3.0
        punta = (int(t[0] + (f[0] - t[0]) * largo), int(t[1] + (f[1] - t[1]) * largo))
        cv2.arrowedLine(salida, t, punta, (255, 255, 255), 2, tipLength=0.15)
        if det.pelota:
            p = (int(det.pelota[0]), int(det.pelota[1]))
            cv2.line(salida, t, p, (0, 255, 0), 2)  # segmento circulo trasero -> pelota

    texto = 'theta: --   d: --'
    if det.theta is not None:
        texto = f'theta: {det.theta:+.1f} deg   d: {det.distancia:.0f} px'
    cv2.putText(salida, texto, (15, 35), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 4, cv2.LINE_AA)
    cv2.putText(salida, texto, (15, 35), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2, cv2.LINE_AA)
    return salida


def rumbo_en_grados(det):
    """Rumbo del robot en grados (solo para mostrar)."""
    return None if det.robot_rumbo is None else math.degrees(det.robot_rumbo)
