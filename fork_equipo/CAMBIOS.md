# Fork de SimplifyRepo_FutbolTito para ROS 2

Base: `github.com/azamoram21-rgb/SimplifyRepo_FutbolTito`, commit `204cb72` ("divison wasd").

## ¿Hay que modificar el repositorio?

| Para… | ¿Cambio? | Qué |
|---|---|---|
| Mover el robot desde ROS 2 por Wi-Fi **con la Pico en la zona Wi-Fi del iPhone** (donde ya está la Raspberry FutBot2000B) | **Sí, solo `pico/main.py`** | Modo `hotspot`: la Pico se conecta a la red existente en vez de crear FutBot_1 |
| Lo mismo, pero con todos (Raspberry y PC) conectados a la red FutBot_1 de la Pico | No | Funciona con el `main.py` original (ip_pico = 192.168.4.1), pero la cámara y ROS pasarían por la Pico y el PC queda sin internet |
| La cinemática del robot (m/s y rad/s → ruedas) | **No** | La hace `/puente_pico` en la Raspberry: convierte `/cmd_vel` en `vl,vr` (% de PWM) |
| `hw.py` (pines, signos, rodillo, pateador) | **No** | Se usa tal cual |
| Protocolo `vl,vr,sol,rod` | **No** | El mismo del control WASD |

## Cambios de este fork (`cambios.patch`)

1. `pico/main.py`
   - `MODO_RED = "hotspot"` (en `secretos.py`): `start_hotspot()` se conecta a la red, fija la IP
     (opcional, p. ej. 172.20.10.12), desactiva el ahorro de energía del Wi-Fi y muestra la IP.
     Sin `secretos.py` sigue en modo `"ap"` (FutBot_1), igual que antes.
   - Si no llega ningún mensaje en 3 s, cierra esa conexión y acepta otra. Con el `main.py`
     original, una conexión "colgada" (corte de Wi-Fi) deja a la Pico esperando para siempre.
   - `accept()` con tiempo límite de 1 s: en modo hotspot revisa si se perdió la red y reconecta.
   - El protocolo, el watchdog de 500 ms y las llamadas a `hw.py` no cambian.
2. `pico/secretos_ejemplo.py`: plantilla. Copiar como `secretos.py` con el nombre y la clave
   de la zona Wi-Fi (no se sube a git: está en `.gitignore`).
3. `wasd/client.py`: la IP del robot se puede cambiar con la variable `FUTBOT_IP`
   (para usar el WASD con la Pico en la zona Wi-Fi).

## Cómo crear el fork

```
# en GitHub: Fork de azamoram21-rgb/SimplifyRepo_FutbolTito, y luego:
git clone https://github.com/<tu-usuario>/SimplifyRepo_FutbolTito.git
cd SimplifyRepo_FutbolTito
git am /ruta/a/ros2_futbot/fork_equipo/cambios.patch     # aplica el commit con los cambios
git push
```

(O copiar a mano los archivos de esta carpeta: son los mismos.)

## Segundo cambio (opcional): ver las órdenes en Thonny

`cambios2_mostrar_ordenes.patch` agrega la opción `MOSTRAR_ORDENES` (en `secretos.py`). Con
`MOSTRAR_ORDENES = True`, la consola de Thonny muestra lo que llega desde la Raspberry
(`<- vl=31 vr=31 sol=0 rod=0`, como mucho ~3 líneas por segundo), las patadas (`<- PATADA`) y
cuándo actúa el watchdog. Por defecto está en `False` y el comportamiento no cambia.

```
cd SimplifyRepo_FutbolTito
git am /ruta/a/ros2_futbot/fork_equipo/cambios2_mostrar_ordenes.patch
git push
```

## Observación (no es necesario cambiarla)

`hw.py` usa **GP20** dos veces: para `led_verde` y para el PWM del rodillo (`dr_pwm`). Como el
PWM se configura después, el rodillo debería funcionar y el LED verde no. Si el rodillo falla,
es lo primero que hay que revisar (en otra versión del equipo, el LED verde está en GP22).

## Probar sin hardware

```
cd probar_en_pc && python3 -m pytest -q test_pico_wifi.py
```
Son 4 pruebas. Corren el `main.py` y el `hw.py` reales con `machine` y `network` falsos y les hablan por TCP
igual que `/puente_pico`.
