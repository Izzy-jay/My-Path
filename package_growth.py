"""Build a portable ZIP beside the GrowthSystem source folder."""
from pathlib import Path
import zipfile
import os

project=Path(__file__).resolve().parent
target=project.parent/"GrowthSystem.zip"
temporary=target.with_suffix(".zip.new")
exe_override=Path(os.environ["GROWTHSYSTEM_EXE"]) if os.environ.get("GROWTHSYSTEM_EXE") else project/"GrowthSystem.exe"
skip={".git","__pycache__","build","dist",".venv","release_staging"}
with zipfile.ZipFile(temporary,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
    for item in sorted(project.rglob("*")):
        relative_path=item.relative_to(project)
        if not item.is_file() or any(part in skip for part in relative_path.parts):
            continue
        if item.name=="GrowthSystem.zip" or item.suffix.lower()==".db" or item.name.endswith((".backup.json",".pyc")):
            continue
        if item.name=="GrowthSystem-Updated.exe":
            continue
        if item.name in {".growth-system.lock","growth-launch.log"}:
            continue
        relative=relative_path.as_posix()
        archive.write(exe_override if relative=="GrowthSystem.exe" else item,relative)
with zipfile.ZipFile(temporary) as archive:
    bad=archive.testzip()
    if bad:
        raise RuntimeError(f"Corrupt archive member: {bad}")
    required={"GrowthSystem.exe","web/icon.ico","web/icon.png","web/study_import.js","test_full_study.py"}
    missing=required-set(archive.namelist())
    if missing:
        raise RuntimeError(f"Missing archive entries: {sorted(missing)}")
os.replace(temporary,target)
print(f"Updated {target} with {len(zipfile.ZipFile(target).namelist())} files")
