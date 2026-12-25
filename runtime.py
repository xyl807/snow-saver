"""Resolve xsnow independently of the desktop session and its PATH."""
import os
from pathlib import Path
import shutil
import sysconfig

BASE = Path(__file__).resolve().parent


def xsnow_command():
    env = os.environ.copy()
    local = BASE / "pkg/usr/games/xsnow"
    if os.access(local, os.X_OK) and local.is_file():
        lib = BASE / "pkg/usr/lib" / sysconfig.get_config_var("MULTIARCH")
        env["LD_LIBRARY_PATH"] = str(lib)
        return str(local), env
    for path in ("/usr/games/xsnow", "/usr/bin/xsnow", shutil.which("xsnow")):
        if path and os.path.isfile(path) and os.access(path, os.X_OK):
            return path, env
    raise FileNotFoundError("缺少 xsnow，请运行 ./install.sh --apt")
