"""Prueba de punta a punta EN EL PC, sin hardware: el main.py y el hw.py REALES de la Pico
(fork del equipo) corren con 'machine' y 'network' falsos, y el lado de la Raspberry usa el
mismo codigo que /puente_pico (EnlacePico + cinematica) para hablarle por TCP.

    cd ros2_futbot/fork_equipo/probar_en_pc
    python3 -m pytest -q test_pico_wifi.py
"""
import importlib
import math
import os
import socket
import sys
import threading
import time
import types

AQUI = os.path.dirname(os.path.abspath(__file__))
PICO = os.path.join(os.path.dirname(AQUI), 'pico')
RAIZ = os.path.dirname(os.path.dirname(AQUI))
sys.path.insert(0, AQUI)                                   # machine.py y network.py falsos
sys.path.insert(1, PICO)                                   # hw.py del equipo
sys.path.insert(2, os.path.join(RAIZ, 'futbot'))           # paquete ROS (sin rclpy)

import machine  # noqa: E402  (falso)
import network  # noqa: E402  (falso)
from futbot.cinematica import RAD_S_A_RPM, rpm_a_duty, twist_a_ruedas  # noqa: E402
from futbot.enlace_pico import EnlacePico  # noqa: E402

IZQ_PWM, DER_PWM, IZQ_IN1, DER_IN2 = 9, 5, 4, 7            # pines de hw.py
ROD_PWM, KICK_PWM, STBY = 20, 15, 3


def puerto_libre():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    p = s.getsockname()[1]
    s.close()
    return p


def arrancar_pico(secretos=None, consola=None):
    """Ejecuta pico/main.py (el del fork) en un hilo, en un puerto libre. Devuelve el puerto.
    Si se pasa una lista en 'consola', ahi quedan las lineas que la Pico escribe con print."""
    machine.Pin.pines.clear()
    machine.PWM.pwms.clear()
    network.registro.clear()
    if secretos is None:
        sys.modules.pop('secretos', None)
    else:
        modulo = types.ModuleType('secretos')
        modulo.__dict__.update(secretos)
        sys.modules['secretos'] = modulo
    import hw
    importlib.reload(hw)
    puerto = puerto_libre()
    codigo = open(os.path.join(PICO, 'main.py')).read().replace('SERVER_PORT = 8080', 'SERVER_PORT = %d' % puerto)
    globales = {'__name__': '__main__'}
    if consola is not None:
        globales['print'] = lambda *a: consola.append(' '.join(str(x) for x in a))
    hilo = threading.Thread(target=exec, args=(compile(codigo, 'main.py', 'exec'), globales), daemon=True)
    hilo.start()
    for _ in range(50):                                     # esperar a que escuche
        try:
            socket.create_connection(('127.0.0.1', puerto), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.05)
    time.sleep(0.2)
    return puerto


def pwm(pin):
    return machine.PWM.pwms[pin].u16


def nivel(pin):
    return machine.Pin.pines[pin].value()


def esperar(cond, segundos=2.0):
    t = time.monotonic()
    while time.monotonic() - t < segundos:
        if cond():
            return True
        time.sleep(0.02)
    return False


def mandar(enlace, segundos, vl, vr, sol=0, rod=0, hz=20):
    for _ in range(int(segundos * hz)):
        enlace.enviar(vl, vr, sol, rod)
        time.sleep(1 / hz)


def test_hotspot_avanzar_patear_rodillo_y_watchdog():
    puerto = arrancar_pico({'MODO_RED': 'hotspot', 'HOTSPOT_SSID': 'iPhone', 'HOTSPOT_PASSWORD': 'x',
                            'IP_FIJA': ('172.20.10.12', '255.255.255.240', '172.20.10.1', '8.8.8.8')})
    assert ('connect', 'iPhone') in network.registro                       # se conecto a la zona Wi-Fi
    assert ('ifconfig', ('172.20.10.12', '255.255.255.240', '172.20.10.1', '8.8.8.8')) in network.registro
    assert nivel(STBY) == 1
    enlace = EnlacePico('127.0.0.1', puerto, log=lambda *a: None)
    assert enlace.conectar()

    # /cmd_vel v = 0,1 m/s -> mismas RPM en las dos ruedas -> mismo % (como /puente_pico)
    izq, der = twist_a_ruedas(0.10, 0.0, 120 / RAD_S_A_RPM, 0.0222, 0.0708)
    vl, vr = (rpm_a_duty(w * RAD_S_A_RPM, 120, 25, 60) for w in (izq, der))
    mandar(enlace, 0.3, vl, vr, 0, 80)
    esperado = int(round(vl)) * 65535 // 100
    assert esperar(lambda: pwm(IZQ_PWM) == esperado and pwm(DER_PWM) == esperado)
    assert nivel(IZQ_IN1) == 1 and nivel(DER_IN2) == 1                     # LEFT_SIGN=1, RIGHT_SIGN=-1
    assert pwm(ROD_PWM) == 80 * 65535 // 100                               # rodillo al 80 %

    # patada: sol 0 -> 1 (flanco), como hace /puente_pico con /patear
    enlace.enviar(vl, vr, 1, 80)
    assert esperar(lambda: pwm(KICK_PWM) == 65535, 0.07)                  # solenoide encendido...
    mandar(enlace, 0.3, vl, vr, 0, 80)
    assert pwm(KICK_PWM) == 0                                              # ...y apagado solo (KICK_MS)

    # watchdog: se deja de enviar -> a los 500 ms la Pico para todo
    time.sleep(0.8)
    assert pwm(IZQ_PWM) == 0 and pwm(DER_PWM) == 0 and pwm(ROD_PWM) == 0
    enlace.cerrar()


def test_conexion_muerta_se_libera_y_acepta_otra():
    """Cambio del fork: si la conexion queda 'colgada' (corte de Wi-Fi), a los 3 s la Pico la
    cierra y acepta una nueva. En el main.py original quedaria esperando para siempre."""
    puerto = arrancar_pico({'MODO_RED': 'hotspot', 'HOTSPOT_SSID': 'iPhone', 'HOTSPOT_PASSWORD': 'x'})
    colgada = socket.create_connection(('127.0.0.1', puerto))       # conecta y nunca manda nada
    colgada.sendall(b'10,10,0,0\n')
    time.sleep(0.2)
    nuevo = EnlacePico('127.0.0.1', puerto, log=lambda *a: None)
    assert nuevo.conectar()                                         # queda en la cola (listen(1))
    t0 = time.monotonic()
    while time.monotonic() - t0 < 5:
        nuevo.enviar(30, 30)
        if pwm(IZQ_PWM) == 30 * 65535 // 100:
            break
        time.sleep(0.05)
    assert pwm(IZQ_PWM) == 30 * 65535 // 100, 'la Pico no atendio la conexion nueva'
    assert time.monotonic() - t0 < 4.5
    colgada.close()
    nuevo.cerrar(parar=True)


def test_sin_secretos_funciona_como_antes_red_futbot_1():
    """Sin secretos.py el fork se comporta como el main.py original (crea la red FutBot_1)."""
    puerto = arrancar_pico(None)
    assert not any(r[0] == 'connect' for r in network.registro)
    assert any(r[0] == 'config' and r[1].get('ssid') == 'FutBot_1' for r in network.registro)
    enlace = EnlacePico('127.0.0.1', puerto, log=lambda *a: None)
    assert enlace.conectar()
    mandar(enlace, 0.3, 35, 35)                                     # tecla W del WASD
    assert esperar(lambda: pwm(IZQ_PWM) == 35 * 65535 // 100)
    enlace.cerrar(parar=True)
    assert esperar(lambda: pwm(IZQ_PWM) == 0)


def test_mostrar_ordenes_en_la_consola_de_thonny():
    """Con MOSTRAR_ORDENES = True la Pico escribe lo que recibe (incluido el valor final de una
    rampa), las patadas y el watchdog. Sin esa opcion no escribe nada por cada orden."""
    consola = []
    puerto = arrancar_pico({'MODO_RED': 'hotspot', 'HOTSPOT_SSID': 'iPhone', 'HOTSPOT_PASSWORD': 'x',
                            'MOSTRAR_ORDENES': True}, consola)
    enlace = EnlacePico('127.0.0.1', puerto, log=lambda *a: None)
    assert enlace.conectar()
    for d in (6, 12, 18, 24, 30, 31):                               # rampa como /puente_pico
        mandar(enlace, 0.05, d, d)
    mandar(enlace, 0.6, 31, 31)
    enlace.enviar(31, 31, 1, 0)
    mandar(enlace, 0.5, 31, 31, 0, 80)
    time.sleep(0.8)                                                 # dejar de enviar -> watchdog
    assert any('<- vl=31 vr=31 sol=0 rod=0' in l for l in consola), consola
    assert any('<- PATADA' in l for l in consola), consola
    assert any('<- vl=31 vr=31 sol=0 rod=80' in l for l in consola), consola
    assert any('Watchdog' in l for l in consola), consola
    assert sum(l.startswith('<- vl=') for l in consola) <= 8, consola   # pocas lineas, no 20 por segundo
    enlace.cerrar(parar=True)

    consola2 = []
    puerto = arrancar_pico({'MODO_RED': 'hotspot', 'HOTSPOT_SSID': 'iPhone', 'HOTSPOT_PASSWORD': 'x'}, consola2)
    enlace = EnlacePico('127.0.0.1', puerto, log=lambda *a: None)
    assert enlace.conectar()
    mandar(enlace, 0.5, 31, 31)
    assert not any(l.startswith('<-') for l in consola2), consola2
    enlace.cerrar(parar=True)
