"""Pruebas del protocolo con la Pico W y de la cinematica del robot real (sin ROS ni hardware).

    cd ~/futbot_ws/src/futbot && python3 -m pytest test -q
"""
import socket
import threading

from futbot import protocolo
from futbot.cinematica import RAD_S_A_RPM, rampa, rpm_a_duty, twist_a_ruedas
from futbot.enlace_pico import EnlacePico


def test_linea_igual_que_el_wasd():
    # wasd/client.py: f"{int(vl)},{int(vr)},{int(sol)},{int(rod)}\n"
    assert protocolo.linea(35, 35, 0, 0) == '35,35,0,0\n'
    assert protocolo.linea(-25, 25, 1, 80) == '-25,25,1,80\n'
    assert protocolo.linea(10.6, -10.6, True, 79.6) == '11,-11,1,80\n'
    assert protocolo.linea(250, -250, 0, 300) == '100,-100,0,100\n'      # recortado a +-100


def test_interpretar_como_la_pico():
    assert protocolo.interpretar(b'35,-35,1,80') == (35, -35, 1, 80)
    assert protocolo.interpretar(b'35,-35,1') is None
    assert protocolo.interpretar(b'a,b,c,d') is None
    assert protocolo.interpretar(protocolo.linea(-12, 40, 0, 0).encode()) == (-12, 40, 0, 0)


def test_rpm_a_duty_recta_y_tope():
    assert rpm_a_duty(0, 120, 25, 60) == 0
    assert rpm_a_duty(1, 120, 25, 60) == 0                    # zona muerta
    assert rpm_a_duty(120, 120, 25, 60) == 60
    assert rpm_a_duty(-120, 120, 25, 60) == -60
    assert rpm_a_duty(500, 120, 25, 60) == 60                 # nunca pasa de duty_max
    assert rpm_a_duty(60, 120, 25, 60) == 42.5                # a medio camino de la recta


def test_rampa_como_el_wasd():
    assert rampa(0, 35, 6) == 6
    assert rampa(30, 35, 6) == 35
    assert rampa(30, 0, 6) == 0                               # frenar es inmediato
    assert rampa(10, -20, 6) == 4


def test_cmd_vel_a_duty():
    """Avanzar: las dos ruedas iguales; girar a la izquierda: derecha adelante, izquierda atras."""
    r, L, rpm_max = 0.0222, 0.0708, 120.0
    izq, der = twist_a_ruedas(0.1, 0.0, rpm_max / RAD_S_A_RPM, r, L)
    di, dd = (rpm_a_duty(w * RAD_S_A_RPM, rpm_max, 25, 60) for w in (izq, der))
    assert di == dd and 25 < di < 60                           # 0,1 m/s = 43 RPM -> ~37 %
    izq, der = twist_a_ruedas(0.0, 1.5, rpm_max / RAD_S_A_RPM, r, L)
    di, dd = (rpm_a_duty(w * RAD_S_A_RPM, rpm_max, 25, 60) for w in (izq, der))
    assert di < 0 < dd and abs(di) == abs(dd)
    # muy rapido: se satura sin deformar la curva
    izq, der = twist_a_ruedas(0.5, 2.0, rpm_max / RAD_S_A_RPM, r, L)
    assert max(abs(izq), abs(der)) * RAD_S_A_RPM <= rpm_max + 1e-9


def test_enlace_tcp_con_una_pico_falsa():
    """EnlacePico manda lineas validas y detecta cuando la Pico cierra la conexion."""
    servidor = socket.socket()
    servidor.bind(('127.0.0.1', 0))
    servidor.listen(1)
    puerto = servidor.getsockname()[1]
    recibido = []

    def pico():
        conn, _ = servidor.accept()
        datos = b''
        while datos.count(b'\n') < 3:
            datos += conn.recv(256)
        recibido.extend(datos.split(b'\n')[:3])
        conn.close()                                           # la Pico "se apaga"

    hilo = threading.Thread(target=pico, daemon=True)
    hilo.start()
    enlace = EnlacePico('127.0.0.1', puerto, log=lambda *a: None)
    assert enlace.conectar()
    for _ in range(3):
        assert enlace.enviar(30, -30, 0, 80)
    hilo.join(2)
    assert [protocolo.interpretar(x) for x in recibido] == [(30, -30, 0, 80)] * 3
    for _ in range(20):                                        # tarde o temprano nota el cierre
        if not enlace.enviar(0, 0):
            break
        threading.Event().wait(0.05)
    assert not enlace.conectado
    servidor.close()
