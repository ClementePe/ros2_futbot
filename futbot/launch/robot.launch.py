"""Lanzamiento en la Raspberry Pi 4 del robot: puente Wi-Fi con la Pico W + camara frontal.

Uso:
  ros2 launch futbot robot.launch.py                          # Camera Module 2 + Pico en ip_pico del YAML
  ros2 launch futbot robot.launch.py ip_pico:=192.168.4.1     # Pico en modo "ap" (red FutBot_1)
  ros2 launch futbot robot.launch.py camara:=usb              # camara USB en vez de la Camera Module 2
  ros2 launch futbot robot.launch.py camara:=no               # sin camara (solo motores)

camara:=csi (por defecto) usa camera_node del paquete camera_rpil_ros (compilado en ~/ros2_ws
con herramientas/compilar_camara_rpi.sh) con el nombre camara_frontal, asi que publica:
    /camara_frontal/image_raw              imagen sin comprimir (solo para usar DENTRO de la Raspberry)
    /camara_frontal/image_raw/compressed   JPEG: es lo que mira el PC por Wi-Fi (/visor)
camara:=usb usa camara_usb.py y publica el JPEG en ese mismo topic.

Los valores por defecto (IP de la Pico, parametros de la camara) salen de config/parametros.yaml.
Despues, desde el PC cualquier nodo que publique /cmd_vel, /patear o /rodillo mueve el robot:
pc.launch.py, ros2 run futbot teclado, ros2 topic pub...
"""
import os

import yaml
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration, PythonExpression
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def valor_yaml(ruta, nodo, parametro, defecto):
    """Lee un valor de parametros.yaml para usarlo como valor por defecto de un argumento."""
    try:
        with open(ruta) as f:
            return str(yaml.safe_load(f)[nodo]['ros__parameters'][parametro])
    except Exception:  # noqa: BLE001
        return defecto


def si_camara(tipo):
    return IfCondition(PythonExpression(["'", LaunchConfiguration('camara'), f"' == '{tipo}'"]))


def generate_launch_description():
    parametros = os.path.join(get_package_share_directory('futbot'), 'config', 'parametros.yaml')
    puente = Node(
        package='futbot', executable='puente_pico', output='screen',
        parameters=[parametros, {'ip_pico': ParameterValue(LaunchConfiguration('ip_pico'), value_type=str)}],
        respawn=True, respawn_delay=2.0,  # si se cae, vuelve a arrancar
    )
    # Camera Module 2 (imx219) por la cinta CSI: camera_rpil_ros (libcamera), como en FutBot2000B.
    camara_csi = Node(
        package='camera_rpil_ros', executable='camera_node', name='camara_frontal', output='screen',
        parameters=[parametros],
        respawn=True, respawn_delay=3.0,
        condition=si_camara('csi'),
    )
    # Camara USB (UVC): camara_usb.py
    camara_usb = Node(
        package='futbot', executable='camara_usb', name='camara_frontal', output='screen',
        parameters=[parametros],
        condition=si_camara('usb'),
    )
    return LaunchDescription([
        DeclareLaunchArgument('ip_pico', default_value=valor_yaml(parametros, 'puente_pico', 'ip_pico', '172.20.10.12'),
                              description='IP de la Pico W (192.168.4.1 si la Pico crea la red FutBot_1)'),
        DeclareLaunchArgument('camara', default_value='csi',
                              description='csi = Camera Module 2 (camera_rpil_ros) | usb = camara USB | no = sin camara'),
        puente, camara_csi, camara_usb,
    ])
