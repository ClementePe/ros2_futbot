"""Pruebas de geometria.py, cinematica.py y vision.py (no necesitan ROS ni Webots)."""
import math

import cv2
import numpy as np
import pytest

from futbot import geometria as g
from futbot import vision
from futbot.cinematica import HALF_DISTANCE_BETWEEN_WHEELS, WHEEL_RADIUS, twist_a_ruedas


# ------------------------------------------------------------------ geometria
def test_normalizar():
    assert g.normalizar_grados(190) == pytest.approx(-170)
    assert g.normalizar_grados(-190) == pytest.approx(170)


@pytest.mark.parametrize('objetivo, esperado', [
    ((200, 100), 0.0),     # al frente (robot mira a la derecha)
    ((100, 0), 90.0),      # arriba en la imagen = a la izquierda del robot
    ((100, 200), -90.0),   # abajo = a la derecha
    ((0, 100), -180.0),    # detras
])
def test_error_angular(objetivo, esperado):
    assert g.error_angular((100, 100), 0.0, objetivo) == pytest.approx(esperado)


def test_punto_detras():
    x, y = g.punto_detras((500, 300), (900, 300), 100)
    assert (x, y) == pytest.approx((400, 300))


# ------------------------------------------------------------------ cinematica
def test_cinematica_recto_y_giro():
    # Se calcula con las medidas del robot (cinematica.py) para no depender de un robot concreto.
    recto = 0.08 / WHEEL_RADIUS
    assert twist_a_ruedas(0.08, 0.0, 10) == pytest.approx((recto, recto))
    giro = 1.0 * HALF_DISTANCE_BETWEEN_WHEELS / WHEEL_RADIUS
    izq, der = twist_a_ruedas(0.0, 1.0, 10)
    assert izq == pytest.approx(-giro) and der == pytest.approx(giro)


def test_cinematica_saturacion_conserva_la_curva():
    izq, der = twist_a_ruedas(0.2, 2.0, 6.28)
    assert max(abs(izq), abs(der)) == pytest.approx(6.28)
    sin_limite = twist_a_ruedas(0.2, 2.0, 0)
    assert izq / der == pytest.approx(sin_limite[0] / sin_limite[1])


def test_paralaje_lleva_el_techo_del_robot_al_piso():
    # Camara a 1.2 m: algo a 0.15 m de altura se ve (1.2 / 1.05) veces mas lejos del centro de la imagen.
    visto = (640 + 550 * 1.2 / 1.05, 360 - 100 * 1.2 / 1.05)
    assert vision.corregir_paralaje(visto, (640, 360), 1.2, 0.15) == pytest.approx((1190, 260))
    assert vision.corregir_paralaje((900, 500), (640, 360), 1.2, 0.0) == (900, 500)  # en el piso no cambia


# ------------------------------------------------------------------ vision
def escena(robot_trasero, robot_delantero, pelota, arco_azul=False):
    """Imagen sintetica 1280x720 con los colores del simulador (BGR)."""
    img = np.full((720, 1280, 3), 200, np.uint8)
    if arco_azul:
        cv2.rectangle(img, (0, 250), (100, 470), (255, 0, 0), -1)
    cv2.circle(img, robot_trasero, 11, (0, 0, 255), -1)     # rojo = trasero
    cv2.circle(img, robot_delantero, 11, (255, 0, 0), -1)   # azul = delantero
    cv2.circle(img, pelota, 12, (0, 255, 255), -1)          # amarillo
    return img


def test_pelota_al_frente():
    det = vision.detectar(escena((300, 360), (330, 360), (700, 360)))
    assert det.theta == pytest.approx(0.0, abs=1.0)
    assert det.distancia == pytest.approx(400, abs=2)
    assert det.robot_centro == pytest.approx((315, 360), abs=1)


def test_pelota_a_la_izquierda_da_angulo_positivo():
    det = vision.detectar(escena((300, 360), (330, 360), (300, 100)))  # arriba en la imagen
    assert det.theta == pytest.approx(90.0, abs=1.5)


def test_pelota_detras_da_180():
    det = vision.detectar(escena((300, 360), (330, 360), (100, 360)))
    assert abs(det.theta) == pytest.approx(180.0, abs=1.5)


def test_rumbo_del_robot():
    det = vision.detectar(escena((300, 360), (300, 330), (700, 360)))  # robot mirando hacia arriba
    assert math.degrees(det.robot_rumbo) == pytest.approx(90.0, abs=1.5)


def test_ignora_el_arco_azul_por_area():
    img = escena((300, 360), (330, 360), (700, 360), arco_azul=True)
    det = vision.detectar(img)  # sin tapar columnas: basta el filtro de area maxima
    assert det.blobs['azul'].centro == pytest.approx((330, 360), abs=1)


def test_robot_dentro_del_arco_propio():
    # El robot dentro del arco azul: con ignorar_x_menor se perderia; con el filtro de area no.
    img = escena((40, 300), (70, 300), (700, 360), arco_azul=False)
    cv2.rectangle(img, (0, 330), (100, 470), (255, 0, 0), -1)  # arco sin tocar los circulos
    det = vision.detectar(img)
    assert det.robot_ok


def test_dibujar_no_falla():
    img = escena((300, 360), (330, 360), (700, 360))
    salida = vision.dibujar(img, vision.detectar(img))
    assert salida.shape == img.shape
