"""Controlador PID: usa la libreria `simple-pid` (exigida en la Entrega 3) si esta instalada.

Si no esta instalada, usa una implementacion minima con la MISMA formula, para que el
paquete no deje de funcionar. Instalacion recomendada en Ubuntu 24.04:
    pip3 install --user --break-system-packages simple-pid

Recordatorio de simple-pid:  salida = Kp*e + Ki*integral(e) + Kd*de/dt,  con  e = setpoint - entrada.
"""
import time

try:
    from simple_pid import PID as _PIDLibreria
    ORIGEN = 'simple-pid'
except ImportError:  # pragma: no cover - depende del entorno
    _PIDLibreria = None
    ORIGEN = 'interno'


class _PIDInterno:
    """Sustituto minimo de simple_pid.PID (misma formula, derivada sobre la medicion)."""

    def __init__(self, Kp, Ki, Kd, setpoint, output_limits, time_fn):
        self.Kp, self.Ki, self.Kd = Kp, Ki, Kd
        self.setpoint = setpoint
        self.output_limits = output_limits
        self.time_fn = time_fn
        self.reset()

    @staticmethod
    def _recortar(valor, limites):
        bajo, alto = limites
        if alto is not None and valor > alto:
            return alto
        if bajo is not None and valor < bajo:
            return bajo
        return valor

    def reset(self):
        self._integral = 0.0
        self._ultima_entrada = None
        self._ultimo_tiempo = None

    def __call__(self, entrada):
        ahora = self.time_fn()
        dt = 1e-3 if self._ultimo_tiempo is None else max(ahora - self._ultimo_tiempo, 1e-3)
        error = self.setpoint - entrada
        self._integral = self._recortar(self._integral + self.Ki * error * dt, self.output_limits)
        # Derivada sobre la medicion (como simple-pid): evita saltos al cambiar el setpoint.
        d_entrada = 0.0 if self._ultima_entrada is None else (entrada - self._ultima_entrada) / dt
        self._ultima_entrada, self._ultimo_tiempo = entrada, ahora
        return self._recortar(self.Kp * error + self._integral - self.Kd * d_entrada, self.output_limits)


def crear_pid(kp, ki, kd, limites, time_fn=time.monotonic):
    """Crea un PID con setpoint 0 y la salida limitada a `limites` = (min, max)."""
    if _PIDLibreria is not None:
        # sample_time=None: calcula en cada llamada (el ritmo lo marca el temporizador del nodo).
        return _PIDLibreria(kp, ki, kd, setpoint=0.0, sample_time=None,
                            output_limits=tuple(limites), time_fn=time_fn)
    return _PIDInterno(kp, ki, kd, 0.0, tuple(limites), time_fn)
