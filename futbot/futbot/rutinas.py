"""Rutinas de movimiento de las Entregas 3 y 4 (logica pura: sin ROS ni Webots).

QUE ES: un "planificador" que, en cada paso, recibe la pose del robot y la posicion de la
pelota (en pixeles de la camara cenital) y devuelve la velocidad a aplicar (v, w).
Cada rutina es una MAQUINA DE ESTADOS: una secuencia de fases (p. ej. ORIENTAR -> ACERCAR -> FIN).

POR QUE SIN ROS: asi se prueban con una simulacion simple (test/test_rutinas.py) y el nodo
ROS (controlador.py) queda como un adaptador fino.

CONTROL (Entrega 3, libreria simple-pid):
  - PID de orientacion: entrada = error angular (grados)  -> salida w (rad/s).
  - PID de avance:      entrada = error de distancia (px) -> salida v (m/s), limitada a [0, v_max].
  La detencion es progresiva porque la velocidad la da el PID: cerca del objetivo el error es
  pequeno y v tiende a 0. Solo cuando el robot YA esta practicamente detenido se da la fase por
  terminada (la "rutina de seguridad" que el enunciado permite). No hay "if d < X: v = 0".

CONVENCION: angulos en grados, positivo = objetivo a la izquierda del robot (ver geometria.py).
"""
import math
import time
from dataclasses import dataclass, fields
from typing import Optional, Tuple

from futbot import geometria as g
from futbot.pid import crear_pid

Punto = Tuple[float, float]
Pose = Tuple[float, float, float]  # (x px, y px, rumbo rad)

RUTINAS = (
    'detenido',            # no se mueve
    'orientar',            # E3/E4: girar hasta apuntar a la pelota
    'avanzar',             # E3: avanzar en linea recta hacia la pelota y frenar sin tocarla
    'orientar_y_avanzar',  # E3: primero orientar, luego avanzar (fases separadas)
    'aproximar',           # E4: acercarse a la pelota sin tocarla (con correccion de rumbo)
    'ir_al_centro',        # E4: ir al centro de la cancha
    'empujar_recto',       # E4: empujar la pelota en linea recta hasta el final de la cancha
    'empujar_al_arco',     # E4: colocarse detras de la pelota y empujarla al arco enemigo
    'golpear_al_arco',     # E4: tomar carrera y golpear la pelota hacia el arco enemigo (con tolerancia)
    'ir_al_arco_propio',   # E4 bonus: meterse en el arco propio
    'defender',            # E4 bonus: interponerse entre la pelota y el arco propio
)


@dataclass
class Config:
    """Todos los ajustes del controlador. El nodo ROS los expone como parametros con el mismo nombre."""
    # PID de orientacion (grados -> rad/s)
    kp_ang: float = 0.05
    ki_ang: float = 0.0
    kd_ang: float = 0.003
    w_max: float = 2.5
    # PID de avance (px -> m/s)
    kp_lin: float = 0.0012
    ki_lin: float = 0.0
    kd_lin: float = 0.0
    v_max: float = 0.15
    # Tolerancias para dar una fase por terminada
    tol_ang: float = 4.0          # grados
    w_quieto: float = 0.25        # rad/s: "practicamente sin girar"
    tol_dist: float = 8.0         # px
    v_quieto: float = 0.012       # m/s: "practicamente detenido"
    angulo_realinear: float = 35.0  # grados: con mas error que esto, primero se gira en el sitio
    # Distancias (px, medidas desde el CENTRO del robot)
    distancia_parada: float = 85.0       # frente a la pelota sin tocarla (E3, aproximar)
    distancia_preparacion: float = 110.0  # detras de la pelota antes de empujar
    distancia_golpe: float = 220.0       # detras de la pelota antes de golpear (carrera)
    tol_preparacion: float = 15.0
    # Empuje y golpe
    v_empuje: float = 0.12
    v_golpe: float = 0.35
    duracion_golpe: float = 3.0          # s maximo en la carrera hacia la pelota
    distancia_golpe_recto: float = 100.0  # px: mas cerca de la pelota que esto, el golpe va recto
    # Tolerancias de golpear_al_arco: se tira si la pelota saldria hacia el arco, sin buscar el tiro perfecto
    semiancho_arco: float = 90.0         # px: se tira si la recta robot->pelota cruza el arco a menos de esto del centro
    distancia_min_tiro: float = 60.0     # px: distancia minima robot-pelota para tirar desde donde esta
    tol_preparacion_golpe: float = 40.0  # px: llegar asi de cerca del punto de tiro basta
    tiempo_max_preparar: float = 6.0     # s: si no llega, tira igual desde donde este
    tol_apuntar: float = 8.0             # grados: suficiente para mirar a la pelota antes de golpear
    tiempo_max_apuntar: float = 1.5      # s: si oscila, golpea igual
    tiempo_pelota_oculta: float = 2.0    # s: si la camara deja de ver la pelota, usar la ultima posicion
    tiempo_frenar: float = 0.6           # s de pausa despues de cada golpe
    desplazamiento_golpe: float = 60.0   # px que debe moverse la pelota para dar el golpe por hecho
    radio_gol: float = 70.0              # px: pelota a esta distancia del arco = objetivo cumplido
    # Cancha (px en la imagen cenital 1280x720 del simulador, medidos sobre una captura real;
    # en el laboratorio se recalibran con /percepcion/pelota)
    centro: Tuple[float, float] = (640.0, 360.0)        # saque inicial de la pelota
    arco_enemigo: Tuple[float, float] = (1215.0, 360.0)  # arco morado (derecha)
    arco_propio: Tuple[float, float] = (70.0, 360.0)     # arco azul (izquierda)
    limite_x: Tuple[float, float] = (30.0, 1250.0)      # borde verde interior de la cancha
    limite_y: Tuple[float, float] = (70.0, 652.0)
    fraccion_defensa: float = 0.3        # donde se coloca el defensor: 0 = arco, 1 = pelota
    tol_defensa: float = 20.0

    @classmethod
    def nombres(cls):
        return [f.name for f in fields(cls)]


@dataclass
class Salida:
    v: float = 0.0
    w: float = 0.0
    fase: str = ''


class Planificador:
    """Ejecuta UNA rutina. Llamar a paso() periodicamente (p. ej. 20 veces por segundo)."""

    def __init__(self, rutina, config=None, time_fn=time.monotonic):
        if rutina not in RUTINAS:
            raise ValueError(f'Rutina desconocida: {rutina}. Opciones: {", ".join(RUTINAS)}')
        self.rutina = rutina
        self.c = config or Config()
        self.time_fn = time_fn
        c = self.c
        self.pid_ang = crear_pid(c.kp_ang, c.ki_ang, c.kd_ang, (-c.w_max, c.w_max), time_fn)
        self.pid_lin = crear_pid(c.kp_lin, c.ki_lin, c.kd_lin, (0.0, c.v_max), time_fn)
        self.eventos = []          # mensajes para el log (el nodo los vacia)
        self.fase = None
        self.submodo = None
        self._memoria = {}         # datos que una fase guarda al empezar (rumbo fijo, posicion inicial...)
        self._ultima_pelota = None  # (pelota, instante): para seguir cuando el robot la tapa
        self._cambiar_fase(self._fase_inicial())

    # ------------------------------------------------------------------ utilidades
    def _fase_inicial(self):
        return {
            'detenido': 'FIN', 'avanzar': 'ACERCAR', 'defender': 'DEFENDER',
            'empujar_al_arco': 'PREPARAR', 'golpear_al_arco': 'PREPARAR',
        }.get(self.rutina, 'ORIENTAR')

    def _cambiar_fase(self, nueva):
        """Pasa a otra fase: reinicia los PID para que no arrastren historia de la fase anterior."""
        if nueva != self.fase:
            self.fase = nueva
            self.submodo = None
            self.pid_ang.reset()
            self.pid_lin.reset()
            self._memoria = {'t0': self.time_fn()}
            self.eventos.append(f'[{self.rutina}] fase -> {nueva}')

    def _submodo(self, nombre):
        """Dentro de una fase, cambiar de 'girar' a 'avanzar' tambien reinicia los PID."""
        if nombre != self.submodo:
            self.submodo = nombre
            self.pid_ang.reset()
            self.pid_lin.reset()

    def _tiempo_en_fase(self):
        return self.time_fn() - self._memoria['t0']

    # ------------------------------------------------------------------ primitivas
    def _girar_hacia(self, pose, objetivo):
        """PID de orientacion: gira en el sitio. Devuelve (v, w, terminado)."""
        error = g.error_angular(pose[:2], pose[2], objetivo)
        w = self.pid_ang(-error)  # e = 0 - (-error) = error  ->  w = Kp * error
        return 0.0, w, abs(error) < self.c.tol_ang and abs(w) < self.c.w_quieto

    def _ir_hacia(self, pose, objetivo, distancia_objetivo, corregir_rumbo=True):
        """PID de avance (y de rumbo si corregir_rumbo). Devuelve (v, w, terminado)."""
        c = self.c
        d = g.distancia(pose[:2], objetivo)
        error_ang = g.error_angular(pose[:2], pose[2], objetivo)
        if corregir_rumbo and abs(error_ang) > c.angulo_realinear and d > 2 * c.tol_dist:
            self._submodo('girar')   # demasiado desviado: primero girar en el sitio
            v, w, _ = self._girar_hacia(pose, objetivo)
            return v, w, False
        self._submodo('avanzar')
        v = self.pid_lin(distancia_objetivo - d)  # e = d - d_obj  ->  v = Kp * (d - d_obj), en [0, v_max]
        # Muy cerca del objetivo el angulo es inestable (vector casi nulo): se deja de corregir.
        w = self.pid_ang(-error_ang) if corregir_rumbo and d > 2 * c.tol_dist else 0.0
        terminado = abs(d - distancia_objetivo) < c.tol_dist and v < c.v_quieto
        return v, w, terminado

    def _mantener_rumbo(self, pose, rumbo_rad, v):
        """Avanza a velocidad v manteniendo un rumbo fijo (PID de orientacion sobre el rumbo)."""
        error = g.normalizar_grados(math.degrees(rumbo_rad - pose[2]))
        return v, self.pid_ang(-error)

    def _fuera_de_cancha(self, p, margen=0.0):
        c = self.c
        return not (c.limite_x[0] + margen <= p[0] <= c.limite_x[1] - margen
                    and c.limite_y[0] + margen <= p[1] <= c.limite_y[1] - margen)

    # ------------------------------------------------------------------ paso principal
    def paso(self, pose: Optional[Pose], pelota: Optional[Punto]) -> Salida:
        if pose is None:
            return Salida(0.0, 0.0, 'SIN_ROBOT')
        metodo = getattr(self, '_r_' + self.rutina)
        v, w = metodo(pose, pelota)
        return Salida(float(v), float(w), self.fase)

    # ------------------------------------------------------------------ rutinas
    def _r_detenido(self, pose, pelota):
        return 0.0, 0.0

    def _r_orientar(self, pose, pelota):
        if pelota is None:
            return 0.0, 0.0
        v, w, ok = self._girar_hacia(pose, pelota)
        if self.fase == 'ORIENTAR' and ok:
            self._cambiar_fase('FIN')
        if self.fase == 'FIN':
            # Si la pelota se mueve y deja de estar al frente, se vuelve a orientar.
            if abs(g.error_angular(pose[:2], pose[2], pelota)) > 3 * self.c.tol_ang:
                self._cambiar_fase('ORIENTAR')
            return 0.0, 0.0
        return v, w

    def _secuencia_orientar_acercar(self, pose, pelota, corregir):
        if pelota is None:
            return 0.0, 0.0
        if self.fase == 'ORIENTAR':
            v, w, ok = self._girar_hacia(pose, pelota)
            if ok:
                self._cambiar_fase('ACERCAR')
            return v, w
        if self.fase == 'ACERCAR':
            v, w, ok = self._ir_hacia(pose, pelota, self.c.distancia_parada, corregir)
            if ok:
                self._cambiar_fase('FIN')
            return v, w
        return 0.0, 0.0

    def _r_avanzar(self, pose, pelota):
        # E3: se asume el robot ya colocado frente a la pelota; avanza recto sin corregir el rumbo.
        return self._secuencia_orientar_acercar(pose, pelota, corregir=False)

    def _r_orientar_y_avanzar(self, pose, pelota):
        # E3: dos fases independientes; durante el avance NO se corrige la orientacion.
        return self._secuencia_orientar_acercar(pose, pelota, corregir=False)

    def _r_aproximar(self, pose, pelota):
        # E4: igual, pero corrigiendo el rumbo durante el avance (mas robusto desde cualquier posicion).
        return self._secuencia_orientar_acercar(pose, pelota, corregir=True)

    def _ir_a_punto_fijo(self, pose, punto, orientar_al_final=None):
        if self.fase == 'ORIENTAR':
            v, w, ok = self._girar_hacia(pose, punto)
            if ok or g.distancia(pose[:2], punto) < self.c.tol_dist:
                self._cambiar_fase('IR')
            return v, w
        if self.fase == 'IR':
            v, w, ok = self._ir_hacia(pose, punto, 0.0, corregir_rumbo=True)
            if ok:
                self._cambiar_fase('ORIENTAR_FINAL' if orientar_al_final else 'FIN')
            return v, w
        if self.fase == 'ORIENTAR_FINAL':
            v, w, ok = self._girar_hacia(pose, orientar_al_final)
            if ok:
                self._cambiar_fase('FIN')
            return v, w
        return 0.0, 0.0

    def _r_ir_al_centro(self, pose, pelota):
        return self._ir_a_punto_fijo(pose, self.c.centro)

    def _r_ir_al_arco_propio(self, pose, pelota):
        # Bonus: entrar al arco propio y quedar mirando hacia la cancha.
        return self._ir_a_punto_fijo(pose, self.c.arco_propio, orientar_al_final=self.c.centro)

    def _r_empujar_recto(self, pose, pelota):
        if self.fase == 'ORIENTAR':
            if pelota is None:
                return 0.0, 0.0
            v, w, ok = self._girar_hacia(pose, pelota)
            if ok:
                self._cambiar_fase('EMPUJAR')
                self._memoria['rumbo'] = pose[2]  # el rumbo con el que empieza el empuje se mantiene fijo
            return v, w
        if self.fase == 'EMPUJAR':
            termina = self._fuera_de_cancha(pose[:2], margen=45.0) or (
                pelota is not None and self._fuera_de_cancha(pelota, margen=20.0))
            if termina:
                self._cambiar_fase('FIN')
                return 0.0, 0.0
            return self._mantener_rumbo(pose, self._memoria['rumbo'], self.c.v_empuje)
        return 0.0, 0.0

    def _r_empujar_al_arco(self, pose, pelota):
        return self._hacia_el_arco(pose, pelota, golpe=False)

    def _r_golpear_al_arco(self, pose, pelota):
        return self._hacia_el_arco(pose, pelota, golpe=True)

    def _tiro_al_arco(self, pose, pelota):
        """True si, golpeando la pelota desde donde esta el robot, saldria hacia el arco enemigo.

        Se prolonga la recta robot -> pelota hasta la linea del arco y se mira si la cruza dentro
        del arco (a menos de semiancho_arco del centro). No importa si el otro robot esta en medio.
        """
        c = self.c
        arco = c.arco_enemigo
        dx, dy = pelota[0] - pose[0], pelota[1] - pose[1]
        d = math.hypot(dx, dy)
        if not (c.distancia_min_tiro <= d <= 1.5 * c.distancia_golpe):
            return False
        if dx * (arco[0] - pelota[0]) <= 0:      # el robot no esta "detras" de la pelota
            return False
        y_cruce = pose[1] + dy * (arco[0] - pose[0]) / dx
        return abs(y_cruce - arco[1]) <= c.semiancho_arco

    def _pelota_o_memoria(self, pelota):
        """Si la camara cenital deja de ver la pelota (el robot alto la tapa al acercarse), se usa
        la ultima posicion vista durante tiempo_pelota_oculta s. Sin esto el robot se detenia justo
        antes de pegarle."""
        ahora = self.time_fn()
        if pelota is not None:
            self._ultima_pelota = (pelota, ahora)
            return pelota
        if self._ultima_pelota and ahora - self._ultima_pelota[1] < self.c.tiempo_pelota_oculta:
            return self._ultima_pelota[0]
        return None

    def _hacia_el_arco(self, pose, pelota, golpe):
        """PREPARAR (ponerse detras de la pelota) -> ALINEAR -> EMPUJAR o GOLPE -> FIN.

        golpear_al_arco tiene tolerancia: pasa a ALINEAR apenas un golpe desde donde esta mandaria
        la pelota al arco, o al llegar cerca del punto de tiro, o tras tiempo_max_preparar; y apunta
        con tolerancia tol_apuntar o tras tiempo_max_apuntar.
        """
        c = self.c
        pelota = self._pelota_o_memoria(pelota)
        if pelota is None:
            if self._ultima_pelota and g.distancia(pose[:2], self._ultima_pelota[0]) < 120:
                return -0.05, 0.0   # la tapa el propio robot: retroceder despacio para volver a verla
            return 0.0, 0.0
        arco = c.arco_enemigo
        if g.distancia(pelota, arco) < c.radio_gol:
            self._cambiar_fase('FIN')
        if self.fase == 'FIN':
            return 0.0, 0.0

        separacion = c.distancia_golpe if golpe else c.distancia_preparacion
        if self.fase == 'PREPARAR':
            if golpe and self._tiro_al_arco(pose, pelota):
                self._cambiar_fase('ALINEAR')        # desde aqui ya sale hacia el arco: no acomodarse mas
            else:
                destino = g.punto_detras(pelota, arco, separacion)
                v, w, ok = self._ir_hacia(pose, destino, 0.0, corregir_rumbo=True)
                tol = c.tol_preparacion_golpe if golpe else c.tol_preparacion
                llego = ok or g.distancia(pose[:2], destino) < tol
                if llego or (golpe and self._tiempo_en_fase() > c.tiempo_max_preparar):
                    self._cambiar_fase('ALINEAR')
                return v, w

        if self.fase == 'ALINEAR':
            v, w, ok = self._girar_hacia(pose, pelota)
            if golpe:
                error = abs(g.error_angular(pose[:2], pose[2], pelota))
                ok = ok or error < c.tol_apuntar or self._tiempo_en_fase() > c.tiempo_max_apuntar
            if ok:
                self._cambiar_fase('GOLPE' if golpe else 'EMPUJAR')
                self._memoria['pelota0'] = pelota
            return v, w

        # Alineacion robot-pelota-arco: angulo entre (robot -> pelota) y (pelota -> arco).
        desvio = abs(g.normalizar_grados(math.degrees(
            g.angulo_vector(pelota[0] - pose[0], pelota[1] - pose[1])
            - g.angulo_vector(arco[0] - pelota[0], arco[1] - pelota[1]))))

        if self.fase == 'EMPUJAR':
            if desvio > c.angulo_realinear or g.distancia(pose[:2], pelota) > 1.6 * c.distancia_preparacion:
                self._cambiar_fase('PREPARAR')  # se perdio la pelota o el empuje se desvio: recolocarse
                return 0.0, 0.0
            error = g.error_angular(pose[:2], pose[2], pelota)
            return c.v_empuje, self.pid_ang(-error)

        if self.fase == 'GOLPE':
            se_movio = g.distancia(pelota, self._memoria['pelota0']) > c.desplazamiento_golpe
            if se_movio or self._tiempo_en_fase() > c.duracion_golpe:
                self._cambiar_fase('FRENAR')
                return 0.0, 0.0
            error = g.error_angular(pose[:2], pose[2], pelota)
            # Cerca de la pelota el angulo hacia ella cambia muy rapido: corregir ahi hace que el robot
            # se tuerza y le pegue con el borde. En el tramo final se va recto para pegarle de frente.
            if g.distancia(pose[:2], pelota) < c.distancia_golpe_recto:
                return c.v_golpe, 0.0
            return c.v_golpe, self.pid_ang(-error)

        if self.fase == 'FRENAR':
            if self._tiempo_en_fase() > c.tiempo_frenar:
                # Si la pelota no llego al arco, se vuelve a intentar.
                self._cambiar_fase('PREPARAR')
            return 0.0, 0.0
        return 0.0, 0.0

    def _r_defender(self, pose, pelota):
        # Bonus: mantenerse en el segmento arco propio -> pelota, mirando a la pelota.
        c = self.c
        if pelota is None:
            return 0.0, 0.0
        destino = g.punto_intermedio(c.arco_propio, pelota, c.fraccion_defensa)
        if g.distancia(pose[:2], destino) > c.tol_defensa:
            v, w, _ = self._ir_hacia(pose, destino, 0.0, corregir_rumbo=True)
            return v, w
        self._submodo('mirar')
        v, w, _ = self._girar_hacia(pose, pelota)
        return v, w


def config_desde_dict(valores):
    """Crea una Config a partir de un diccionario (p. ej. parametros ROS); convierte listas en tuplas."""
    c = Config()
    for nombre in Config.nombres():
        if nombre in valores and valores[nombre] is not None:
            actual = getattr(c, nombre)
            nuevo = valores[nombre]
            setattr(c, nombre, tuple(float(x) for x in nuevo) if isinstance(actual, tuple) else float(nuevo))
    return c

