#!/usr/bin/env bash
# =============================================================================
#  Compila camera_rpil_ros (Camera Module 2 / imx219) en ~/ros2_ws, en la Raspberry Pi 4.
#  Es lo que ya funciona en FutBot2000B; sirve para la Pi 1 (FutBot2000A) o para reinstalar.
#
#      bash ~/ros2_futbot/herramientas/compilar_camara_rpi.sh
#
#  Por que camera_rpil_ros y no camera_ros (apt): camera_ros se cae con
#  "A list of V4L2 controls requires a ControlInfoMap" (libcamera 0.7.2 y 0.8.0).
#  Con libcamera 0.8 o mas nueva hay que aplicar dos parches al codigo (los mismos que se
#  hicieron a mano en la Pi 2) y quitar -Werror para los avisos de "deprecated":
#     libcamera::dynamic_extent             -> std::dynamic_extent
#     orientationFromRotation(angle)        -> orientationFromRotation(angle).value_or(Rotate0)
#     -Werror                               -> -Werror -Wno-error=deprecated-declarations
# =============================================================================
set -e
VERDE='\033[1;32m'; AMARILLO='\033[1;33m'; ROJO='\033[1;31m'; NORMAL='\033[0m'
ok()    { echo -e "  ${VERDE}[OK]${NORMAL} $*"; }
aviso() { echo -e "  ${AMARILLO}[!]${NORMAL} $*"; }
fallo() { echo -e "  ${ROJO}[ERROR]${NORMAL} $*"; exit 1; }

[ -f /opt/ros/jazzy/setup.bash ] || fallo "No esta ROS 2 Jazzy en /opt/ros/jazzy (ejecutar antes instalar_rpi.sh)."
# shellcheck disable=SC1091
source /opt/ros/jazzy/setup.bash
WS="$HOME/ros2_ws"
SRC="$WS/src/camera_rpil_ros"

# 1) /boot/firmware/config.txt: la camara imx219 declarada a mano
CFG=/boot/firmware/config.txt
if grep -q "^dtoverlay=imx219" "$CFG" && grep -q "^camera_auto_detect=0" "$CFG"; then
    ok "config.txt ya tiene camera_auto_detect=0 y dtoverlay=imx219"
else
    aviso "Falta en $CFG (bajo [all]):  camera_auto_detect=0  y  dtoverlay=imx219"
    read -r -p "  Agregarlo ahora? (despues hay que reiniciar) [S/n] " r
    if [[ -z "$r" || "$r" =~ ^[SsYy] ]]; then
        sudo cp "$CFG" "$CFG.respaldo_$(date +%Y%m%d_%H%M%S)"
        sudo sed -i 's/^camera_auto_detect=1/camera_auto_detect=0/' "$CFG"
        grep -q "^camera_auto_detect=0" "$CFG" || echo "camera_auto_detect=0" | sudo tee -a "$CFG" >/dev/null
        grep -q "^dtoverlay=imx219" "$CFG" || echo "dtoverlay=imx219" | sudo tee -a "$CFG" >/dev/null
        ok "Agregado (respaldo en $CFG.respaldo_*). Reiniciar con: sudo reboot"
    fi
fi

# 2) Codigo fuente
mkdir -p "$WS/src"
if [ -d "$SRC" ]; then
    ok "Ya existe $SRC"
else
    git clone https://github.com/ARLunan/camera_rpil_ros.git "$SRC"
    ok "Clonado en $SRC"
fi

# 3) Version de libcamera y parches
VER=$(dpkg-query -W -f='${Version}' ros-jazzy-libcamera 2>/dev/null | cut -d- -f1)
[ -n "$VER" ] || VER=$(pkg-config --modversion libcamera 2>/dev/null || true)
echo "  libcamera: ${VER:-desconocida}"
if [ -n "$VER" ] && [ "$(printf '%s\n0.8.0\n' "$VER" | sort -V | head -1)" = "0.8.0" ]; then
    sed -i 's/libcamera::dynamic_extent/std::dynamic_extent/g' "$SRC"/src/*.cpp "$SRC"/src/*.hpp
    grep -q "orientationFromRotation(angle).value_or" "$SRC/src/CameraNode.cpp" || \
        sed -i 's/libcamera::orientationFromRotation(angle);/libcamera::orientationFromRotation(angle).value_or(libcamera::Orientation::Rotate0);/' \
            "$SRC/src/CameraNode.cpp"
    ok "Parches para libcamera >= 0.8 aplicados"
else
    ok "libcamera < 0.8: no hacen falta los parches de codigo"
fi
grep -q "Wno-error=deprecated-declarations" "$SRC/CMakeLists.txt" || \
    sed -i 's/add_compile_options(-Wall -Wextra -Wpedantic -Werror)/add_compile_options(-Wall -Wextra -Wpedantic -Werror -Wno-error=deprecated-declarations)/' \
        "$SRC/CMakeLists.txt"

# 4) Dependencias y compilacion (en la Pi 4 tarda varios minutos)
cd "$WS"
if command -v rosdep >/dev/null; then
    rosdep install -y --from-paths src --ignore-src --rosdistro jazzy || aviso "rosdep reclamo algo; se intenta compilar igual"
fi
colcon build --packages-select camera_rpil_ros --parallel-workers 1 --event-handlers console_direct+
ok "camera_rpil_ros compilado"

# 5) ~/.bashrc: /opt/ros/jazzy -> ~/ros2_ws -> ~/futbot_ws (en ese orden)
if ! grep -q "ros2_ws/install/setup.bash" "$HOME/.bashrc"; then
    if grep -q "futbot_ws/install/setup.bash" "$HOME/.bashrc"; then
        sed -i '0,/^source .*futbot_ws\/install\/setup.bash/s//source ~\/ros2_ws\/install\/setup.bash\n&/' "$HOME/.bashrc"
    else
        echo "source ~/ros2_ws/install/setup.bash" >> "$HOME/.bashrc"
    fi
    ok "Agregado 'source ~/ros2_ws/install/setup.bash' a ~/.bashrc"
fi
echo -e "\n${VERDE}Listo.${NORMAL} En una terminal nueva:"
echo "    ros2 run camera_rpil_ros camera_node --ros-args -p width:=640 -p height:=480 -p format:=BGR888"
echo "    ros2 topic hz /camera/image_raw"
