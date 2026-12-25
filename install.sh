#!/usr/bin/env bash
set -euo pipefail
src=$(cd -- "$(dirname -- "$0")" && pwd -P)
dest="$HOME/.local/share/snow-saver"
bin="$HOME/.local/bin/snow-saver"
unit="$HOME/.config/systemd/user/snow-saver.service"
apt=false
start=true
check=false
usage() {
    echo '用法: ./install.sh [--apt] [--no-start] [--check]'
    echo '  --apt       通过 sudo apt-get 安装 Ubuntu 系统依赖'
    echo '  --no-start  仅安装文件，不修改服务启用状态'
    echo '  --check     仅检查依赖，不写入文件'
}
for arg in "$@"; do
    case "$arg" in
        --apt) apt=true ;;
        --no-start) start=false ;;
        --check) check=true ;;
        -h|--help) usage; exit ;;
        *) usage >&2; exit 2 ;;
    esac
done
if "$check" && "$apt"; then usage >&2; exit 2; fi
if (( EUID == 0 )) && ! "$check"; then
    echo '请以桌面用户运行，不要对整个脚本使用 sudo。' >&2
    exit 1
fi
if "$apt"; then
    sudo apt-get update
    sudo apt-get install xsnow python3-gi gir1.2-gtk-3.0 python3-pil python3-xlib fonts-lato tzdata xwayland
fi
cd "$src"
export PYTHONDONTWRITEBYTECODE=1
if ! /usr/bin/python3 - "$dest" <<'PY'
import os, sys, subprocess
from pathlib import Path
from zoneinfo import ZoneInfo
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gio, Gdk, GLib
from Xlib import display
from PIL import Image, ImageFont
import runtime
runtime.BASE = Path(sys.argv[1])
exe, env = runtime.xsnow_command()
subprocess.run([exe, "-version"], env=env, check=True, timeout=10)
ZoneInfo(os.getenv("SNOW_TIMEZONE", "Asia/Shanghai"))
Image.Resampling.BILINEAR
Image.open("fjord.jpg").verify()
for style in ("Light", "Regular"):
    ImageFont.truetype(f"/usr/share/fonts/truetype/lato/Lato-{style}.ttf", 18)
print("依赖检查通过", exe)
PY
then
    echo '请检查上方错误。Ubuntu 用户可运行 ./install.sh --apt 安装依赖。' >&2
    exit 1
fi
if "$check"; then exit 0; fi
if "$start"; then systemctl --user show -p Version >/dev/null; fi
if [[ -L "$bin" || -e "$bin" ]] && [[ ! "$bin" -ef "$dest/snow-saver" ]]; then
    echo "已有其他命令 $bin，未覆盖。" >&2
    exit 1
fi
mkdir -p "$dest" "$(dirname "$bin")" "$(dirname "$unit")"
backup=''
copy_file() {
    local from=$1 to=$2 mode=$3
    if [[ "$from" -ef "$to" ]]; then return; fi
    if [[ -L "$to" || ( -e "$to" && ! -f "$to" ) ]]; then
        echo "目标不是普通文件 $to，已停止。" >&2
        exit 1
    fi
    if [[ -f "$to" ]]; then
        if cmp -s "$from" "$to" && [[ "$(stat -c %a "$to")" == "$mode" ]]; then return; fi
        if [[ -z "$backup" ]]; then
            mkdir -p "$HOME/.local/state/snow-saver"
            backup=$(mktemp -d "$HOME/.local/state/snow-saver/backup.XXXXXXXX")
            echo "旧文件备份在 $backup"
        fi
        cp -p "$to" "$backup/"
    fi
    install -m "$mode" "$from" "$to"
}
for file in saver.py runtime.py fjord.jpg; do copy_file "$file" "$dest/$file" 644; done
copy_file snow-saver "$dest/snow-saver" 755
copy_file snow-saver.service "$unit" 644
if [[ ! -e "$bin" ]]; then ln -s "$dest/snow-saver" "$bin"; fi
if "$start"; then
    systemctl --user daemon-reload
    systemctl --user enable snow-saver.service
    systemctl --user restart snow-saver.service
    sleep 1
    systemctl --user is-active --quiet snow-saver.service
fi
echo "安装完成。立即启动 $bin，预览 $bin --preview"
