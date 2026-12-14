import os
from glob import glob

from setuptools import find_packages, setup

package_name = 'futbot'

setup(
    name=package_name,
    version='1.1.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/launch', glob('launch/*.launch.py')),
        ('share/' + package_name + '/config', glob('config/*.yaml')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='TODO',
    maintainer_email='todo@todo.com',
    description='Futbot 2000 real: camaras, percepcion HSV, rutinas con PID y puente USB con la Raspberry Pi Pico.',
    license='Apache-2.0',
    extras_require={'test': ['pytest']},
    entry_points={
        'console_scripts': [
            # nombre del ejecutable (ros2 run futbot <nombre>) = modulo:funcion
            # --- PC junto a la cancha ---
            'camara_usb = futbot.camara_usb:main',       # tambien en la Raspberry (camara frontal)
            'percepcion = futbot.percepcion:main',
            'controlador = futbot.controlador:main',
            'visor = futbot.visor:main',
            'demo_cmd = futbot.demo_cmd:main',
            'teclado = futbot.teclado:main',
            # --- Raspberry Pi 4 del robot ---
            'puente_pico = futbot.puente_pico:main',
        ],
    },
)
