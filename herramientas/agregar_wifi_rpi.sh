#!/usr/bin/env bash
# =============================================================================
#  Agrega una red Wi-Fi a la Raspberry Pi 4 (Ubuntu Server 24.04, netplan)
#  SIN borrar las que ya conoce (la zona Wi-Fi del iPhone sigue guardada).
#
#  Uso (en la Raspberry, por SSH, ANTES de cambiarse de red):
#      bash ~/ros2_futbot/herramientas/agregar_wifi_rpi.sh "Nombre de la red" "clave"
#      bash ~/ros2_futbot/herramientas/agregar_wifi_rpi.sh "Nombre de la red"      # pide la clave
#      bash ~/ros2_futbot/herramientas/agregar_wifi_rpi.sh --lista                 # redes guardadas
#
#  Que hace:
#    - Escribe /etc/netplan/60-futbot-wifi.yaml (archivo propio; el original 50-cloud-init.yaml
#      no se toca, porque cloud-init puede regenerarlo). Netplan suma las redes de los dos archivos.
#    - Comprueba la configuracion (netplan generate) y muestra las redes que quedaron guardadas.
#    - NO cambia de red en el momento: la nueva se usa cuando la Raspberry no encuentre la actual
#      (o al reiniciar cerca de la red nueva). Para aplicarla ya: sudo netplan apply.
#
#  Requisitos de la red nueva:
#    WPA2 personal (nombre + clave; NO redes con usuario y contrasena como eduroam o la red UC),
#    2,4 GHz si la Pico tambien va a usarla, sin portal de inicio de sesion y sin aislamiento
#    entre equipos.
# =============================================================================
set -e
ARCH=/etc/netplan/60-futbot-wifi.yaml
IFACE=$(ls /sys/class/net 2>/dev/null | grep -m1 '^wl' || true)
IFACE=${IFACE:-wlan0}

listar() {
    echo "Redes Wi-Fi guardadas para $IFACE:"
    sudo python3 - "$IFACE" <<'EOF'
import glob, sys, yaml
iface = sys.argv[1]
for arch in sorted(glob.glob('/etc/netplan/*.yaml')):
    try:
        datos = yaml.safe_load(open(arch)) or {}
    except Exception as e:
        print('  (no se pudo leer %s: %s)' % (arch, e)); continue
    aps = (((datos.get('network') or {}).get('wifis') or {}).get(iface) or {}).get('access-points') or {}
    for ssid in aps:
        print('  - "%s"   (%s)' % (ssid, arch))
EOF
}

if [ "$1" = "--lista" ]; then listar; exit 0; fi

SSID="$1"
CLAVE="$2"
if [ -z "$SSID" ]; then
    echo "Uso: bash agregar_wifi_rpi.sh \"Nombre de la red\" \"clave\"   (o --lista)"
    exit 1
fi
if [ -z "$CLAVE" ]; then
    read -r -s -p "Clave de \"$SSID\" (no se ve al escribir): " CLAVE; echo
fi
if [ ${#CLAVE} -lt 8 ]; then
    echo "La clave de una red WPA2 tiene al menos 8 caracteres. Revisa la clave."
    exit 1
fi

sudo SSID="$SSID" CLAVE="$CLAVE" IFACE="$IFACE" ARCH="$ARCH" python3 - <<'EOF'
import glob, os, yaml
arch, ssid, clave, iface = os.environ['ARCH'], os.environ['SSID'], os.environ['CLAVE'], os.environ['IFACE']
datos = {}
if os.path.exists(arch):
    datos = yaml.safe_load(open(arch)) or {}
red = datos.setdefault('network', {})
red['version'] = 2
w = red.setdefault('wifis', {}).setdefault(iface, {})
w['dhcp4'] = True
w.setdefault('optional', True)            # no hacer esperar el arranque si no hay red
aps = w.setdefault('access-points', {})
# Copiar tambien las redes que ya conoce (p. ej. la zona Wi-Fi del iPhone, en 50-cloud-init.yaml):
# asi este archivo las tiene todas y no depende de como netplan combine varios archivos.
for otro in sorted(glob.glob('/etc/netplan/*.yaml')):
    if os.path.abspath(otro) == os.path.abspath(arch):
        continue
    try:
        previo = yaml.safe_load(open(otro)) or {}
    except Exception:
        continue
    for nombre, conf in ((((previo.get('network') or {}).get('wifis') or {}).get(iface) or {})
                         .get('access-points') or {}).items():
        aps.setdefault(nombre, conf)
aps[ssid] = {'password': clave}
os.umask(0o077)
with open(arch, 'w') as f:
    f.write('# Redes Wi-Fi agregadas con ros2_futbot/herramientas/agregar_wifi_rpi.sh\n')
    yaml.safe_dump(datos, f, default_flow_style=False, allow_unicode=True)
os.chmod(arch, 0o600)                      # netplan exige que solo root lo lea (tiene claves)
EOF

if sudo netplan generate; then
    echo "[OK] Red \"$SSID\" guardada en $ARCH"
else
    echo "[ERROR] netplan rechazo la configuracion. Para deshacer: sudo rm $ARCH && sudo netplan generate"
    exit 1
fi
# Comprobacion: wpa_supplicant (lo que de verdad usa la Raspberry) debe tener todas las redes.
if sudo test -f "/run/netplan/wpa-$IFACE.conf"; then
    echo "Redes que usara la Raspberry (de /run/netplan/wpa-$IFACE.conf):"
    sudo grep -o 'ssid="[^"]*"' "/run/netplan/wpa-$IFACE.conf" | sed 's/^/  - /'
else
    listar
fi
echo
echo "La red nueva se usa al reiniciar cerca de ella (o cuando la actual no este)."
echo "Para aplicarla ahora mismo:  sudo netplan apply   (la conexion SSH puede cortarse unos segundos)."
echo "Despues, desde el PC conectado a esa red:  ssh futbot@$(hostname).local"
