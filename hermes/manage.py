"""Install or remove one checked Hermes package. No unrelated profile files or app code."""
from __future__ import annotations
from pathlib import Path
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile

BASE=Path(__file__).resolve().parent
NAME="frostbolt"
USER=Path.home().resolve()
HOME=USER/".hermes"
SOURCE=BASE/NAME
PLUGINS=HOME/"plugins"
PKG=PLUGINS/NAME
DESK=HOME/"desktop-plugins"
SIDE=DESK/NAME
ROOT=HOME/"plugin-data"/NAME
STAMP=".frostbolt-package.json"
OWNER="frostbolt-hermes-local-0.6"

def check(ok,why):
    if not ok:
        raise RuntimeError(why)

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def files(root):
    result={}
    for p in sorted(root.rglob("*")):
        check(not p.is_symlink(),"Refusing a linked plugin path.")
        if p.is_dir() or p.name in (".DS_Store",STAMP) or p.suffix==".pyc" and "__pycache__" in p.parts:
            continue
        check(p.is_file(),"Unexpected file type in the package.")
        result[str(p.relative_to(root))]=digest(p)
    return result

def check_source():
    expected=json.loads((BASE/"package.json").read_text())
    check(expected.get("owner")==OWNER and expected["files"]==files(SOURCE),
          "The package contents changed. Use the complete local release.")
    return expected

def read_mark(root):
    p=root/STAMP
    if not p.is_file() or p.is_symlink():
        return None
    mark=json.loads(p.read_text())
    return mark if mark.get("owner")==OWNER else None

def load(*,removing=False):
    os.environ["HERMES_HOME"]=str(HOME)
    sys.path.insert(0,str(BASE))
    if (HOME/"hermes-agent/hermes_cli").is_dir():
        sys.path.insert(0,str(HOME/"hermes-agent"))
    import hermes_bootstrap  # noqa: F401 - initialize the installed Hermes environment
    from hermes_constants import get_hermes_home
    from hermes_cli.desktop_plugin_halves import materialize_desktop_half, read_package_marker
    check(Path(get_hermes_home()).resolve()==HOME,"Select the default local Hermes profile.")
    if not removing:
        from pathspec import GitIgnoreSpec
        check(hasattr(GitIgnoreSpec,"check_file"),"This Hermes build needs the bundled ignore-file reader.")
        from hermes_cli.plugins_context import PluginContext
        from agent.subagent_lifecycle import SubagentLifecycleService
        for attr in ("register_middleware","register_hook","subagent_lifecycle","register_tool"):
            check(hasattr(PluginContext,attr),"Missing Hermes plugin capability · "+attr)
        for attr in ("launch","wait","result","steer","cancel"):
            check(hasattr(SubagentLifecycleService,attr),"Missing Hermes worker capability · "+attr)
    for p in (HOME,HOME/"config.yaml",PLUGINS,DESK,ROOT,PKG,SIDE):
        check(p.resolve()==p, "A linked install path needs manual review.")
    check(HOME.is_dir() and (HOME/"config.yaml").is_file(),"Open your default Hermes profile first.")
    return materialize_desktop_half,read_package_marker

def selection():
    from pm.plugins_state import read_home_selection
    sel=(read_home_selection(HOME) or {}).get("plugins",{})
    return NAME in (sel.get("enabled") or []),NAME in (sel.get("disabled") or [])

def enabled(on):
    from hermes_cli import plugins_cmd as pm
    from pm.plugins_state import read_home_selection
    if on:
        pm._activate_key(NAME,enable=True)
        check(selection()==(True,False),"Hermes did not enable the plugin.")
        from hermes_cli.plugins_activation import activate_plugin_now
        result=activate_plugin_now(NAME,in_process=False)
        print("Hermes profile enabled. Gateway acknowledged activation." if result["gateway_reloaded"] else
              "Hermes profile enabled. Open a fresh chat after relaunching Hermes if a host was already running.")
    else:
        with pm._selection_lock():
            expected=pm._plugin_selection_version()
            cfg=(read_home_selection(HOME) or {}).get("plugins",{})
            a,b=(set(cfg.get(k) or ()) for k in ("enabled","disabled"))
            if NAME in a|b:
                pm._admit_and_save_plugin_sets(a-{NAME},b-{NAME},expected_config=expected,settled=(NAME,))
        check(selection()==(False,False),"Hermes did not retire the package selection.")
        # Only clean up the tool if a later native UI toggle also saved that exact tool name.
        from hermes_cli.config_backend import read_config_doc_readonly, write_config_keys
        config=HOME/"config.yaml"
        doc=read_config_doc_readonly(config) or {}
        sheets=doc.get("platform_toolsets",{})
        updates={"platform_toolsets."+key:[x for x in val if x!=NAME] for key,val in sheets.items()
                 if isinstance(val,list) and NAME in val and isinstance(key,str) and key.isidentifier()}
        # Forget only a saved on-selection on these platforms. A deliberate
        # opt-out on another platform remains untouched across reinstalls.
        for key,val in (doc.get("known_plugin_toolsets") or {}).items():
            if "platform_toolsets."+str(key) in updates and isinstance(val,list) and NAME in val:
                updates["known_plugin_toolsets."+key]=[x for x in val if x!=NAME]
        if updates:
            write_config_keys(config,updates)

def check_data_owner():
    from frostbolt.store import checkfile
    marker = checkfile(ROOT / ".owner")
    check(ROOT.is_dir() and ROOT.stat().st_uid == os.getuid() and
          marker.is_file() and marker.read_text() == OWNER,
          "Unrecognized Frostbolt data folder. Preserve it before continuing.")


def still_running(root):
    from frostbolt.store import checkfile
    ledger = checkfile(root / "desk.sqlite3")
    if not ledger.exists():
        return False
    with sqlite3.connect(ledger.as_uri() + "?mode=ro", uri=True) as db:
        # Only the worker flags are needed. Keep project details out of the installer.
        flags = db.execute("""
            SELECT json_extract(private, '$.active.launched'),
                   json_extract(private, '$.active.terminal'),
                   json_extract(private, '$.active.consult.launched'),
                   json_extract(private, '$.active.consult.terminal')
              FROM runs
        """)
        return any((started and not done) or (helper and not ended)
                   for started, done, helper, ended in flags)


def check_side(read):
    if not SIDE.exists():
        return
    marker=read(SIDE)
    check(marker and marker.get("package")==NAME and marker.get("source")==str(PKG/"desktop"),
        "An independent Desktop plugin has the same name. It was left in place.")
    actual=files(SIDE)
    actual.pop(".hermes-package.json",None)
    check(actual==files(PKG/"desktop"),"The Desktop copy has local changes. It was left in place.")

def install(activate=True):
    manifest=check_source()
    publish,read=load()
    from frostbolt.store import home_data, exclusive
    from frostbolt.kit import prepare
    own=read_mark(PKG)
    check(not PKG.exists() or own is not None, "A different Frostbolt plugin is already present. Nothing was replaced.")
    if own:
        check(own["files"]==files(PKG),"The installed files have local changes. Preserve them before upgrading.")
        if own["files"]!=manifest["files"]:
            return refresh()
    check(not SIDE.exists() or own,"An existing Desktop plugin has this name.")
    check_side(read)
    if not own:
        check(selection()==(False,False),"Hermes already has a Frostbolt preference without this package. Review it first.")
    if ROOT.exists():
        check_data_owner()
    PLUGINS.mkdir(exist_ok=True,mode=0o700)
    DESK.mkdir(exist_ok=True,mode=0o700)
    root=home_data(HOME)
    if not (root/".owner").exists():
        (root/".owner").write_text(OWNER)
    with exclusive(root):
        prepare(root)
        # Always verify retained environments, even if the bridge already exists.
        # A legacy kit may also need a one-time migration while idle.
        from frostbolt.kit import Z3_BRIDGE
        if not os.path.lexists(root/"kit/iceblock/.venv"/Z3_BRIDGE):
            check(not still_running(root),"An active worker is using this verification environment.")
        with tempfile.TemporaryDirectory(dir=HOME,prefix=".fb-kit-") as folder:
            migrate_solver(root/"kit",{},Path(folder))
        if not own:
            stage=Path(tempfile.mkdtemp(prefix=".fb-install-",dir=HOME))
            try:
                for name in manifest["files"]:
                    d=stage/name
                    d.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
                    shutil.copy2(SOURCE/name,d)
                check(files(stage)==manifest["files"],"The staged files do not match the package.")
                (stage/STAMP).write_text(json.dumps(manifest,sort_keys=True))
                check(not PKG.exists(),"A plugin appeared during installation. No overwrite.")
                stage.rename(PKG)
            finally:
                if stage.exists():shutil.rmtree(stage)
        publish(PKG,DESK,NAME)
        check(SIDE.is_dir(),"The Desktop portion did not materialize.")
        check_side(read)
    print("Verified the Python package, Desktop copy and private Frostbolt 0.6.0 toolkit.")
    if activate:
        enabled(True)
    print("Enable the combined Frostbolt switch in the main Plugins inventory of your default local profile.")

def migrate_solver(kit, originals, backup):
    """Extend a matching private venv once. The pinned 0.6 files are never edited."""
    from frostbolt.kit import Z3_BRIDGE,include_solver,sha,encode,wheel_record
    from frostbolt.store import checkfile
    cache=kit/"iceblock/.venv"
    bridge=cache/Z3_BRIDGE
    stamp=checkfile(kit/".wheels")
    def seal():
        return sha(encode(dict(sorted(wheel_record(cache).items()))).encode())
    check(cache.resolve()==cache and stamp.read_text()==seal(),"Private environment drift. Nothing was upgraded.")
    if os.path.lexists(bridge):
        check(bridge.resolve()==bridge and digest(checkfile(bridge))==digest(SOURCE/"z3_link.py"),
              "An existing solver package must be preserved.")
        return
    originals[stamp]=stamp.read_bytes()
    include_solver(cache)
    originals[bridge]=None
    new=backup/"private-receipt"
    try:
        new.write_text(seal())
        new.chmod(0o600)
        os.replace(new,stamp)
    except BaseException:
        if bridge.is_file() and not bridge.is_symlink() and digest(bridge)==digest(SOURCE/"z3_link.py"):
            bridge.unlink()
            bridge.parent.rmdir()
        raise


def refresh():
    """Update a receipt-verified adapter in place without touching the engine or profile selection."""
    manifest=check_source()
    publish,read=load()
    from frostbolt.store import exclusive,checkfile
    from frostbolt.kit import prepare
    check_data_owner()
    with exclusive(ROOT):
        check(not still_running(ROOT),"Stop or recover the active worker first.")
        old=read_mark(PKG)
        check(old and old.get("files")==files(PKG),"No matching original installation. No changes made.")
        additions={"workspace.py","access.py","qa.py","source_probe.py","ice_setup.py","cell.py","web_checks.cjs","type_checks.cjs","trials.py","trial_runner.py","assist.py",
                   "proof_tools.py","z3_link.py","verification.py","provers.py","contracts.py","proof_runner.py",
                   "qa_lab.py","supplies.py","routes.py","setup_flow.py","case_review.py","qa-pytest.zip",
                   "procedures.py","procedure_entry.py","procedure_runtime.py","requirements.py","pricing.py","source_rules.py"}
        new=set(manifest["files"])-set(old["files"])
        check(set(old["files"])<=set(manifest["files"]) and new<=additions,"New package layout. Use a reviewed upgrade.")
        diffs=[k for k,v in manifest["files"].items() if v!=old["files"].get(k)]
        if (additions | {"measure.py"}) & set(diffs) and (ROOT/"desk.sqlite3").is_file():
            with sqlite3.connect((ROOT/"desk.sqlite3").as_uri()+"?mode=ro",uri=True) as db:
                opened=db.execute("SELECT count(*) FROM runs WHERE json_extract(public,'$.phase') IS NOT 'closed'").fetchone()[0]
            check(not opened,"Finish or stop open Frostbolt projects before this update. Their plans rely on the current checker.")
        check(all(k in additions or k in {"bridge.py","roles.py","project.py","measure.py","kit.py","store.py","workflow.py",
                        "desktop/plugin.js","dashboard/plugin_api.py","plugin.yaml","dashboard/manifest.json","__init__.py"}
                  for k in diffs),"The toolkit or dependencies changed. Use a reviewed upgrade.")
        check_side(read)
        prepare(ROOT)
        with tempfile.TemporaryDirectory(dir=HOME,prefix=".fb-refresh-") as tmp:
            tmp=Path(tmp)
            original={}
            def replace(path,content,i):
                f=tmp/str(i)
                with f.open("xb") as output:output.write(content)
                os.chmod(f,path.stat().st_mode & 0o777)
                os.replace(f,path)
            try:
                migrate_solver(ROOT/"kit",original,tmp)
                for i,key in enumerate([*diffs,STAMP]):
                    path=checkfile(PKG/key)
                    if key in new:
                        check(not os.path.lexists(path),"A new module would overwrite an existing path.")
                        with path.open("xb") as output:
                            original[path]=None
                            os.fchmod(output.fileno(),0o600)
                            output.write((SOURCE/key).read_bytes())
                        continue
                    original[path]=path.read_bytes()
                    if key!=STAMP:check(digest(path)==old["files"][key],"Installed plugin changed while updating.")
                    replace(path,(SOURCE/key).read_bytes() if key!=STAMP else json.dumps(manifest,sort_keys=True).encode(),i)
                check(files(PKG)==manifest["files"],"The adapter update did not match the local package.")
                publish(PKG,DESK,NAME)
                check(SIDE.is_dir(),"Desktop copy is missing.")
                check_side(read)
            except Exception:
                for i,(path,content) in enumerate(original.items()):
                    if content is None:
                        if path.is_relative_to(ROOT/"kit"):
                            if path.is_file() and not path.is_symlink() and digest(path)==digest(SOURCE/"z3_link.py"):
                                path.unlink()
                                path.parent.rmdir()
                        elif path.is_file() and not path.is_symlink() and digest(path)==manifest["files"][path.name]:
                            path.unlink()
                    else:
                        replace(path,content,"rollback-"+str(i))
                publish(PKG,DESK,NAME)
                raise
    print("Checked engine and refreshed",len(diffs),"plugin files. Profile selection is unchanged.")
    if selection()==(True,False):
        from hermes_cli.plugins_activation import activate_plugin_now
        result=activate_plugin_now(NAME,in_process=False)
        activation=result.get("activation") or {}
        print("Gateway acknowledged",bool(result.get("gateway_reloaded")),"Dashboard API refreshed",
              NAME in (activation.get("live_now") or {}).get("dashboard_apis",[]))
        if result.get("restart_required") or result.get("backend_error") or activation.get("load_error"):
            print("Reopen Hermes before starting another project.")

def remove():
    _,read=load(removing=True)
    if not PKG.exists():
        print("This copy of Frostbolt is already absent. Stored projects were left intact.")
        return
    own=read_mark(PKG)
    check(own and own["files"]==files(PKG),"The installed plugin is unrecognized or changed. No files were removed.")
    check_side(read)
    check_data_owner()
    from frostbolt.store import exclusive
    with exclusive(ROOT):
        check(not still_running(ROOT),"An assignment is unconfirmed. Stop and recover that handoff before uninstalling.")
        enabled(False)
        # Move only this verified package and its managed copy out of discovery before removal.
        retired=Path(tempfile.mkdtemp(prefix=".fb-retire-",dir=HOME))
        try:
            PKG.rename(retired/"package")
            if SIDE.exists():
                try:SIDE.rename(retired/"desktop")
                except FileNotFoundError:pass
        except Exception:
            if (retired/"package").exists() and not PKG.exists():
                (retired/"package").rename(PKG)
            raise
        shutil.rmtree(retired)
        # Preserve engine file identities across any pending owner decision or approved feature.
        retired_cache=False
        try:
            from frostbolt.kit import retire_cache
            pending=False
            if (ROOT/"desk.sqlite3").is_file():
                with sqlite3.connect((ROOT/"desk.sqlite3").as_uri()+"?mode=ro",uri=True) as db:
                    pending=bool(db.execute("SELECT 1 FROM runs WHERE json_extract(public,'$.phase')!='closed' LIMIT 1").fetchone())
            if not pending:retired_cache=retire_cache(ROOT)
        except Exception:
            retired_cache=False
    print("Frostbolt removed from Hermes. Restart Hermes to unload any already open host.")
    print("Generated engine and private Python cache removed." if retired_cache else
          "Kept the private toolkit for pending work, custom checks or changed files.")
    print("Your local project records and Iceblock evidence remain at",ROOT)
    print("Accepted projects remain in your chosen project folder or ~/Frostbolt Projects.")

def inspect_install():
    _,read=load()
    mark=read_mark(PKG)
    check(mark, "Package absent" if not PKG.exists() else "Unrecognized installation")
    check_data_owner()
    check(mark["files"]==files(PKG),"The installed files differ from the installation receipt.")
    check(SIDE.is_dir(),"The managed Desktop copy is missing.")
    check_side(read)
    print("Verified installed files",len(mark["files"]))
    check(mark==check_source(),"The backup folder and installed plugin are different releases.")
    from frostbolt.kit import release_files, SOURCE as SOURCE_HASH, wheel_record, encode, sha, Z3_BRIDGE
    from frostbolt.store import checkfile
    cache=ROOT/"kit"
    check(cache.resolve()==cache and checkfile(cache/".package").read_text()==SOURCE_HASH,
          "The installed private kit could not be verified.")
    for name,expected in release_files().items():
        entry=cache/name
        check(entry.resolve()==entry and digest(checkfile(entry))==expected,"A private toolkit file changed.")
    venv=cache/"iceblock/.venv"
    check(venv.resolve()==venv and (venv/"bin/python").is_file()
            and sha(encode(dict(sorted(wheel_record(venv).items()))).encode())==checkfile(cache/".wheels").read_text(),
            "The private Python environment changed. Preserve the existing profile and review the toolkit.")
    bridge=venv/Z3_BRIDGE
    check(bridge.resolve()==bridge and digest(checkfile(bridge))==digest(SOURCE/"z3_link.py"),
            "The private solver bridge changed. Check the installed package.")
    print("Private coordinator, Iceblock, six guides and verification environment match the installation.")
    print("Default Python plugin enabled",selection()==(True,False))
    print("Managed Desktop copy present. Check the Desktop preference inside Hermes.")
    print("Worker unconfirmed",still_running(ROOT))
    return True


def inspect_adapters(root):
    """An offline rehearsal with fixed, synthetic inputs. No model, project, settings or registrations."""
    from types import SimpleNamespace
    from frostbolt import trials, verification

    print("Checking isolated runtimes with built-in samples. No project is opened.", flush=True)
    samples = [
        ("main.py", "def twice(x): return x * 2", dict(call="twice", args=[3], expect=6)),
        ("calc.js", "function twice(x){return x*2;}", dict(call="twice", args=[3], expect=6)),
        ("calc.ts", "export function twice(x:number): number{return x*2;}", dict(call="twice", args=[3], expect=6)),
        ("list.json", '{"count":6}', dict(pointer="/count", expect=6)),
        ("items.jsonl", '{"id":6}', dict(pointer="/0/id", expect=6)),
        ("app.toml", "count = 6", dict(pointer="/count", expect=6)),
        ("items.csv", "name,count\nBooks,6\n", dict(row=0, column="count", expect="6")),
        ("README.md", "# Books\n", dict(heading="Books")),
        ("index.html", '<!doctype html><title>Sample</title><button>Show books</button><p>Empty</p>'
         '<script>document.querySelector("button").onclick=()=>document.querySelector("p").textContent="Books"</script>',
         dict(steps=[["click", "@Show books"]], check=["text", "p"], expect="Books")),
    ]
    contents = {name: source for name, source, _ in samples}
    cases = [dict(id="probe-"+str(i), **trials.validate(
        dict(file=name, basis="Sample", **spec), "Sample", set(contents), list(contents)
    )) for i, (name, _, spec) in enumerate(samples)]
    with tempfile.TemporaryDirectory(prefix="frostbolt-check-") as temp:
        session = SimpleNamespace(
            core=SimpleNamespace(data=root),
            s=dict(review=temp, suite=dict(targets=list(contents), sha256=trials.digest(cases))),
        )
        result = trials.execute(session, dict(cases=cases), contents, trials.digest(contents))
    ready = []
    gaps = []
    for case, row in zip(cases, result["checks"], strict=True):
        label = trials.KINDS[case["kind"]]
        if row["status"] == "TESTED":
            ready.append(label)
        else:
            gaps.append(label+" · "+row["reason"])
    print("Verified sample checks", str(len(ready))+"/"+str(len(cases)), "·", ", ".join(ready))
    for gap in gaps:
        print("Unavailable or uncertain ·", gap)
    with tempfile.TemporaryDirectory(prefix="frostbolt-proofs-") as temp:
        formal=verification.health(root,temp)
    print("Property and proof controls",str(sum(formal.values()))+"/"+str(len(formal)),
          "·",", ".join(name+" "+("passed" if ok else "inconclusive") for name,ok in formal.items()))
    print("These checks apply to the local tools. Each project needs its own examples and proof scope.")
    return not gaps and all(formal.values())


if __name__=="__main__":
    os.umask(0o077)
    try:
        task=sys.argv[1] if len(sys.argv)==2 else ""
        check(task in ("install","remove","refresh","verify"),"Choose install, remove, refresh or verify.")
        if task=="install":install()
        elif task=="remove":remove()
        elif task=="refresh":refresh()
        else:
            inspect_install()
            if not inspect_adapters(ROOT):
                sys.exit("The package matches. Some isolated checks are unavailable. See the results above.")
    except Exception as exc:
        print("Frostbolt setup stopped.",type(exc).__name__)
        if type(exc) is RuntimeError or type(exc).__name__=="Refused":print(str(exc)[:500])
        else:print("Check the Hermes environment and the profile's plugin settings. No project was launched.")
        sys.exit(1)
