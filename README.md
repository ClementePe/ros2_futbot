# ros2_futbot — Futbot 2000 real con ROS 2 Jazzy

Migración de la simulación de Webots (`entrega_futbol_webots`) al robot real.
El esquema está en **diagrama_robot_real.png**.

**Estado (diciembre 2026):** la cadena PC → Raspberry Pi 4 → Pico W funciona por Wi-Fi con ROS 2
(zona Wi-Fi del iPhone). Falta solo instalar la **cámara cenital**; su software está listo.

**Para los estudiantes del ramo:** el robot (Raspberry Pi 4 y Pico W) se entrega con su sistema instalado.
Cada estudiante instala ROS 2 Jazzy por su cuenta y luego el sistema del Futbot en su PC con
`bash instalar_pc.sh` (no instala ROS). **Guia_Estudiantes_Instalar_y_Usar.pdf** explica esa instalación,
cómo conectarse al robot, qué hace cada nodo, dónde está su código y un primer nodo propio.

```
PC (WSL)                         Wi-Fi zona del iPhone · ROS 2         Raspberry Pi 4 (FutBot2000B)          Pico W
/camara_cenital -> /percepcion -> /controlador --/cmd_vel-->  /puente_pico  --TCP "vl,vr,sol,rod"-->  main.py + hw.py (equipo)
/visor <-- /camara_frontal/image_raw/compressed --  /camara_frontal (camera_rpil_ros, Camera Module 2)
/teclado, demo_cmd, ros2 topic pub ...              /patear, /rodillo -> sol, rod
```

| Carpeta / archivo | Dónde va | Qué es |
|---|---|---|
| `futbot/` | `~/futbot_ws/src/futbot` en el PC **y** en la Raspberry Pi 4 | Paquete ROS 2: los nodos de la simulación + `puente_pico` (Wi-Fi a la Pico, cinemática m/s → % PWM) + `teclado` |
| `fork_equipo/` | Fork de `SimplifyRepo_FutbolTito` y la Pico W | `pico/main.py` con modo "hotspot" (la Pico entra a la zona Wi-Fi) y la opción `MOSTRAR_ORDENES`; `hw.py` sin cambios. `CAMBIOS.md` explica qué y por qué; `cambios.patch` y `cambios2_mostrar_ordenes.patch` para `git am` |
| `instalar_pc.sh` | PC (Ubuntu 24.04 con ROS 2 Jazzy ya instalado, en WSL o directo) | Comprueba ROS, instala las librerías del paquete, compila `futbot`, ejecuta las pruebas, configura `ROS_DOMAIN_ID` y revisa la red de WSL |
| `instalar_rpi.sh` | Raspberry Pi 4 (Ubuntu Server 24.04 + ROS 2 Jazzy) | Dependencias, compila `futbot`, `~/.bashrc`, nombre `FutBot2000B.local` (avahi), revisa cámara y Pico |
| `herramientas/` | — | `compilar_camara_rpi.sh` (camera_rpil_ros con los parches de libcamera 0.8), `prueba_pico_wifi.py`, `calibrar_velocidad.py`, `camara_windows.py`, `ver_hsv.py`, `agregar_wifi_rpi.sh` (otra red Wi-Fi en la Raspberry), `marcador_robot.png` (marcador del techo) |

Orden recomendado:

1. Pico W: fork + `secretos.py` (zona Wi-Fi del iPhone, IP 172.20.10.12) y `pico/test.py` del equipo.
2. Raspberry Pi 4: `bash instalar_rpi.sh` (y `compilar_camara_rpi.sh` en la Pi 1), luego `python3 herramientas/prueba_pico_wifi.py`.
3. Raspberry Pi 4: `ros2 launch futbot robot.launch.py`.
4. PC: `bash instalar_pc.sh`, luego `ros2 run futbot teclado` y `ros2 run futbot visor`.
5. Raspberry: `python3 herramientas/calibrar_velocidad.py`; PC: visión, cancha y rutinas.

Pruebas sin hardware: `cd futbot && python3 -m pytest test -q` (33) y
`cd fork_equipo/probar_en_pc && python3 -m pytest -q` (4).

Entrar a la Raspberry: `ssh futbot@FutBot2000B.local` (el nombre funciona aunque cambie la IP).
Otra red Wi-Fi (WPA2 personal, 2,4 GHz, sin portal ni aislamiento entre equipos): Pico: `secretos.py`;
Raspberry: `herramientas/agregar_wifi_rpi.sh`; puente: `ip_pico` en `futbot/config/parametros.yaml`.
