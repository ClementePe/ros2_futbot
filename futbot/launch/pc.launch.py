"""Lanzamiento en el PC junto a la cancha: camara cenital + percepcion + controlador (+ visor).

Uso:
  ros2 launch futbot pc.launch.py                                  # todo, robot quieto (rutina detenido)
  ros2 launch futbot pc.launch.py rutina:=ninguna ventana:=true    # calibracion: sin controlador
  ros2 launch futbot pc.launch.py rutina:=orientar
  ros2 launch futbot pc.launch.py demo:=true                       # sin vision: avanza/retrocede/gira

Argumentos:
  rutina   rutina del controlador (futbot/rutinas.py). 'ninguna' = no lanzar el controlador
  demo     true = lanzar demo_cmd (movimiento a ciegas) en vez del controlador
  ventana  true = ventana OpenCV con la deteccion de la camara cenital
  visor    true = ventana con la camara frontal del robot (llega por Wi-Fi)
  camara   webcam del techo: "0", "1", "/dev/video0" o una URL (http://localhost:8081/video).
           Por defecto, el 'dispositivo' de camara_cenital en config/parametros.yaml

En la Raspberry Pi 4 del robot debe estar corriendo robot.launch.py (mismo ROS_DOMAIN_ID y red).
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


def generate_launch_description():
    parametros = os.path.join(get_package_share_directory('futbot'), 'config', 'parametros.yaml')
    rutina = LaunchConfiguration('rutina')
    demo = LaunchConfiguration('demo')

    camara_cenital = Node(
        package='futbot', executable='camara_usb', name='camara_cenital', output='screen',
        # ParameterValue(..., str): sin esto, "0" llegaria como numero y el nodo lo rechazaria.
        parameters=[parametros, {'dispositivo': ParameterValue(LaunchConfiguration('camara'), value_type=str)}],
    )
    percepcion = Node(
        package='futbot', executable='percepcion', output='screen',
        parameters=[parametros, {'mostrar_ventana': PythonExpression(["'", LaunchConfiguration('ventana'), "' == 'true'"])}],
    )
    controlador = Node(
        package='futbot', executable='controlador', output='screen',
        parameters=[parametros, {'rutina': rutina}],
        condition=IfCondition(PythonExpression(["'", rutina, "' != 'ninguna' and '", demo, "' != 'true'"])),
    )
    demo_cmd = Node(
        package='futbot', executable='demo_cmd', output='screen', parameters=[parametros],
        condition=IfCondition(demo),
    )
    visor = Node(
        package='futbot', executable='visor', output='screen', parameters=[parametros],
        condition=IfCondition(LaunchConfiguration('visor')),
    )
    return LaunchDescription([
        DeclareLaunchArgument('rutina', default_value='detenido', description="Rutina del controlador ('ninguna' = sin controlador)"),
        DeclareLaunchArgument('demo', default_value='false', description='Movimiento a ciegas en vez del controlador'),
        DeclareLaunchArgument('ventana', default_value='false', description='Ventana OpenCV de la percepcion'),
        DeclareLaunchArgument('visor', default_value='true', description='Ventana con la camara frontal del robot'),
        DeclareLaunchArgument('camara', default_value=valor_yaml(parametros, 'camara_cenital', 'dispositivo', '0'),
                              description='Webcam del techo: "0", "1", "/dev/video0" o URL http://...'),
        camara_cenital, percepcion, controlador, demo_cmd, visor,
    ])
