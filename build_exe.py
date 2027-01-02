"""Build the local standalone application for the current operating system."""
from pathlib import Path
import os
import subprocess
import sys
import pyshacl

ROOT = Path(__file__).resolve().parent


def main():
    command = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile",
               "--name", "mppm", "--collect-all", "rdflib", "--collect-all", "pyshacl",
               "--collect-all", "owlrl", "--collect-all", "apiflask", "--copy-metadata", "apiflask"]
    # pySHACL resolves built-in SHACL/ontology pickles at _MEIPASS/assets
    # when frozen, not at the normal package-relative path.
    command += ["--add-data", f"{Path(pyshacl.__file__).parent / 'assets'}{os.pathsep}assets"]
    for directory in ("templates", "static", "fixtures"):
        command += ["--add-data", f"{ROOT / directory}{os.pathsep}{directory}"]
    subprocess.run([*command, str(ROOT / "app.py")], cwd=ROOT, check=True)
    print("Build:", ROOT / "dist" / ("mppm.exe" if os.name == "nt" else "mppm"))


if __name__ == "__main__":
    main()
