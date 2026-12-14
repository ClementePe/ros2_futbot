"""Cinematica del robot diferencial Futbot 2000 (la usa /puente_pico).

QUE ES: una funcion "pura": entran numeros, salen numeros. No depende de ROS,
por eso se puede reutilizar y probar sola. Es EXACTAMENTE la misma de la simulacion.

PARA QUE SE NECESITA: ROS habla en "velocidad del robot" (Twist: cuanto avanzo
y cuanto giro), pero los motores solo entienden "velocidad de cada rueda".
Este archivo es el traductor entre ambos idiomas. En el robot real, ademas, /puente_pico
pasa las RPM a % de PWM (rpm_a_duty), que es lo que entiende el codigo de la Pico.

FORMULA (robot diferencial: dos ruedas motrices en el mismo eje):
    w_izq = (v - w * L/2) / r
    w_der = (v + w * L/2) / r
  v   = velocidad lineal hacia delante (m/s)
  w   = velocidad de giro (rad/s), positiva = gira a la izquierda
  L/2 = media distancia entre ruedas (m)
  r   = radio de la rueda (m)
"""
import math

# Medidas del Futbot 2000 (CAD "Futbot 2000.step", las mismas que se usaron en la simulacion):
WHEEL_RADIUS = 0.0222                 # m: radio de las ruedas N20 anchas (44.4 mm de diametro)
HALF_DISTANCE_BETWEEN_WHEELS = 0.0708  # m: centros de las ruedas en y = -0.0708 / +0.0708


def twist_a_ruedas(v, w, velocidad_maxima, radio=WHEEL_RADIUS, semi_distancia=HALF_DISTANCE_BETWEEN_WHEELS):
    """Convierte (v, w) del robot en velocidad angular de cada rueda (rad/s).

    Parametros:
      v                -> Twist.linear.x  (m/s)
      w                -> Twist.angular.z (rad/s)
      velocidad_maxima -> tope de la rueda en rad/s (rpm_max convertido)
      radio, semi_distancia -> medidas del robot (por defecto, las del simulador)
    Devuelve:
      (izquierda, derecha) en rad/s
    """
    # 1) Formula del robot diferencial: para girar a la izquierda (w > 0)
    #    la rueda derecha va mas rapido que la izquierda.
    izquierda = (v - w * semi_distancia) / radio
    derecha = (v + w * semi_distancia) / radio

    # 2) Saturacion proporcional. Si una rueda supera el maximo del motor,
    #    el motor no llegaria (la Pico la recortaria), y el robot
    #    cambiaria de trayectoria. En vez de eso escalamos LAS DOS ruedas con
    #    el mismo factor: el robot va mas lento pero mantiene la curva pedida.
    mayor = max(abs(izquierda), abs(derecha))
    if velocidad_maxima > 0 and mayor > velocidad_maxima:
        escala = velocidad_maxima / mayor
        izquierda, derecha = izquierda * escala, derecha * escala
    return izquierda, derecha


# ---------------------------------------------------------------------------------------
# Robot real: la Pico recibe % de PWM (vl, vr), no velocidades. /puente_pico convierte:
#   (v, w) --twist_a_ruedas--> rad/s de cada rueda --*60/2pi--> RPM --rpm_a_duty--> % PWM
RAD_S_A_RPM = 60.0 / (2.0 * math.pi)


def rpm_a_duty(rpm, rpm_max, duty_min, duty_max, zona_muerta=2.0):
    """RPM pedidas -> % de PWM con una recta medida en la calibracion (lazo abierto).

        |duty| = duty_min + (duty_max - duty_min) * |rpm| / rpm_max

      duty_min  % con el que la rueda apenas empieza a girar (zona muerta de los N20)
      duty_max  % con el que la rueda llega a rpm_max (tambien es el tope: nunca se pasa)
    Con |rpm| < zona_muerta devuelve 0 (rueda detenida).
    """
    if abs(rpm) < zona_muerta or rpm_max <= 0:
        return 0.0
    fraccion = min(abs(rpm), rpm_max) / rpm_max
    duty = duty_min + (duty_max - duty_min) * fraccion
    return duty if rpm > 0 else -duty


def rampa(actual, objetivo, paso):
    """Igual que ramp() de wasd/main_no_camera.py: acerca 'actual' a 'objetivo' de a 'paso'.
    Frenar (objetivo 0) es inmediato."""
    if objetivo == 0:
        return 0.0
    if objetivo > actual:
        return min(objetivo, actual + paso)
    return max(objetivo, actual - paso)
