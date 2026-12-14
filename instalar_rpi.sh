#!/usr/bin/env bash
# =============================================================================
#  Instalador de ros2_futbot en la Raspberry Pi 4 del robot
#  Entorno: Ubuntu Server 24.04 (64 bits) en la Raspberry Pi 4 · ROS 2 Jazzy de apt
#
#  Uso (en la Raspberry, desde la carpeta ros2_futbot copiada a ~):
#      bash instalar_rpi.sh
#
#  Que hace, en orden:
#    1. Comprueba que es Ubuntu 24.04 de 64 bits.
#    2. Instala ROS 2 Jazzy (ros-base, sin interfaz grafica) si no esta.   [~15-30 min]
#       (en FutBot2000A y FutBot2000B ya esta: se salta)
#    3. Instala Python: numpy, OpenCV, pytest; colcon; v4l-utils; avahi-daemon.
#    4. Da permiso al usuario para usar la camara (grupo video) y deja el nombre
#       <hostname>.local (avahi, solo IPv4): ssh futbot@FutBot2000B.local aunque cambie la IP.
#    5. Copia el paquete a ~/futbot_ws/src/futbot y lo compila.
#    6. Ejecuta las pruebas automaticas.
#    7. Configura ~/.bashrc (source de ROS, ~/ros2_ws y ~/futbot_ws + ROS_DOMAIN_ID).
#    8. Revisa la camara (camera_rpil_ros) y si se llega a la Pico W por Wi-Fi.
#  Todo lo que modifica fuera del paquete lo pregunta antes.
# =============================================================================

AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WS="$HOME/futbot_ws"
PKG_ORIGEN="$AQUI/futbot"
PKG_DESTINO="$WS/src/futbot"
ROS_SETUP=/opt/ros/jazzy/setup.bash

VERDE='\033[1;32m'; AMARILLO='\033[1;33m'; ROJO='\033[1;31m'; AZUL='\033[1;36m'; NORMAL='\033[0m'
titulo() { echo -e "\n${AZUL}==== $* ====${NORMAL}"; }
ok()     { echo -e "  ${VERDE}[OK]${NORMAL} $*"; }
aviso()  { echo -e "  ${AMARILLO}[!]${NORMAL} $*"; }
fallo()  { echo -e "  ${ROJO}[ERROR]${NORMAL} $*"; echo -e "  Corrige lo anterior y vuelve a ejecutar: bash instalar_rpi.sh"; exit 1; }
preguntar() {
    local r; read -r -p "  $1 [S/n] " r
    [[ -z "$r" || "$r" =~ ^[SsYy] ]]
}

# -----------------------------------------------------------------------------
titulo "1/8 Comprobando el sistema"
[ -f "$PKG_ORIGEN/package.xml" ] || fallo "No encuentro futbot/ junto a este script. Ejecutalo desde la carpeta ros2_futbot."
# shellcheck disable=SC1091
. /etc/os-release
[ "${VERSION_CODENAME:-}" = "noble" ] || fallo "Hace falta Ubuntu 24.04 (noble); este sistema es: ${PRETTY_NAME:-desconocido}."
[ "$(uname -m)" = "aarch64" ] || aviso "La arquitectura es $(uname -m) (se esperaba aarch64 = 64 bits)."
ok "$PRETTY_NAME, $(uname -m)"
ping -c1 -W3 packages.ros.org >/dev/null 2>&1 || ping -c1 -W3 8.8.8.8 >/dev/null 2>&1 || \
    aviso "No parece haber Internet: la instalacion de paquetes fallara."

# -----------------------------------------------------------------------------
titulo "2/8 ROS 2 Jazzy"
if [ -f "$ROS_SETUP" ]; then
    ok "ROS 2 Jazzy ya instalado en /opt/ros/jazzy"
else
    echo "  Se instalara ROS 2 Jazzy 'ros-base' (sin interfaz grafica) con los pasos oficiales."
    preguntar "Instalar ahora? (tarda 15-30 minutos)" || fallo "Sin ROS 2 no se puede seguir."
    set -e
    sudo apt-get update
    sudo apt-get install -y locales software-properties-common curl
    sudo locale-gen en_US en_US.UTF-8
    sudo update-locale LC_ALL=en_US.UTF-8 LANG=en_US.UTF-8
    export LANG=en_US.UTF-8
    sudo add-apt-repository -y universe
    ROS_APT_SOURCE_VERSION=$(curl -s https://api.github.com/repos/ros-infrastructure/ros-apt-source/releases/latest \
        | grep -F "tag_name" | awk -F\" '{print $4}')
    curl -L -o /tmp/ros2-apt-source.deb \
        "https://github.com/ros-infrastructure/ros-apt-source/releases/download/${ROS_APT_SOURCE_VERSION}/ros2-apt-source_${ROS_APT_SOURCE_VERSION}.$(. /etc/os-release && echo "${UBUNTU_CODENAME:-${VERSION_CODENAME}}")_all.deb"
    sudo dpkg -i /tmp/ros2-apt-source.deb
    sudo apt-get update
    sudo apt-get upgrade -y
    sudo apt-get install -y ros-jazzy-ros-base ros-dev-tools
    set +e
    ok "ROS 2 Jazzy instalado"
fi
# shellcheck disable=SC1090
source "$ROS_SETUP"
[ "${ROS_DISTRO:-}" = "jazzy" ] || fallo "ROS_DISTRO no es jazzy tras cargar $ROS_SETUP."

# -----------------------------------------------------------------------------
titulo "3/8 Librerias"
FALTAN=""
python3 -c "import numpy" 2>/dev/null || FALTAN="$FALTAN python3-numpy"
python3 -c "import cv2" 2>/dev/null || FALTAN="$FALTAN python3-opencv"
python3 -c "import pytest" 2>/dev/null || FALTAN="$FALTAN python3-pytest"
command -v colcon >/dev/null 2>&1 || FALTAN="$FALTAN python3-colcon-common-extensions"
command -v v4l2-ctl >/dev/null 2>&1 || FALTAN="$FALTAN v4l-utils"
dpkg -s avahi-daemon >/dev/null 2>&1 || FALTAN="$FALTAN avahi-daemon"
if [ -n "$FALTAN" ]; then
    echo "  Se instalan con apt:$FALTAN"
    sudo apt-get install -y $FALTAN || fallo "No se pudieron instalar:$FALTAN"
fi
ok "numpy, OpenCV, pytest, colcon, v4l-utils y avahi-daemon listos"

# -----------------------------------------------------------------------------
titulo "4/8 Permisos de la camara y nombre en la red (.local)"
CAMBIO_GRUPOS=0
for g in video; do   # (dialout ya no hace falta: la Pico va por Wi-Fi, no por USB)
    if id -nG "$USER" | grep -qw "$g"; then
        ok "$USER ya esta en el grupo $g"
    else
        sudo usermod -aG "$g" "$USER" && CAMBIO_GRUPOS=1 && ok "$USER agregado al grupo $g"
    fi
done
[ "$CAMBIO_GRUPOS" = 1 ] && aviso "Los grupos nuevos se aplican al volver a iniciar sesion (o: sudo reboot)."
# Nombre <hostname>.local: la zona Wi-Fi del celular cambia la IP de la Raspberry de un dia a otro.
# Solo IPv4: si avahi anuncia la IPv6 local (fe80::), el navegador de Windows no llega a web_video_server.
CONF_AVAHI=/etc/avahi/avahi-daemon.conf
if [ -f "$CONF_AVAHI" ]; then
    if grep -q '^use-ipv6=no' "$CONF_AVAHI" && grep -q '^publish-aaaa-on-ipv4=no' "$CONF_AVAHI"; then
        ok "avahi ya anuncia $(hostname).local solo con IPv4"
    else
        sudo sed -i 's/^#\?use-ipv6=.*/use-ipv6=no/; s/^#\?publish-aaaa-on-ipv4=.*/publish-aaaa-on-ipv4=no/' "$CONF_AVAHI"
        ok "avahi configurado para anunciar $(hostname).local con IPv4"
    fi
    sudo systemctl enable avahi-daemon >/dev/null 2>&1
    sudo systemctl restart avahi-daemon && ok "Desde el PC: ssh $USER@$(hostname).local"
else
    aviso "No se encontro $CONF_AVAHI: usar la IP de la Raspberry (hostname -I) en vez del nombre .local."
fi

# -----------------------------------------------------------------------------
titulo "5/8 Copiando y compilando el paquete"
if [ -d "$PKG_DESTINO" ]; then
    RESPALDO="$HOME/respaldos/futbot_$(date +%Y%m%d_%H%M%S)"
    mkdir -p "$HOME/respaldos" && cp -r "$PKG_DESTINO" "$RESPALDO" && ok "Version anterior guardada en $RESPALDO"
fi
mkdir -p "$WS/src"
rm -rf "$PKG_DESTINO"
cp -r "$PKG_ORIGEN" "$PKG_DESTINO" || fallo "No se pudo copiar el paquete."
find "$PKG_DESTINO" -type f \( -name '*.py' -o -name '*.yaml' -o -name '*.xml' -o -name '*.cfg' \) \
    -exec sed -i 's/\r$//' {} +
cd "$WS" || fallo "No se pudo entrar en $WS."
rm -rf build/futbot install/futbot
colcon build --symlink-install --packages-select futbot || fallo "colcon build fallo (mira el mensaje de arriba)."
# shellcheck disable=SC1091
source "$WS/install/setup.bash"
ok "Compilado en $WS. Ejecutables: $(ros2 pkg executables futbot | awk '{print $2}' | tr '\n' ' ')"

# -----------------------------------------------------------------------------
titulo "6/8 Pruebas automaticas"
if (cd "$PKG_DESTINO" && python3 -m pytest test -q -p no:cacheprovider); then
    ok "Todas las pruebas pasaron"
else
    aviso "Alguna prueba fallo: revisa el detalle de arriba."
fi

# -----------------------------------------------------------------------------
titulo "7/8 ~/.bashrc y ROS_DOMAIN_ID"
echo "  Debe ser el MISMO numero que en el PC (instalar_pc.sh lo pregunto)."
echo "  Si FutBot2000A y FutBot2000B se usan a la vez, cada robot necesita su propio numero (p. ej. A = 31, B = 32)."
DOMINIO_ACTUAL=$(grep -oP '^export ROS_DOMAIN_ID=\K[0-9]+' "$HOME/.bashrc" | tail -1)
read -r -p "  ROS_DOMAIN_ID a usar [${DOMINIO_ACTUAL:-30}]: " DOMINIO
DOMINIO="${DOMINIO:-${DOMINIO_ACTUAL:-30}}"
if ! grep -q "futbot_ws/install/setup.bash" "$HOME/.bashrc"; then
    {
        echo ""
        echo "# ROS 2 Jazzy + camara + futbot (robot real) - anadido por instalar_rpi.sh"
        grep -q "$ROS_SETUP" "$HOME/.bashrc" || echo "source $ROS_SETUP"
        if [ -f "$HOME/ros2_ws/install/setup.bash" ] && ! grep -q "ros2_ws/install/setup.bash" "$HOME/.bashrc"; then
            echo "source ~/ros2_ws/install/setup.bash      # camera_rpil_ros"
        fi
        echo "source ~/futbot_ws/install/setup.bash"
        echo "export ROS_DOMAIN_ID=$DOMINIO"
    } >> "$HOME/.bashrc"
    ok "Anadido a ~/.bashrc"
elif [ "$DOMINIO" != "$DOMINIO_ACTUAL" ]; then
    sed -i "s/^export ROS_DOMAIN_ID=.*/export ROS_DOMAIN_ID=$DOMINIO/" "$HOME/.bashrc"
    ok "ROS_DOMAIN_ID cambiado a $DOMINIO"
fi

# -----------------------------------------------------------------------------
titulo "8/8 Camara y Pico W"
if ros2 pkg prefix camera_rpil_ros >/dev/null 2>&1 || \
   ( [ -f "$HOME/ros2_ws/install/setup.bash" ] && bash -c "source $HOME/ros2_ws/install/setup.bash && ros2 pkg prefix camera_rpil_ros" >/dev/null 2>&1 ); then
    ok "camera_rpil_ros instalado (Camera Module 2): robot.launch.py camara:=csi"
else
    aviso "No esta camera_rpil_ros. Compilarlo con: bash $AQUI/herramientas/compilar_camara_rpi.sh"
fi
IP_PICO=$(python3 -c "import yaml;print(yaml.safe_load(open('$PKG_DESTINO/config/parametros.yaml'))['puente_pico']['ros__parameters']['ip_pico'])" 2>/dev/null)
if [ -n "$IP_PICO" ] && ping -c1 -W2 "$IP_PICO" >/dev/null 2>&1; then
    ok "La Pico W responde en $IP_PICO"
else
    aviso "La Pico W no responde en ${IP_PICO:-?} (normal si aun no esta encendida en la zona Wi-Fi)."
fi
IP=$(hostname -I | awk '{print $1}')
echo -e "\n${VERDE}Instalacion de la Raspberry Pi 4 terminada.${NORMAL}  IP de esta Raspberry: ${IP:-?}"
echo "Siguiente paso (terminal nueva, o tras reiniciar si se cambiaron los grupos):"
echo "    python3 ~/ros2_futbot/herramientas/prueba_pico_wifi.py   # prueba sin ROS (robot levantado)"
echo "    ros2 launch futbot robot.launch.py                        # puente con la Pico + camara frontal"
