"""Locate the Python currently selected by the local Hermes installer."""
from pathlib import Path
import json, hashlib, os, sys
root=Path.home()/".hermes"
repo=(root/"hermes-agent").resolve()
key=hashlib.sha256(str(repo).encode()).hexdigest()[:16]
state=root/"installs"/key
try:
    facts=json.loads((state/"facts.json").read_text(encoding="utf-8-sig"))
    env=Path(facts["packages"]["venv"]["environment"]).resolve()
    env.relative_to((state/"environments").resolve())
    python=env/"bin/python"
    if not python.is_file() or not (env/"pyvenv.cfg").is_file():
        raise ValueError("Runtime unavailable.")
except (OSError,ValueError,KeyError,TypeError):
    sys.exit("Could not locate the default Hermes environment. Launch Hermes once and try again.")
argv=[str(python),"-IBu",str(Path(__file__).resolve().parent/"manage.py"),*sys.argv[1:]]
os.execv(str(python),argv)
