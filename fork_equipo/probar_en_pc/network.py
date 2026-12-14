"""Modulo 'network' FALSO (MicroPython) para probar main.py en el PC (NO copiar a la Pico)."""
STA_IF = 0
AP_IF = 1
registro = []


class WLAN:
    def __init__(self, interfaz):
        self.interfaz = interfaz
        self._activa = False
        self._conectada = False
        self._ip = '192.168.4.1' if interfaz == AP_IF else '172.20.10.7'

    def config(self, **kw):
        registro.append(('config', kw))

    def active(self, valor=None):
        if valor is None:
            return self._activa
        self._activa = valor

    def connect(self, ssid, clave):
        registro.append(('connect', ssid))
        self._conectada = True

    def isconnected(self):
        return self._conectada

    def ifconfig(self, cfg=None):
        if cfg:
            self._ip = cfg[0]
            registro.append(('ifconfig', cfg))
        return (self._ip, '255.255.255.240', '172.20.10.1', '8.8.8.8')


def country(c=None):
    registro.append(('country', c))


def hostname(h=None):
    registro.append(('hostname', h))
