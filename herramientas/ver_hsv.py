#!/usr/bin/env python3
"""Clic sobre la imagen de la camara -> valores HSV y un rango sugerido para parametros.yaml.

Sirve para calibrar /percepcion con la luz REAL del laboratorio.
No usa ROS: abre directamente la camara (cerrar antes pc.launch.py si usa la misma camara;
con camara_windows.py no hace falta, el video HTTP admite varios clientes).

    python3 ver_hsv.py                                   # http://localhost:8081/video (camara_windows.py)
    python3 ver_hsv.py --fuente 0                        # webcam 0 (Ubuntu nativo / Raspberry)
    python3 ver_hsv.py --fuente foto.png                 # una captura guardada

Clic izquierdo: muestra H, S, V del punto (promedio de 7x7 px) y el rango sugerido.
Teclas: q = salir · espacio = congelar / seguir la imagen.
OpenCV usa H de 0 a 180 (no 0-360) y S, V de 0 a 255, igual que parametros.yaml.
"""
import argparse

import cv2
import numpy as np


def rango_sugerido(h, s, v, margen_h=8):
    """Rango HSV alrededor de un color medido (lo que se copia en parametros.yaml)."""
    bajo = [max(0, int(h) - margen_h), max(50, int(s) - 70), max(50, int(v) - 70)]
    alto = [min(180, int(h) + margen_h), 255, 255]
    return bajo, alto


def main():
    a = argparse.ArgumentParser()
    a.add_argument('--fuente', default='http://localhost:8081/video')
    a.add_argument('--escala', type=float, default=0.75, help='tamano de la ventana')
    args = a.parse_args()

    fuente = int(args.fuente) if args.fuente.isdigit() else args.fuente
    es_foto = isinstance(fuente, str) and fuente.lower().endswith(('.png', '.jpg', '.jpeg'))
    cam = None if es_foto else cv2.VideoCapture(fuente)
    img = cv2.imread(fuente) if es_foto else None
    estado = {'img': img, 'congelada': es_foto, 'marca': None}

    def clic(evento, x, y, flags, _):
        if evento != cv2.EVENT_LBUTTONDOWN or estado['img'] is None:
            return
        x, y = int(x / args.escala), int(y / args.escala)
        hsv = cv2.cvtColor(estado['img'], cv2.COLOR_BGR2HSV)
        zona = hsv[max(0, y - 3):y + 4, max(0, x - 3):x + 4].reshape(-1, 3)
        h, s, v = np.median(zona, axis=0)
        bajo, alto = rango_sugerido(h, s, v)
        print(f'({x:4d},{y:4d})  H={h:5.1f}  S={s:5.1f}  V={v:5.1f}   ->  bajo: {bajo}   alto: {alto}')
        if h < 10 or h > 170:
            print('      (rojo: ocupa los dos extremos de H; usar hsv_rojo_* y hsv_rojo_extra_*)')
        if s < 80:
            print('      (saturacion baja: color "lavado" o blanco, dificil de separar del fondo)')
        estado['marca'] = (x, y)

    cv2.namedWindow('ver_hsv')
    cv2.setMouseCallback('ver_hsv', clic)
    print(__doc__.split('Clic izquierdo')[0].strip().split('\n')[0])
    print('Clic sobre: circulo AZUL, circulo ROJO y PELOTA. q para salir.')
    while True:
        if not estado['congelada'] and cam is not None:
            ok, frame = cam.read()
            if ok:
                estado['img'] = frame
        if estado['img'] is not None:
            vista = estado['img'].copy()
            if estado['marca']:
                cv2.circle(vista, estado['marca'], 6, (255, 255, 255), 2)
            vista = cv2.resize(vista, None, fx=args.escala, fy=args.escala)
            cv2.imshow('ver_hsv', vista)
        tecla = cv2.waitKey(30) & 0xFF
        if tecla == ord('q'):
            break
        if tecla == ord(' ') and not es_foto:
            estado['congelada'] = not estado['congelada']
    if cam is not None:
        cam.release()
    cv2.destroyAllWindows()


if __name__ == '__main__':
    main()
