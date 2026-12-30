import os
from pathlib import Path
import runpy
import sys
import traceback

root=Path(__file__).resolve().parent
log_root=Path(os.environ.get("LOCALAPPDATA",root))/"GrowthSystem"
try:
    log_root.mkdir(parents=True,exist_ok=True)
except OSError:
    log_root=root
with (log_root/"growth-launch.log").open("a",encoding="utf-8") as log:
    if sys.stdout is None: sys.stdout=log
    if sys.stderr is None: sys.stderr=log
    try:
        runpy.run_path(str(root/"launch.py"),run_name="__main__")
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc(file=log)
        log.flush()
        if os.name=="nt":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None,
                "My Path could not start. Check growth-launch.log in the app data folder. "
                "The first launch requires internet access to install desktop dependencies.",
                "My Path",0x10)
        else:
            raise
