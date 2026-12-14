"""Conexion TCP con la Pico W (sin ROS): la usan /puente_pico y las herramientas de prueba.

Es la version "robusta" de RobotLink (wasd/client.py del equipo): mismo protocolo, pero
no bloquea, detecta si la Pico corto la conexion y se reconecta solo.
"""
import socket
import time

from futbot import protocolo


class EnlacePico:

    def __init__(self, ip, puerto=protocolo.PUERTO, timeout_conexion=1.0, log=print):
        self.ip = ip
        self.puerto = int(puerto)
        self.timeout_conexion = timeout_conexion
        self.log = log
        self.sock = None
        self.t_ultimo_intento = None
        self.conexiones = 0

    @property
    def conectado(self):
        return self.sock is not None

    def conectar(self):
        """Intenta conectarse (espera como mucho timeout_conexion s). Devuelve True si quedo conectado."""
        self.cerrar()
        self.t_ultimo_intento = time.monotonic()
        try:
            s = socket.create_connection((self.ip, self.puerto), timeout=self.timeout_conexion)
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)   # mandar cada linea al tiro
            s.setblocking(False)
            self.sock = s
            self.conexiones += 1
            self.log(f'Conectado a la Pico en {self.ip}:{self.puerto}')
            return True
        except OSError as e:
            self.log(f'No se pudo conectar a la Pico en {self.ip}:{self.puerto} ({e})')
            return False

    def conectar_si_toca(self, cada_s=2.0):
        """Reintenta la conexion, pero como mucho una vez cada 'cada_s' segundos."""
        if self.conectado:
            return True
        if self.t_ultimo_intento is not None and time.monotonic() - self.t_ultimo_intento < cada_s:
            return False
        return self.conectar()

    def enviar(self, vl, vr, sol=0, rod=0):
        """Envia una linea. Devuelve False (y cierra) si la conexion se perdio."""
        if self.sock is None:
            return False
        # La Pico nunca escribe: si recv devuelve b'' es que cerro la conexion.
        try:
            if self.sock.recv(64) == b'':
                self.log('La Pico cerro la conexion')
                self.cerrar()
                return False
        except (BlockingIOError, InterruptedError):
            pass
        except OSError as e:
            self.log(f'Se perdio la conexion con la Pico ({e})')
            self.cerrar()
            return False
        try:
            self.sock.sendall(protocolo.linea(vl, vr, sol, rod).encode())
            return True
        except (BlockingIOError, InterruptedError):
            return True      # buffer lleno un instante: se descarta esta linea, va otra en 50 ms
        except OSError as e:
            self.log(f'Error enviando a la Pico ({e})')
            self.cerrar()
            return False

    def cerrar(self, parar=False):
        if self.sock is None:
            return
        if parar:
            try:
                self.sock.sendall(protocolo.linea(0, 0, 0, 0).encode())
            except OSError:
                pass
        try:
            self.sock.close()
        except OSError:
            pass
        self.sock = None
