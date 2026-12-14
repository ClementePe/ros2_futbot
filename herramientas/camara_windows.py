"""Comparte la webcam cenital de WINDOWS con ROS 2 en WSL (alternativa a usbipd).

POR QUE: el kernel de WSL2 no trae los drivers de webcams USB (uvcvideo), asi que dentro de
Ubuntu no aparece /dev/video0 aunque se conecte la camara con usbipd. Este programa corre en
WINDOWS, lee la webcam y la sirve como video MJPEG por HTTP; /camara_cenital (en WSL) la abre
como si fuera una camara mas:

  1) En Windows (PowerShell), una sola vez:   py -m pip install opencv-python
  2) En Windows, cada vez:                    py camara_windows.py            (o --camara 1)
  3) En WSL:  ros2 launch futbot pc.launch.py camara:=http://localhost:8081/video
     (con la red de WSL en modo "mirrored"; en modo NAT, usar la IP de Windows en vez de
      localhost: la que muestra  ip route show default  en WSL)

Para comprobarla: abrir http://localhost:8081/video en el navegador de Windows.
Ctrl+C para cerrar.
"""
import argparse
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2

ultimo_jpeg = None
candado = threading.Lock()


def capturar(indice, ancho, alto, fps, calidad):
    global ultimo_jpeg
    cam = cv2.VideoCapture(indice, cv2.CAP_DSHOW)   # DirectShow: abre rapido en Windows
    cam.set(cv2.CAP_PROP_FRAME_WIDTH, ancho)
    cam.set(cv2.CAP_PROP_FRAME_HEIGHT, alto)
    cam.set(cv2.CAP_PROP_FPS, fps)
    if not cam.isOpened():
        print('No se pudo abrir la camara %d (probar --camara 1)' % indice)
        return
    print('Camara %d: %dx%d' % (indice, cam.get(cv2.CAP_PROP_FRAME_WIDTH), cam.get(cv2.CAP_PROP_FRAME_HEIGHT)))
    while True:
        ok, img = cam.read()
        if not ok:
            time.sleep(0.05)
            continue
        ok, jpeg = cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, calidad])
        if ok:
            with candado:
                ultimo_jpeg = jpeg.tobytes()


class Servidor(BaseHTTPRequestHandler):
    periodo = 1 / 15

    def do_GET(self):
        if self.path != '/video':
            self.send_error(404, 'Usar /video')
            return
        self.send_response(200)
        self.send_header('Content-Type', 'multipart/x-mixed-replace; boundary=frame')
        self.end_headers()
        try:
            while True:
                with candado:
                    jpeg = ultimo_jpeg
                if jpeg is not None:
                    self.wfile.write(b'--frame\r\nContent-Type: image/jpeg\r\nContent-Length: '
                                     + str(len(jpeg)).encode() + b'\r\n\r\n' + jpeg + b'\r\n')
                time.sleep(self.periodo)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def log_message(self, *args):
        pass


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--camara', type=int, default=0, help='indice de la webcam en Windows (0, 1...)')
    p.add_argument('--puerto', type=int, default=8081)
    p.add_argument('--ancho', type=int, default=1280)
    p.add_argument('--alto', type=int, default=720)
    p.add_argument('--fps', type=float, default=15)
    p.add_argument('--calidad', type=int, default=85, help='calidad JPEG (alta: la usa la percepcion)')
    a = p.parse_args()
    Servidor.periodo = 1 / a.fps
    threading.Thread(target=capturar, args=(a.camara, a.ancho, a.alto, a.fps, a.calidad), daemon=True).start()
    print('Sirviendo en http://localhost:%d/video  (Ctrl+C para salir)' % a.puerto)
    ThreadingHTTPServer(('0.0.0.0', a.puerto), Servidor).serve_forever()


if __name__ == '__main__':
    main()
