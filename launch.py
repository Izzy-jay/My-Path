"""Desktop bootstrap. The browser is used only with the explicit --browser flag."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys

root=Path(__file__).resolve().parent
flags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0
python=Path(sys.executable)
if any(importlib.util.find_spec(name) is None for name in ("pypdf","webview")):
    env=root/".venv"
    local=env/("Scripts/python.exe" if os.name=="nt" else "bin/python")
    if not local.exists():
        subprocess.run([str(python),"-m","venv",str(env)],check=True,creationflags=flags)
    if subprocess.run([str(local),"-c","import pypdf, webview"],capture_output=True,
                      creationflags=flags).returncode:
        subprocess.run([str(local),"-m","pip","install","-r",str(root/"requirements.txt")],
                       check=True,creationflags=flags,timeout=180)
    python=local
if os.name=="nt" and python.name.lower()=="python.exe" and sys.executable.lower().endswith("pythonw.exe"):
    python=python.with_name("pythonw.exe")
if str(python).lower()!=sys.executable.lower():
    raise SystemExit(subprocess.call([str(python),str(root/"web_app.py"),*sys.argv[1:]],
                                    cwd=root,creationflags=flags))
import runpy
runpy.run_path(str(root/"web_app.py"),run_name="__main__")
