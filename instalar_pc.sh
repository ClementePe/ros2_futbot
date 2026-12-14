#!/usr/bin/env bash
# =============================================================================
#  Instalador de ros2_futbot en el PC (el que esta junto a la cancha)
#  Entorno: Ubuntu 24.04 (en WSL o instalado directo) · ROS 2 Jazzy
#           (de apt en /opt/ros/jazzy, o compilado en ~/ros2_jazzy)
#
#  Uso (desde la carpeta descomprimida ros2_futbot):
#      bash instalar_pc.sh
#
#  ANTES: ROS 2 Jazzy ya instalado por el estudiante (docs.ros.org). Este script NO instala
#  ROS: instala el sistema del Futbot (paquete futbot) sobre el ROS que ya existe.
#
#  Que hace, en orden:
#    1. Comprueba Ubuntu 24.04, ROS 2 Jazzy y colcon (si falta algo, explica que instalar).
#    2. Instala lo que falte de Python: numpy, OpenCV, simple-pid, pytest.
#    3. Respalda el paquete futbot anterior (si existe) en ~/respaldos/.
#    4. Copia el paquete a ~/futbot_ws/src/futbot.
#    5. Lo compila con colcon.
#    6. Ejecuta las pruebas automaticas (no necesitan robot).
#    7. Configura la red de ROS 2 (ROS_DOMAIN_ID) y ~/.bashrc; en WSL revisa el modo de red
#       (debe ser "mirrored") y, si no, explica como cambiarlo.
#  Todo lo que modifica fuera del paquete lo pregunta antes.
#  NO toca ~/webots_ws: la simulacion sigue funcionando igual.
# =============================================================================

AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WS="$HOME/futbot_ws"
PKG_ORIGEN="$AQUI/futbot"
PKG_DESTINO="$WS/src/futbot"

VERDE='\033[1;32m'; AMARILLO='\033[1;33m'; ROJO='\033[1;31m'; AZUL='\033[1;36m'; NORMAL='\033[0m'
titulo() { echo -e "\n${AZUL}==== $* ====${NORMAL}"; }
ok()     { echo -e "  ${VERDE}[OK]${NORMAL} $*"; }
aviso()  { echo -e "  ${AMARILLO}[!]${NORMAL} $*"; }
fallo()  { echo -e "  ${ROJO}[ERROR]${NORMAL} $*"; echo -e "  Corrige lo anterior y vuelve a ejecutar: bash instalar_pc.sh"; exit 1; }
preguntar() {  # preguntar "texto"  -> devuelve 0 si la respuesta es si (por defecto si)
    local r; read -r -p "  $1 [S/n] " r
    [[ -z "$r" || "$r" =~ ^[SsYy] ]]
}

# -----------------------------------------------------------------------------
titulo "1/7 Ubuntu y ROS 2 Jazzy"
[ -f "$PKG_ORIGEN/package.xml" ] || fallo "No encuentro futbot/ junto a este script. Ejecutalo desde la carpeta ros2_futbot."
# shellcheck disable=SC1091
. /etc/os-release
[ "${VERSION_CODENAME:-}" = "noble" ] || fallo "Hace falta Ubuntu 24.04 (noble); este sistema es: ${PRETTY_NAME:-desconocido}."
ok "$PRETTY_NAME"
if [ -f "$HOME/ros2_jazzy/install/setup.bash" ]; then
    ROS_SETUP="$HOME/ros2_jazzy/install/setup.bash"
elif [ -f /opt/ros/jazzy/setup.bash ]; then
    ROS_SETUP=/opt/ros/jazzy/setup.bash
else
    echo "  No encuentro ROS 2 Jazzy (ni /opt/ros/jazzy ni ~/ros2_jazzy)."
    echo "  Instalalo primero siguiendo la guia oficial (paquetes deb para Ubuntu 24.04):"
    echo "      https://docs.ros.org/en/jazzy/Installation/Ubuntu-Install-Debs.html"
    echo "  (basta 'ros-jazzy-ros-base' o 'ros-jazzy-desktop', mas 'ros-dev-tools')."
    fallo "Falta ROS 2 Jazzy."
fi
# shellcheck disable=SC1090
source "$ROS_SETUP"
[ "${ROS_DISTRO:-}" = "jazzy" ] || fallo "ROS_DISTRO no es jazzy tras cargar $ROS_SETUP."
ok "ROS 2 Jazzy cargado desde $ROS_SETUP"
for p in rclpy geometry_msgs sensor_msgs std_msgs launch_ros; do
    ros2 pkg prefix "$p" >/dev/null 2>&1 || fallo "Falta el paquete ROS '$p'."
done
ok "Paquetes ROS necesarios presentes"
command -v colcon >/dev/null 2>&1 || fallo "Falta colcon: es parte de la instalacion de ROS 2 (sudo apt install ros-dev-tools)."
ok "colcon disponible"

# -----------------------------------------------------------------------------
titulo "2/7 Librerias de Python"
if python3 -c "import numpy, cv2" 2>/dev/null; then
    ok "numpy y OpenCV ya instalados"
else
    aviso "Faltan numpy y/o OpenCV. Se instalan con apt."
    sudo apt-get install -y python3-numpy python3-opencv || fallo "No se pudo instalar python3-opencv."
    ok "numpy y OpenCV instalados"
fi
if python3 -c "import simple_pid" 2>/dev/null; then
    ok "simple-pid ya instalado"
else
    aviso "Falta simple-pid (Entrega 3). Se instala solo para tu usuario."
    if pip3 install --user --break-system-packages simple-pid; then ok "simple-pid instalado"
    else aviso "No se pudo instalar simple-pid: el controlador usara su PID interno equivalente."; fi
fi
if python3 -c "import pytest" 2>/dev/null; then
    ok "pytest ya instalado"
else
    sudo apt-get install -y python3-pytest && ok "pytest instalado" || aviso "Sin pytest: se omitiran las pruebas."
fi

# -----------------------------------------------------------------------------
titulo "3/7 Respaldo del paquete anterior"
if [ -d "$PKG_DESTINO" ]; then
    RESPALDO="$HOME/respaldos/futbot_$(date +%Y%m%d_%H%M%S)"
    mkdir -p "$HOME/respaldos" && cp -r "$PKG_DESTINO" "$RESPALDO" || fallo "No se pudo crear el respaldo."
    ok "Version anterior guardada en $RESPALDO"
else
    ok "No habia version anterior: nada que respaldar"
fi

# -----------------------------------------------------------------------------
titulo "4/7 Copiando el paquete"
mkdir -p "$WS/src"
rm -rf "$PKG_DESTINO"
cp -r "$PKG_ORIGEN" "$PKG_DESTINO" || fallo "No se pudo copiar el paquete."
# Por si algun editor de Windows dejo finales de linea CRLF:
find "$PKG_DESTINO" -type f \( -name '*.py' -o -name '*.yaml' -o -name '*.xml' -o -name '*.cfg' \) \
    -exec sed -i 's/\r$//' {} +
ok "Paquete copiado en $PKG_DESTINO"

# -----------------------------------------------------------------------------
titulo "5/7 Compilando futbot"
cd "$WS" || fallo "No se pudo entrar en $WS."
rm -rf build/futbot install/futbot
colcon build --symlink-install --packages-select futbot || fallo "colcon build fallo (mira el mensaje de arriba)."
# shellcheck disable=SC1091
source "$WS/install/setup.bash"
NODOS=$(ros2 pkg executables futbot | awk '{print $2}' | tr '\n' ' ')
ok "Compilado. Ejecutables: $NODOS"

# -----------------------------------------------------------------------------
titulo "6/7 Pruebas automaticas (sin robot)"
if python3 -c "import pytest" 2>/dev/null; then
    if (cd "$PKG_DESTINO" && python3 -m pytest test -q -p no:cacheprovider) && \
       (cd "$AQUI/fork_equipo/probar_en_pc" && python3 -m pytest test_pico_wifi.py -q -p no:cacheprovider); then
        ok "Todas las pruebas pasaron (paquete ROS y codigo de la Pico del equipo simulado)"
    else
        aviso "Alguna prueba fallo: revisa el detalle de arriba."
    fi
else
    aviso "pytest no disponible: pruebas omitidas."
fi

# -----------------------------------------------------------------------------
titulo "7/7 Red de ROS 2 y ~/.bashrc"
echo "  El PC y la Raspberry Pi 4 deben usar el MISMO ROS_DOMAIN_ID (0 a 101) y estar en la misma red."
echo "  Es el numero del robot (FutBot2000B = 32, FutBot2000A = 31; deberia estar en su etiqueta)."
DOMINIO_ACTUAL=$(grep -oP '^export ROS_DOMAIN_ID=\K[0-9]+' "$HOME/.bashrc" | tail -1)
read -r -p "  ROS_DOMAIN_ID a usar [${DOMINIO_ACTUAL:-32}]: " DOMINIO
DOMINIO="${DOMINIO:-${DOMINIO_ACTUAL:-32}}"
if ! grep -q "futbot_ws/install/setup.bash" "$HOME/.bashrc"; then
    echo "  Para no escribir los 'source' en cada terminal nueva se anaden a ~/.bashrc:"
    echo "      source $ROS_SETUP"
    echo "      source ~/futbot_ws/install/setup.bash"
    echo "      export ROS_DOMAIN_ID=$DOMINIO"
    if preguntar "Anadirlos ahora?"; then
        {
            echo ""
            echo "# ROS 2 Jazzy + futbot (robot real) - anadido por instalar_pc.sh"
            grep -q "$ROS_SETUP" "$HOME/.bashrc" || echo "source $ROS_SETUP"
            echo "source ~/futbot_ws/install/setup.bash"
            echo "export ROS_DOMAIN_ID=$DOMINIO"
        } >> "$HOME/.bashrc"
        ok "Anadidos a ~/.bashrc (se aplican en las terminales nuevas)"
    fi
    if grep -q "webots_ws/install/setup.bash" "$HOME/.bashrc"; then
        aviso "En ~/.bashrc tambien se carga ~/webots_ws (la simulacion). Pueden convivir: son paquetes distintos."
    fi
elif [ "$DOMINIO" != "$DOMINIO_ACTUAL" ]; then
    sed -i "s/^export ROS_DOMAIN_ID=.*/export ROS_DOMAIN_ID=$DOMINIO/" "$HOME/.bashrc"
    ok "ROS_DOMAIN_ID cambiado a $DOMINIO en ~/.bashrc"
fi

if grep -qi microsoft /proc/version 2>/dev/null; then
    MODO=$(wslinfo --networking-mode 2>/dev/null)
    if [ "$MODO" = "mirrored" ]; then
        ok "WSL en modo de red 'mirrored': la Raspberry Pi 4 podra ver los nodos de este PC"
    else
        aviso "WSL esta en modo de red '${MODO:-nat (probablemente)}'. Para hablar con la Raspberry Pi 4 hace falta 'mirrored'."
        echo "      En Windows, crear o editar  %UserProfile%\\.wslconfig  con estas dos lineas:"
        echo "             [wsl2]"
        echo "             networkingMode=mirrored"
        echo "      Y luego, en Windows:"
        echo "      - En PowerShell COMO ADMINISTRADOR (una vez), permitir el trafico entrante hacia WSL:"
        echo "             Set-NetFirewallHyperVVMSetting -Name '{40E0AC32-46A5-438A-A0B2-2B479E8F2E90}' -DefaultInboundAction Allow"
        echo "      - En PowerShell:  wsl --shutdown   y abrir Ubuntu de nuevo (wslinfo --networking-mode -> mirrored)."
    fi
    echo "  Camara cenital en WSL: usar herramientas/camara_windows.py (se corre en Windows)."
fi

echo -e "\n${VERDE}Instalacion del PC terminada.${NORMAL} Siguiente paso (terminal nueva, en la red del robot"
echo "y con robot.launch.py corriendo en la Raspberry):"
echo "    ros2 node list              # deben aparecer /puente_pico y /camara_frontal"
echo "    ros2 run futbot teclado     # manejar el robot"
echo "    ros2 run futbot visor       # ver la camara del robot"
echo "Con la camara cenital instalada: ros2 launch futbot pc.launch.py rutina:=ninguna ventana:=true"
