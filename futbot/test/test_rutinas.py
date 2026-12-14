"""Pruebas de las rutinas (E3 y E4) con una simulacion cinematica simple, sin ROS ni Webots.

El "simulador" mueve un robot diferencial en pixeles de la camara cenital:
  x += v*cos(rumbo)*dt,  y -= v*sin(rumbo)*dt  (la imagen tiene y hacia abajo),  rumbo += w*dt
y modela el contacto: si el robot alcanza la pelota, la empuja.
"""
import math

import pytest

from futbot import geometria as g
from futbot.rutinas import Config, Planificador

PX_POR_METRO = 1 / 0.0018  # escala aproximada de la camara cenital del simulador
RADIO_CONTACTO = 45 + 12    # "radio" del robot + radio de la pelota (px)
DT = 0.05                  # 20 Hz, como el nodo


def simular(rutina, pose, pelota, segundos=60.0, config=None, parar_en_fin=True, ocultar=0.0):
    """ocultar: con el robot a menos de estos px, la camara cenital no ve la pelota (la tapa el robot)."""
    reloj = [0.0]
    plan = Planificador(rutina, config or Config(), time_fn=lambda: reloj[0])
    x, y, rumbo = pose
    bx, by = pelota
    registro = {'min_dist': math.inf, 'fases': [plan.fase], 'v': []}
    for _ in range(int(segundos / DT)):
        visible = math.hypot(bx - x, by - y) >= ocultar
        s = plan.paso((x, y, rumbo), (bx, by) if visible else None)
        registro['v'].append(s.v)
        if s.fase != registro['fases'][-1]:
            registro['fases'].append(s.fase)
        x += s.v * PX_POR_METRO * math.cos(rumbo) * DT
        y -= s.v * PX_POR_METRO * math.sin(rumbo) * DT
        rumbo += s.w * DT
        d = math.hypot(bx - x, by - y)
        registro['min_dist'] = min(registro['min_dist'], d)
        # Contacto. El frente del robot es plano: si la pelota esta delante, sale empujada en la
        # direccion del rumbo (conservando su desplazamiento lateral); si esta a un lado, radialmente.
        fx, fy = math.cos(rumbo), -math.sin(rumbo)
        adelante = (bx - x) * fx + (by - y) * fy
        lateral = -(bx - x) * fy + (by - y) * fx
        if 0 < adelante < RADIO_CONTACTO and abs(lateral) < 30:
            bx = x + fx * RADIO_CONTACTO - fy * lateral
            by = y + fy * RADIO_CONTACTO + fx * lateral
        elif d < RADIO_CONTACTO:
            bx = x + (bx - x) / d * RADIO_CONTACTO
            by = y + (by - y) / d * RADIO_CONTACTO
        reloj[0] += DT
        if parar_en_fin and s.fase == 'FIN':
            break
    return (x, y, rumbo), (bx, by), registro


def test_orientar():
    pose, pelota, reg = simular('orientar', (300, 360, math.radians(90)), (600, 500))
    assert reg['fases'][-1] == 'FIN'
    assert abs(g.error_angular(pose[:2], pose[2], pelota)) < 4.0


def test_orientar_y_avanzar_sin_tocar_la_pelota():
    pose, pelota, reg = simular('orientar_y_avanzar', (300, 360, math.radians(120)), (800, 420))
    assert reg['fases'] == ['ORIENTAR', 'ACERCAR', 'FIN']          # fases separadas, en orden
    assert reg['min_dist'] > RADIO_CONTACTO                         # nunca toca la pelota
    assert g.distancia(pose[:2], pelota) == pytest.approx(85, abs=12)  # se detiene cerca
    v_moviendo = [v for v in reg['v'] if v > 0]
    assert v_moviendo[-1] < 0.02                                    # frenado progresivo, no brusco


def test_ir_al_centro():
    pose, _, reg = simular('ir_al_centro', (200, 150, 0.0), (1000, 600))
    assert reg['fases'][-1] == 'FIN'
    assert g.distancia(pose[:2], (640, 360)) < 15


def test_empujar_recto_lleva_la_pelota_al_final():
    _, pelota, reg = simular('empujar_recto', (300, 360, math.radians(10)), (420, 360))
    assert reg['fases'][-1] == 'FIN'
    assert pelota[0] > 1100


@pytest.mark.parametrize('rutina', ['empujar_al_arco', 'golpear_al_arco'])
def test_pelota_al_arco_enemigo(rutina):
    _, pelota, reg = simular(rutina, (300, 550, math.radians(45)), (600, 250), segundos=120)
    assert g.distancia(pelota, (1215, 360)) < 70, reg['fases']


def test_ir_al_arco_propio():
    pose, _, reg = simular('ir_al_arco_propio', (500, 300, 0.0), (900, 400))
    assert reg['fases'][-1] == 'FIN'
    assert g.distancia(pose[:2], (70, 360)) < 15
    # termina mirando hacia la cancha
    assert abs(g.error_angular(pose[:2], pose[2], (640, 360))) < 5


def test_defender_se_interpone():
    pose, pelota, _ = simular('defender', (600, 600, 0.0), (700, 200), segundos=30, parar_en_fin=False)
    destino = g.punto_intermedio((70, 360), pelota, 0.3)
    assert g.distancia(pose[:2], destino) < 25


def test_golpe_final_recto():
    # En el tramo final del golpe el robot no gira: le pega a la pelota de frente.
    reloj = [0.0]
    plan = Planificador('golpear_al_arco', Config(), time_fn=lambda: reloj[0])
    plan._cambiar_fase('GOLPE')
    plan._memoria['pelota0'] = (700, 380)
    s = plan.paso((620, 360, 0.0), (700, 380))   # pelota a 82 px, 14 grados a la derecha
    assert s.fase == 'GOLPE' and s.v > 0 and s.w == 0.0


def test_golpear_tira_si_la_pelota_ya_va_al_arco():
    # Robot 15 grados fuera de la recta pelota-arco: un golpe desde ahi igual va al arco,
    # asi que no se va a acomodar al punto de tiro: apunta y golpea.
    pelota = (700, 360)
    pose = (700 - 200 * math.cos(math.radians(15)), 360 + 200 * math.sin(math.radians(15)), 0.0)
    _, _, reg = simular('golpear_al_arco', pose, pelota, segundos=10, parar_en_fin=False)
    assert reg['fases'][:3] == ['PREPARAR', 'ALINEAR', 'GOLPE'], reg['fases']


def test_golpear_aunque_el_robot_tape_la_pelota():
    # Cerca de la pelota la camara cenital no la ve: debe seguir hacia la ultima posicion y pegarle.
    _, pelota, reg = simular('golpear_al_arco', (300, 550, math.radians(45)), (600, 250), segundos=120,
                             ocultar=90)
    assert g.distancia(pelota, (1215, 360)) < 70, reg['fases']

