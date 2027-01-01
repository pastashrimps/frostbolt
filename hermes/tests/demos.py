"""Check the two packaged, disposable CSV walkthroughs via the actual chat path."""
import tempfile, sys, os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from frostbolt.workflow import Flow

with tempfile.TemporaryDirectory(prefix="fb-practice-") as t:
    root=Path(t).resolve()
    os.environ["HOME"]=str(root)
    home=root/".hermes"
    home.mkdir()
    flow=Flow(home,"private-demo",None)
    for cmd,word in (("demo","VIOLATION"),("demo repair","TESTED")):
        out=flow.command(cmd)
        assert word in out and flow.db.load("private-demo")== (None,None)
        print(cmd,len(out),word)
    print("PASS · both bundled examples, no live project started.")
