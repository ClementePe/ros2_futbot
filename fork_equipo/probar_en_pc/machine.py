"""Modulo 'machine' FALSO para probar el codigo de la Pico en el PC (NO copiar a la Pico).

Imita lo minimo de MicroPython: Pin (value, on/off/toggle, irq) y PWM (freq, duty_u16), y
agrega a 'time' ticks_ms / ticks_diff / ticks_add / sleep_ms con el reloj real.
"""
import time as _time

if not hasattr(_time, 'ticks_ms'):
    _time.ticks_ms = lambda: int(_time.monotonic() * 1000)
    _time.ticks_diff = lambda a, b: a - b
    _time.ticks_add = lambda a, b: a + b
    _time.sleep_ms = lambda ms: _time.sleep(ms / 1000)


class Pin:
    OUT = 1
    IN = 0
    PULL_UP = 1
    IRQ_RISING = 1
    pines = {}

    def __init__(self, numero, modo=None, pull=None):
        self.numero = numero
        self.v = 0
        Pin.pines[numero] = self

    def value(self, v=None):
        if v is None:
            return self.v
        self.v = 1 if v else 0

    def on(self):
        self.v = 1

    def off(self):
        self.v = 0

    def toggle(self):
        self.v = 1 - self.v

    def irq(self, trigger=None, handler=None):
        pass


class PWM:
    pwms = {}

    def __init__(self, pin):
        self.pin = pin
        self.u16 = 0
        self.f = 0
        PWM.pwms[pin.numero] = self

    def freq(self, f):
        self.f = f

    def duty_u16(self, v):
        if not isinstance(v, int):
            raise TypeError('duty_u16 necesita un entero (como en MicroPython)')
        self.u16 = v
