# futbot (paquete ROS 2, ament_python)

Nodos del Futbot 2000 real. Se instala igual en el PC y en la Raspberry Pi 4
(`~/futbot_ws/src/futbot`); cada equipo lanza solo los suyos.

| Nodo | Equipo | Entradas | Salidas |
|---|---|---|---|
| `/camara_cenital` (camara_usb) | PC | webcam del techo | `/camara_cenital/image_raw` |
| `/percepcion` | PC | `/camara_cenital/image_raw` | `/percepcion/robot`, `/pelota`, `/angulo`, `/distancia`, `/imagen_depurada` |
| `/controlador` | PC | `/percepcion/robot`, `/percepcion/pelota` | `/cmd_vel`, `/controlador/estado` |
| `/visor` | PC | `/camara_frontal/image_raw/compressed` | ventana |
| `/teclado`, `/demo_cmd` | PC | teclado / nada | `/cmd_vel` (`/patear`, `/rodillo`) |
| `/puente_pico` | Raspberry | `/cmd_vel`, `/patear`, `/rodillo` | TCP a la Pico W (`vl,vr,sol,rod`); `/ruedas/duty` |
| `/camara_frontal` (camera_rpil_ros o camara_usb) | Raspberry | Camera Module 2 (o cámara USB) | `/camara_frontal/image_raw`, `/camara_frontal/image_raw/compressed` |

```
ros2 launch futbot robot.launch.py                              # en la Raspberry Pi 4
ros2 launch futbot pc.launch.py rutina:=ninguna ventana:=true   # en el PC
ros2 run futbot teclado                                         # en el PC, otra terminal
```

Todos los ajustes están en `config/parametros.yaml` (con `--symlink-install` no hace
falta recompilar tras editarlo). La lógica pura (`vision.py`, `geometria.py`,
`rutinas.py`, `cinematica.py`, `protocolo.py`, `enlace_pico.py`) no depende de ROS y se prueba con
`python3 -m pytest test -q`.
