"""Isolated install, native API mount, drift protection, active-slot refusal and removal."""
from pathlib import Path
import json, os, shutil, sys, subprocess, tempfile, hashlib
BASE=Path(__file__).resolve().parents[1]

def run():
    assert Path.home().name.startswith("fb-install-check-") and Path.cwd()==Path.home()
    import hermes_bootstrap
    from hermes_constants import get_hermes_home
    H=get_hermes_home()
    assert H==Path.home()/".hermes"
    sys.path.insert(0,str(BASE))
    import manage
    from hermes_cli.web_server_dashboard import _discover_dashboard_plugins,_mount_one_plugin_api,_plugin_api_mount_lock
    from hermes_cli import config_backend
    from hermes_cli import plugins_cmd as pm
    from hermes_cli import plugins_activation
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from frostbolt.store import exclusive,Refused,Store
    cfg=H/"config.yaml"
    before=config_backend.read_config_doc_readonly(cfg)
    if "--managed" not in sys.argv:
        # Emulate only the external PM transaction in a profile without an actual Hermes installation.
        def admit(a,b,**kw):
            config_backend.write_config_keys(cfg,{"plugins.enabled":sorted(a),"plugins.disabled":sorted(b)})
        pm._admit_and_save_plugin_sets=admit
        plugins_activation.activate_plugin_now=lambda *a,**k:{"gateway_reloaded":False}
    found=H/"plugins/frostbolt"
    side=H/"desktop-plugins/frostbolt"
    idx=H/"plugin-data/frostbolt"
    def verify_refuses(reason):
        result = subprocess.run(
            [sys.executable, "-IB", BASE / "manage.py", "verify"], cwd=Path.home(),
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=45,
        )
        assert reason in result.stdout, (result.stdout, result.stderr)
        assert result.returncode != 0, (reason, "verify unexpectedly succeeded")

    verify_refuses("Package absent")
    assert not found.exists()
    found.mkdir()
    (found/"user-file").write_text("mine")
    verify_refuses("Unrecognized installation")
    try:manage.install()
    except RuntimeError:pass
    else:assert False
    assert (found/"user-file").read_text()=="mine"
    found.rename(H/"unrelated")
    manage.install()
    manage.inspect_install()
    manage.install()
    owner = idx / ".owner"
    retained = H / "saved-owner"
    owner.rename(retained)
    for state in ("missing", "foreign", "linked"):
        if state == "foreign":
            owner.write_text("another install")
        if state == "linked":
            owner.symlink_to(retained)
        for operation in (manage.inspect_install, manage.install, manage.refresh, manage.remove):
            try:
                operation()
            except (Refused, RuntimeError):
                pass
            else:
                raise AssertionError(f"{operation.__name__} accepted a {state} owner marker")
        assert found.is_dir() and side.is_dir() and retained.read_text() == manage.OWNER
        owner.unlink(missing_ok=True)
    retained.rename(owner)
    # A same-version reinstall must verify the retained environment before activation.
    from frostbolt.kit import Z3_BRIDGE, wheel_record, encode, sha
    private = idx / "kit/iceblock/.venv"
    bridge = private / Z3_BRIDGE
    original_bridge = bridge.read_bytes()
    stamp = idx / "kit/.wheels"
    original_stamp = stamp.read_bytes()
    changed = original_bridge + b"\n# local change\n"
    bridge.write_bytes(changed)
    for reason in ("environment drift", "existing solver package"):
        if reason == "existing solver package":
            stamp.write_text(sha(encode(dict(sorted(wheel_record(private).items()))).encode()))
        try:
            manage.install(activate=False)
        except RuntimeError as exc:
            assert reason in str(exc), str(exc)
        else:
            raise AssertionError("Accepted a modified verification environment.")
        assert bridge.read_bytes() == changed
    bridge.write_bytes(original_bridge)
    stamp.write_bytes(original_stamp)
    assert manage.selection()==(True,False)
    assert (found/"plugin.yaml").is_file() and (side/"plugin.js").is_file()
    assert (idx/"kit/iceblock/.venv/bin/python").is_file()
    # Emulate an earlier receipt-verified build and check a no-downtime package refresh.
    receipt=json.loads((found/manage.STAMP).read_text())
    for key in ("bridge.py","desktop/plugin.js"):
        target=found/key
        target.write_bytes(target.read_bytes()+b"\n")
        if key=="desktop/plugin.js": (side/"plugin.js").write_bytes(target.read_bytes())
        receipt["files"][key]=manage.digest(target)
    for key in ("workspace.py","access.py","qa.py","source_probe.py","ice_setup.py","trials.py","trial_runner.py","web_checks.cjs","cell.py","assist.py",
                "proof_runner.py","proof_tools.py","provers.py","contracts.py","verification.py","z3_link.py",
                "qa_lab.py","supplies.py","routes.py","setup_flow.py","case_review.py","qa-pytest.zip"):
        (found/key).unlink()
        del receipt["files"][key]
    (found/manage.STAMP).write_text(json.dumps(receipt))
    assert bridge.read_bytes()==(BASE/"frostbolt/z3_link.py").read_bytes()
    bridge.unlink()
    bridge.parent.rmdir()
    try:manage.install()
    except RuntimeError as exc:assert "environment drift" in str(exc),str(exc)
    else:raise AssertionError("A drifted private environment was changed.")
    assert not bridge.exists() and manage.read_mark(found)==receipt
    (idx/"kit/.wheels").write_text(sha(encode(dict(sorted(wheel_record(private).items()))).encode()))
    manage.install()
    assert bridge.read_bytes()==(BASE/"frostbolt/z3_link.py").read_bytes()
    manage.inspect_install()
    print("PASS · 1.2 private kit migration and changed-cache refusal")
    assert manage.read_mark(found)==manage.check_source()
    assert (side/"plugin.js").read_bytes()==(BASE/"frostbolt/desktop/plugin.js").read_bytes()
    check=config_backend.read_config_doc_readonly(cfg)
    assert check["platform_toolsets"]==before["platform_toolsets"]
    assert check["agent"]==before["agent"] and check.get("delegation")==before.get("delegation")
    assert set(check["plugins"]["enabled"])==set(before["plugins"]["enabled"])|{"frostbolt"}
    rows=_discover_dashboard_plugins([(H/"plugins",'user')])
    plugin=next(x for x in rows if x['name']=='frostbolt')
    app=FastAPI()
    with _plugin_api_mount_lock:
        assert not _mount_one_plugin_api(app,plugin,set(),set())
        assert _mount_one_plugin_api(app,plugin,{"frostbolt"},set())
    db=Store(H)
    sess="alpha"
    view=dict(id="demo",phase="research",goal="synthetic",job="job1",running=True)
    for nested in (False, True):
        active = dict(launched=True, terminal=False)
        state = dict(consult=active) if nested else active
        db.save(sess, view, dict(active=state))
        assert manage.still_running(idx)
        active["terminal"] = True
        db.save(sess, view, dict(active=state))
        assert not manage.still_running(idx)
    db.save(sess,view,dict(auth={"writer":"must stay private"}))
    original=manage.read_mark(found)
    marker=json.loads(json.dumps(original))
    measuring=found/"measure.py"
    before_bytes=measuring.read_bytes()
    measuring.write_bytes(before_bytes+b"\n")
    marker["files"]["measure.py"]=manage.digest(measuring)
    (found/manage.STAMP).write_text(json.dumps(marker))
    try:manage.refresh()
    except RuntimeError as e:assert "open Frostbolt" in str(e),str(e)
    else:raise AssertionError("Open checker unexpectedly replaced")
    assert measuring.read_bytes()==before_bytes+b"\n"
    measuring.write_bytes(before_bytes)
    (found/manage.STAMP).write_text(json.dumps(original))
    with TestClient(app) as client:
        url="/api/plugins/frostbolt/"
        response=client.get(url+'state',params={'session':sess})
        assert response.status_code==200 and "must stay private" not in response.text
        assert response.json()["run"]["interrupted"]
        assert client.get(url+'state',params={'session':'beta'}).json()["run"] is None
        post=dict(session=sess,run="demo",job="job1",op="pause")
        assert client.post(url+'control',json=post).status_code==409
        with exclusive(idx):
            assert client.post(url+'control',json={**post,"op":"approve"}).status_code==409
            assert client.post(url+'control',json={**post,"session":"wrong"}).status_code==409
            assert client.post(url+'control',json={**post,"job":"stale"}).status_code==409
            assert client.post(url+'control',json=post).status_code==200
            assert client.post(url+'control',json=post).status_code==409
            try:manage.remove()
            except Refused:pass
            else:assert False
    assert found.is_dir()
    view.update(phase="closed",running=False,job="")
    db.save(sess,view,dict())
    (found/"unfamiliar").touch()
    try:manage.refresh()
    except RuntimeError:pass
    else:assert False
    try:manage.remove()
    except RuntimeError:pass
    else:assert False
    (found/"unfamiliar").unlink()
    config_backend.write_config_keys(cfg,{
        "platform_toolsets.cli":["hermes-cli","frostbolt"],
        "known_plugin_toolsets.cli":["native-agents","frostbolt"],
        "known_plugin_toolsets.slack":["frostbolt"]})
    manage.remove()
    known=config_backend.read_config_doc_readonly(cfg)["known_plugin_toolsets"]
    assert known["cli"]==["native-agents"] and known["slack"]==["frostbolt"]
    before["known_plugin_toolsets"]=known
    assert not (idx/"kit/iceblock/.venv").exists() and not (idx/"kit/frostbolt/bin/frostbolt").exists()
    assert not found.exists() and not side.exists() and (H/"unrelated/user-file").read_text()=="mine"
    assert manage.selection()==(False,False) and db.snapshot(sess)["run"]["phase"]=="closed"
    after=config_backend.read_config_doc_readonly(cfg)
    assert after==before,(sorted(k for k in after if after.get(k)!=before.get(k)))
    manage.install()
    assert db.snapshot(sess)["run"]["phase"]=="closed"
    manage.remove()
    print("PASS · isolated install, API and controls, collisions, live lock, owned copy removal, unchanged settings and reinstallation.")

if __name__=="__main__":
    if "--inside" in sys.argv:run()
    else:
        with tempfile.TemporaryDirectory(prefix="fb-install-check-") as tmp:
            root=Path(tmp).resolve()
            H=root/".hermes"
            (H/"plugins").mkdir(parents=True);(root/"tmp").mkdir()
            (H/"config.yaml").write_text("""model:
  provider: omlx
  default: local-test
  api_mode: chat_completions
agent:
  max_turns: 20
delegation:
  backend: native_agents
platform_toolsets:
  cli: [hermes-cli]
  slack: [web]
plugins:
  enabled: [advanced-delegation, native-agents]
  disabled: []
""")
            env=dict(HOME=str(root),HERMES_HOME=str(H),PATH="/usr/bin:/bin:/opt/homebrew/bin",
               TMPDIR=str(root/"tmp"),HERMES_INSTALL_STATE_DIR=str(root/"test-state"),HERMES_KANBAN_HOME=str(root/"kanban"),
               GIT_CONFIG_NOSYSTEM="1",LANG="en_US.UTF-8",UV_OFFLINE="1",PIP_NO_INDEX="1")
            if "--managed" in sys.argv:
                env.pop("HERMES_INSTALL_STATE_DIR",None)
                # APFS copies of the existing installer inputs avoid a second full runtime download.
                active=Path(sys.prefix)
                real=active.parents[4]
                assert active.name=="venv" and real.name==".hermes"
                from pm.paths import repo_root
                from pm.environments import install_key
                owner=install_key(repo_root())
                previous=active.parents[2]
                rt=H/"installs"/owner
                rt.mkdir(parents=True)
                (H/"tools").mkdir()
                facts=json.loads((real/"tools/facts.json").read_text())
                facts["packages"]={k:v for k,v in facts["packages"].items() if k in ("python","uv")}
                def clone(src,dst):
                    subprocess.run(["/bin/cp","-cR",src,dst],check=True)
                for item in facts["packages"].values():
                    item["owners"]=[owner]
                    clone(real/"tools"/item["entry"],H/"tools"/item["entry"])
                (H/"tools/facts.json").write_text(json.dumps(facts))
                (rt/"environments").mkdir()
                clone(active.parent,rt/"environments"/active.parent.name)
                (rt/"facts.json").write_text((previous/"facts.json").read_text().replace(str(previous),str(rt)))
                clone(previous/"pm-runtime",rt/"pm-runtime")
            code=subprocess.run([sys.executable,"-IBu",str(Path(__file__).resolve()),"--inside",*sys.argv[1:]],
                     cwd=root,env=env,timeout=160).returncode
            sys.exit(code)
