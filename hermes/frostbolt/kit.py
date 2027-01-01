"""Stage the source-verified private toolkit. All programs run via fixed arg lists."""
from __future__ import annotations
from pathlib import Path
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import venv
import zipfile
from .store import Refused, require, directory, encode, checkfile
from . import proof_tools

BASE = Path(__file__).resolve().parent
RELEASE = BASE/"engine"
SOURCE = "c9a641df39860d0f1d5839db383fabbdd801543be21ef216e41419b3f2559bc7"
COMMANDS = ["frostbolt/bin/frostbolt","iceblock/bin/iceblock","iceblock/verify-kit"]
def sha(data):
    return hashlib.sha256(data).hexdigest()

def release_files():
    manifest = (RELEASE/"SOURCE.sha256").read_bytes()
    require(sha(manifest)==SOURCE, "The Frostbolt 0.6.0 release manifest changed. Reinstall the original package.")
    files = {}
    for row in manifest.decode().splitlines():
        digest,name = row.split("  ",1)
        if name.startswith(("frostbolt/","skills/","iceblock/")) and name!="skills/README.md":
            src = RELEASE/name
            require(src.resolve()==src and sha(src.read_bytes())==digest,
                    "A Frostbolt release file has changed. Use a verified package.")
            files[name] = digest
    require(len(files)==89,"The Frostbolt kit is incomplete.")
    return files

def runtime_environment(root):
    return {"HOME":str(directory(root/"profile")), "PATH":str(Path(sys.executable).parent)+":/usr/bin:/bin:/opt/homebrew/bin",
        "TMPDIR":str(directory(root/"tmp")), "GIT_CONFIG_NOSYSTEM":"1","GIT_OPTIONAL_LOCKS":"0",
        "GIT_TERMINAL_PROMPT":"0","PYTHONDONTWRITEBYTECODE":"1","LANG":"en_US.UTF-8","LC_ALL":"en_US.UTF-8"}

Z3_BRIDGE="lib/python3.14/site-packages/z3/__init__.py"

def include_solver(target):
    """Optional pinned bridge. No package download and no host interpreter change."""
    bridge=target/Z3_BRIDGE
    require(bridge.parent.resolve()==bridge.parent and not os.path.lexists(bridge.parent),
            "An existing solver binding would be replaced. Preserve the current verification environment.")
    bridge.parent.mkdir(mode=0o700)
    try:
        with bridge.open("xb") as f:
            os.fchmod(f.fileno(),0o600)
            f.write(checkfile(BASE/"z3_link.py").read_bytes())
    except BaseException:
        if bridge.exists():bridge.unlink()
        bridge.parent.rmdir()
        raise

def packages(kit):
    require(sys.version_info[:2]==(3,14) and platform.system()=="Darwin" and platform.machine()=="arm64",
            "This package includes the pinned Iceblock wheels for the selected Apple Silicon Hermes Python 3.14.")
    pins = re.findall(r"sha256:([0-9a-f]{64})",(kit/"iceblock/requirements.txt").read_text())
    target = kit/"iceblock/.venv"
    venv.EnvBuilder(with_pip=False,symlinks=True).create(target)
    modules = target/"lib/python3.14/site-packages"
    wheels=list((BASE/"wheels").glob("*.whl"))
    require(len(wheels)==2 and modules.is_dir(),"Both pinned verification wheels are required.")
    for wheel in wheels:
        require(not wheel.is_symlink() and sha(wheel.read_bytes()) in pins,"Invalid verification wheel.")
        with zipfile.ZipFile(wheel) as archive:
            for name in archive.namelist():
                require((modules/name).resolve().is_relative_to(modules) and ".data/" not in name,
                        "Unexpected installation path in a verification wheel.")
            archive.extractall(modules)
    include_solver(target)
    test = subprocess.run([target/"bin/python","-IBc",
        "import hypothesis,sortedcontainers;assert hypothesis.__version__=='6.177.1' and sortedcontainers.__version__=='2.4.0'"],
        cwd=kit,env=runtime_environment(kit.parent),capture_output=True,timeout=25)
    require(test.returncode==0,"The isolated Iceblock Python dependencies could not load.")

def wheel_record(venv):
    rows={}
    for p in venv.rglob("*"):
        k=p.relative_to(venv).as_posix()
        if p.is_symlink():
            rows[k]="link "+os.readlink(p)
        elif p.is_file():
            rows[k]=sha(p.read_bytes())
        elif not p.is_dir():
            raise Refused("Unexpected entry in the private Python folder.")
    return rows

def retire_cache(root):
    """Remove only the unchanged generated runtime, retaining all project records."""
    kit=root/"kit"
    if not kit.exists() or (kit/".cache-removed").is_file():return True
    if kit.resolve()!=kit or (kit/"iceblock/profiles").exists() or (kit/"iceblock/procedures").exists():
        return False
    files=release_files()
    cache=kit/"iceblock/.venv"
    record=kit/".wheels"
    if (not record.is_file() or cache.resolve()!=cache or
        sha(encode(dict(sorted(wheel_record(cache).items()))).encode())!=record.read_text()):
        return False
    for name,digest in files.items():
        f=kit/name
        if f.resolve()!=f or not f.is_file() or sha(f.read_bytes())!=digest:
            return False
    with (kit/".cache-removed").open("x") as marker:marker.write(SOURCE)
    for name in files:
        (kit/name).unlink()
    shutil.rmtree(cache)
    record.unlink()
    return True

def prepare(root):
    files = release_files()
    kit= root/"kit"
    require(kit.resolve()==kit, "The private runtime must be a real folder.")
    marker=kit/".cache-removed"
    if not kit.exists() or marker.is_file():
        temp=Path(tempfile.mkdtemp(dir=root,prefix=".kit-"))
        try:
            for name in files:
                src,dest=RELEASE/name,temp/name
                dest.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
                shutil.copyfile(src,dest)
                dest.chmod(0o700 if name in COMMANDS else 0o600)
            directory(temp/"iceblock/scratch")
            # Venv scripts are never on PATH. Only the private interpreter is used.
            packages(temp)
            (temp/".package").write_text(SOURCE)
            (temp/".wheels").write_text(sha(encode(dict(sorted(wheel_record(temp/"iceblock/.venv").items()))).encode()))
            if not kit.exists():
                temp.rename(kit)
            else:
                require(checkfile(marker).read_text()==SOURCE and not os.path.lexists(kit/"iceblock/.venv"),
                        "Unrecognized kit cache. Preserve the existing project records.")
                for name in [*files,".wheels"]:
                    dest=kit/name
                    require(dest.resolve()==dest and not dest.exists(),"An existing file blocks runtime restoration.")
                for name in [*files,".wheels","iceblock/.venv"]:
                    dest=kit/name
                    dest.parent.mkdir(exist_ok=True,mode=0o700,parents=True)
                    (temp/name).rename(dest)
                marker.unlink()
        finally:
            if temp.exists():
                shutil.rmtree(temp)
    require(checkfile(kit/".package").read_text()==SOURCE, "Unexpected private toolkit. Leave it intact and check the installation.")
    for name,digest in files.items():
        dest=kit/name
        require(dest.resolve()==dest and dest.is_file() and sha(checkfile(dest).read_bytes())==digest,
                "The private engine changed. Stop and verify the installation.")
    require((kit/"iceblock/.venv/bin/python").is_file(),"The private Python environment is missing.")
    return kit

class Coordinator:
    def __init__(self,root,source,state,save):
        self.data=root
        self.kit=prepare(root)
        self.source=source
        self.env=runtime_environment(root)
        self.state=state
        self.auth=state.setdefault("auth",{})
        self.save=save

    def process(self,program,args,stdin="",timeout=75):
        require(program in COMMANDS,"Unknown Frostbolt entry point.")
        try:
            with proof_tools.command_environment(self.env,program,args) as env:
                return subprocess.run([sys.executable,"-IB",self.kit/program,*map(str,args)], env=env,
                        cwd=self.source,input=stdin,text=True,capture_output=True,timeout=timeout)
        except (subprocess.SubprocessError,OSError):
            raise Refused("The local evidence process did not confirm completion. Check recovery before retrying.") from None

    def before_edit(self,job,worker):
        """Ask the pinned coordinator to repeat its own read-only drift check immediately before edits."""
        prepare(self.data)
        check = """import json, sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from coordinator import Workflow
from records import authorize
from state import job_for
from inventory import staged_issue, tree
root=Path.cwd()
db=Workflow(root,True)
try:
    s=db.load(sys.argv[2])
    auth=json.load(sys.stdin)
    authorize(s,auth)
    job=job_for(s,auth)
    ok=(s['phase'] in ('build','repair') and job['assignment']==sys.argv[3] and
         job['worker']==sys.argv[4] and job['state']=='attached')
    if ok:
        reason=db.stale(s)
        if not reason and not staged_issue(root,s['baseline']['source']):
            print('ready')
        elif reason:
            executable=str(Path(sys.executable).resolve(strict=True))
            earlier=s.get('anchors',{}).get('runner',{}).get(executable)
            if earlier and tree(executable)!=earlier:print('runtime_changed')
finally:
    db.db.close()
"""
        try:
            result=subprocess.run([sys.executable,"-IBc",check,str(self.kit/"frostbolt/lib"),self.state["task"],job,worker],
                    env=self.env,cwd=self.source,input=encode(self.auth),text=True,capture_output=True,timeout=65)
        except (subprocess.SubprocessError,OSError):
            raise Refused("Unable to recheck the approved plan. No files were replaced.") from None
        if result.returncode==0 and result.stdout.strip()=="runtime_changed":
            raise Refused("The Python runtime or its file metadata changed during the build. No files were replaced. Wait for any updates to finish, then revise the plan.")
        require(result.returncode==0 and result.stdout.strip()=="ready",
                "The checkout, approval or evidence changed during the build. No files were replaced. Review and revise.")

    def validate_feature(self,binding,names):
        project=binding.get("project","")
        key=binding["feature"]
        require(re.fullmatch("[a-f0-9]{64}",project),"The Iceblock project identity could not be verified.")
        claim=(self.kit/"iceblock").resolve(strict=True)/"profiles"/project/key/"claim.json"
        require(claim.resolve()==claim and checkfile(claim).is_file(),"Missing the feature's approved source list.")
        raw=json.loads(claim.read_bytes())
        require(set(names)<=set(raw.get("sources") or []),
                "This feature does not cover every selected file. Choose its exact source or omit Feature to use source checks alone.")
        require(raw.get("behavior")==binding.get("behavior") and binding==self.ice("scope",key),
                "The approved feature changed. Check the binding before starting.")
        return dict(id=key,behavior=raw["behavior"],exclusions=raw.get("exclusions",[]))

    def call(self,verb,*args):
        command=[verb]
        if verb not in ("begin","recover","brief","demo"):
            command.append(self.state["task"])
        p=self.process(COMMANDS[0],[*command,*args],encode(self.auth))
        if p.returncode:
            try:
                detail=json.loads(p.stderr).get("reason","")
            except (ValueError,AttributeError):
                detail=""
            # The helper's public refusal messages have no credentials.
            message = str(detail)[:520] or "The coordinator did not verify this operation. Inspect the current status."
            for secret in self.auth.values():
                if type(secret) is str:
                    message=message.replace(secret,"[private]")
            raise Refused(message)
        try:
            row=json.loads(p.stdout)
        except ValueError:
            raise Refused("The coordinator returned an unreadable acknowledgement.") from None
        if "auth" in row:
            self.auth.clear()
            self.auth.update(row.pop("auth"))
            self.state["task"]=row["id"]
        if "gate" in row:
            self.auth["gate"]=row.pop("gate")
        if "ticket" in row:
            self.auth["ticket"]=row.pop("ticket")
        if "phase" in row and "coordinator" in row:
            self.state["engine"]=row
        if verb not in ("status","recover","history","evidence","brief"):
            self.save()
        return row

    def ice(self,command,feature=None):
        require(command=="scope" and feature is None or (command in ("scope","review") and
                type(feature) is str and re.fullmatch("[a-z0-9][a-z0-9-]{0,62}",feature)),
                "Enter one exact approved Iceblock feature ID.")
        args=[command,self.source]+(["--feature",feature] if feature else [])+["--json"]
        p = self.process(COMMANDS[1],args,timeout=720 if command=="review" else 75)
        try:
            data=json.loads(p.stdout)
            require(p.returncode in (0,1,2) and type(data) is dict and data.get("project")==sha(os.fsencode(self.source))
                    and (feature is None or data.get("feature")==feature),"Iceblock could not verify this project binding.")
            return data
        except ValueError:
            raise Refused("Iceblock could not verify that checkout and feature. No profile was created.") from None


    def finite(self,feature):
        """Exercise an existing finite approval. The complete workflow still requires a native procedure."""
        require(re.fullmatch("[a-z0-9][a-z0-9-]{0,62}",feature),"An exact approved feature is required.")
        p=self.process(COMMANDS[2],["check",self.source,"--feature",feature,"--json"],timeout=1100)
        try:row=json.loads(p.stdout)
        except ValueError:row={}
        if (type(row) is not dict or row.get("project")!=sha(os.fsencode(self.source)) or
            row.get("feature")!=feature or row.get("outcome") not in ("TESTED","VIOLATION") or
            row.get("exit_code")!=p.returncode or p.returncode not in (0,1) or not row.get("receipt") or not row.get("seal_sha256")):
            return dict(outcome="INCONCLUSIVE",reason="The finite check did not return a current sealed example result.")
        return self.reread(feature,row)

    def reread(self,feature,row):
        # Reconstruct controls, results and source identity from Iceblock's archive.
        script="""import json,sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from engine.registry import approved,key
from engine.evidence import require,same
from workflow.judge import checker_record,derive
root=Path.cwd()
feature=sys.argv[2]
link=json.load(sys.stdin)
record=checker_record(key(root),feature,link)
snap,identity=approved(root,feature)
require(same(identity,record["identity"]) and same(snap.claim.data,record["claim"]),"Stale checker record")
tested,control=derive(record)
result=dict(link,examples=len(snap.claim.probes),controls=control["outcome"],
            violations=[w["id"] for w in tested["witnesses"]])
print(json.dumps(result))
"""
        link={k:row[k] for k in ("outcome","receipt","seal_sha256")}
        try:
            p=subprocess.run([sys.executable,"-IBc",script,str((self.kit/"iceblock").resolve()),feature],
                input=encode(link),text=True,cwd=self.source,env=self.env,capture_output=True,timeout=35)
            require(p.returncode==0,"Iceblock could not revalidate the example controls and current source identity.")
            return json.loads(p.stdout)
        except (ValueError,subprocess.SubprocessError,OSError):
            raise Refused("The approved feature check could not be reopened. No pass was recorded.") from None
