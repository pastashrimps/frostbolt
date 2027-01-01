"""Owner-only preview and enrollment of one existing Iceblock test entry. No shell or discovery execution."""
from __future__ import annotations
import json,os,re,secrets,subprocess,sys
from pathlib import Path
from . import project,workspace,proof_tools
from .kit import Coordinator,COMMANDS,sha
from .store import Refused,require,checkfile,encode,now

ACTIONS={"apple","test-setup","test-enable","test-discard","test-list"}
# Derive the published input schema without creating a live procedure or even a
# procedure folder. The official inspector must independently agree before pin.
_PREVIEW="""
from pathlib import Path
import json,sys
sys.path.insert(0,sys.argv[1])
from workflow import procedure as p
from engine import registry as reg
from engine.evidence import digest,encode
root=Path.cwd()
fid,spec=json.load(sys.stdin)
p.validate(spec)
head=p.commit_id(root)
bound=reg.approved(root,fid)[1]["review"] if fid in reg.read_index(root) else None
cmd=p.command(root,spec)
inputs=dict(root=str(root),project=reg.key(root),feature=fid,version=1,native=spec,
            runtime=str(Path(cmd[0]).resolve(strict=True)),files=reg.fingerprint(root,p.monitored(root,spec)),
            code=reg.fingerprint(p.KIT,p.code_files()),checked_feature=bound)
if len(encode(inputs))>=480000:sys.exit(2)
print(json.dumps(dict(inputs=inputs,fingerprint=digest(inputs),head=head,argv=cmd)))
"""

def checkout(flow,folder):
    root=project.owned_folder(flow.db.root,folder)
    project.verify_root(root)
    return Coordinator(flow.db.root,root,{},lambda:None)

def parse(text):
    header,*options=text.splitlines()
    fid=header.partition(" ")[2].strip()
    require(re.fullmatch("[a-z0-9][a-z0-9-]{0,62}",fid),"Give the test a short ID using lowercase letters, numbers or hyphens.")
    pairs={}
    for line in options:
        k,sep,v=line.strip().partition(":")
        k=k.strip().lower()
        require(sep and k in {"workspace","entry","minimum","report","protect","tools","runner","timeout"} and k not in pairs and v.strip(),
                "Supply Workspace, Entry and Minimum. Options include Report, Protect, Tools, Runner and Timeout.")
        pairs[k]=v.strip()
    require({"workspace","entry","minimum"}<=pairs.keys(),"Specify Workspace, Entry and Minimum.")
    entry=workspace.legal(pairs["entry"])
    suffix=Path(entry).suffix.casefold()
    runner=pairs.get("runner","python" if suffix==".py" else "node").lower()
    require(runner=="python" and suffix==".py" or runner=="node" and suffix in {".js",".cjs",".mjs"}
            or runner=="program" and suffix in {".sh",".zsh",".bash",".py",".js",".cjs",".mjs"},
            "Choose a trusted Python or Node test. Use Runner program for a reviewed executable script.")
    fmt=pairs.get("report","unittest" if runner=="python" else "counts").lower()
    require(fmt=="counts" or runner=="python" and fmt=="unittest","Use unittest with Python or counts with a reviewed script.")
    floor=pairs["minimum"]
    require(re.fullmatch(r"[1-9][0-9]{0,6}",floor),"Enter a positive minimum number of passing tests.")
    extra=[workspace.legal(n.strip()) for n in pairs["protect"].split(",")] if "protect" in pairs else []
    workspace.unique([entry,*extra])
    seconds=pairs.get("timeout","60")
    require(re.fullmatch("[1-9][0-9]{0,2}",seconds) and int(seconds)<=600,"Use a timeout of 1 to 600 seconds.")
    env={}
    if pairs.get("tools"):
        try:env=proof_tools.reviewed_environment([n.strip().lower() for n in pairs["tools"].split(",")])
        except (ValueError,OSError,subprocess.SubprocessError):
            raise Refused("Unsupported or unavailable tool. Use Frostbolt: tools to check the installation.") from None
    spec=dict(version=1,runner=runner,entry=entry,args=[],format=fmt,min_passed=int(floor),min_total=int(floor),
        max_skipped=0,timeout=int(seconds),protected=extra,test_globs=[],env=env)
    require(len(encode(spec).encode())<30000 and len(extra)<=256,"Use a smaller list of test inputs.")
    return pairs["workspace"],fid,spec

def procedure_path(core,fid):
    require(re.fullmatch("[a-z0-9][a-z0-9-]{0,62}",fid),"Invalid test ID.")
    pid=sha(os.fsencode(core.source))
    folder=core.kit/"iceblock/procedures"/pid/fid
    require(folder.resolve()==folder and not os.path.lexists(folder),
            "There is already a procedure or draft with this name. Nothing was overwritten. Use the existing registration or review its version in Iceblock.")
    return folder

def inspect(core,fid,spec):
    procedure_path(core,fid)
    try:proof_tools.verify_environment(spec["env"])
    except (ValueError,OSError,subprocess.SubprocessError):
        raise Refused("The reviewed tools changed. Request another preview.") from None
    spec={**spec,"env":{**spec["env"],"FROSTBOLT_CHECKOUT_ID":workspace.identity(core.source)}}
    names=[spec["entry"],*spec["protected"]]
    selected=set(workspace.discover(core.source)[0])
    require(set(names)<=selected,"The test or a protected file is missing, excluded or has different spelling. Choose an indexed, trusted test.")
    # Constant program, inert JSON. No test entry or project module is loaded.
    try:
        result=subprocess.run([sys.executable,"-IBc",_PREVIEW,str(core.kit/"iceblock")],input=encode([fid,spec]),
            text=True,env=core.env,cwd=core.source,timeout=60,capture_output=True)
        record=json.loads(result.stdout)
        require(result.returncode==0 and record["inputs"]["native"]==spec and
                record["inputs"]["files"]==workspace.fingerprint(core.source,names) and
                spec["env"]["FROSTBOLT_CHECKOUT_ID"]==workspace.identity(core.source),
                "The test changed during inspection. Request another preview.")
        return record
    except (OSError,subprocess.SubprocessError,ValueError,KeyError):
        raise Refused("Iceblock could not inspect that test. Check its runner, existing feature, project HEAD and all protected files. No test ran.") from None

def publish(core,record,reviewer):
    inputs=record["inputs"]
    fid=inputs["feature"]
    spec=inputs["native"]
    folder=procedure_path(core,fid)
    require(spec["env"]["FROSTBOLT_CHECKOUT_ID"]==workspace.identity(core.source),"The reviewed directory was replaced.")
    folder.mkdir(mode=0o700,parents=True,exist_ok=False)
    path=folder/"native.json"
    raw=encode(spec).encode()+b"\n"
    try:
        require(folder.resolve()==folder,"The Iceblock folder moved. Inspect the test again.")
        project.write(path,raw)
        response=core.process(COMMANDS[1],["inspect",core.source,"--feature",fid])
        label=json.loads(response.stdout)
        require(response.returncode==0 and label.get("fingerprint")==record["fingerprint"] and label.get("inputs")==inputs
                and label.get("previous_version") is None,"Iceblock did not confirm the reviewed inputs. No test was authorized.")
        response=core.process(COMMANDS[1],["pin",core.source,"--feature",fid,
            "--fingerprint",record["fingerprint"],"--reviewer",reviewer])
        approval=json.loads(response.stdout)
        require(response.returncode==0 and approval.get("review")==record["fingerprint"] and approval.get("feature")==fid
                and core.ice("scope",fid).get("native"),"Authorization could not be confirmed. Inspect the Iceblock record before trying again.")
        return approval["approval"]
    except Exception:
        # Never remove another person's draft, an approval or a potentially active review.
        if (not os.path.lexists(folder/"current.json") and not os.path.lexists(folder/"reviews") and
                folder.resolve()==folder and path.is_file() and checkfile(path).read_bytes()==raw):
            path.unlink()
            try:folder.rmdir()
            except OSError:pass
        raise

def inventory(core):
    ids=core.ice("scope").get("features")
    require(isinstance(ids,list),"Could not read reviewed procedures.")
    names,_,_=workspace.discover(core.source)
    candidates=[n for n in names if Path(n).suffix.lower() in (".py",".js",".cjs",".mjs",".sh",".zsh",".bash")
            and re.search(r"(?i)(^|[/._-])(tests?|checks?|specs?)([/._-]|$)",n)]
    lines=["**Iceblock · test discovery**","Registered IDs · "+(", ".join(ids) or "none"),
        "Possible entries by filename · "+str(len(candidates))+". No test was launched. Review the script and everything it imports."]
    for n in candidates[:30]:lines.append("• `"+n.replace("`","ˋ")+"`")
    if len(candidates)>30:lines.append("Showing the first 30. Enter an exact path from your folder.")
    lines.append("Use `Frostbolt: qa` with the folder path for automatic setup. For a recurring test, choose **In place → Advanced · register a recurring project test**.")
    return "\n\n".join(lines)

def display(item):
    layer=item["inputs"]
    spec=layer["native"]
    return "\n\n".join(["**Iceblock · review before enabling**",
        "No test ran. This procedure can run automatically as your account on later whole-project reviews, builds, diagnostics and retests here. Review the script, imported project code, dependencies and test counts. This is not a sandbox.",
        "```text\n"+layer["root"].replace("`","ˋ")+"\n"+encode(item["argv"]).replace("`","ˋ")+"\n"+spec["format"]+" · minimum "+str(spec["min_passed"])+
          " · no skips · "+str(spec["timeout"])+" seconds\n"+
          ("Reviewed tools\n"+"\n".join(k+" · "+v for k,v in spec["env"].items() if k!="FROSTBOLT_CHECKOUT_ID")+"\n"
           if spec["env"].get("FROSTBOLT_TOOL_SET") else "")+"Protected inputs\n"+"\n".join(k.replace("`","ˋ")+" · "+v for k,v in layer["files"].items())+"\n```",
        "Procedure fingerprint `"+item["fingerprint"]+"`",
        "Use the pane to confirm an independent review, or send `Frostbolt: test-enable "+item["id"]+
            " <reviewed fingerprint> <reviewer name>`. To cancel use `Frostbolt: test-discard "+item["id"]+"`."])

def handle(flow,text):
    op,_,rest=text.partition(" ")
    op=op.lower()
    db,sid=flow.db,flow.session
    with db.connect() as conn:
        item=db.pending_test(conn,sid)
    if op=="test-discard":
        require(item and rest==item["id"],"That test preview is missing or out of date.")
        db.test_preview(sid,None)
        return "Iceblock · discarded this preview. No approval was granted."
    if op=="apple":
        folder,*extra=rest.splitlines() or [""]
        require(folder.strip() and len(extra)<=1,"Use Frostbolt: apple followed by the project folder.")
        core=checkout(flow,folder.strip())
        args=[]
        if extra:
            key,_,name=extra[0].partition(":")
            require(key.lower()=="container" and name.strip(),"Add Container on its own line.")
            args=["--container",name.strip()]
        probe=core.kit/"iceblock/adapters/xcode/prepare.py"
        result=subprocess.run([sys.executable,"-IB",probe,"probe",core.source,*args],
            cwd=core.source,env=core.env,capture_output=True,timeout=40)
        require(result.returncode==0,"Iceblock could not inspect that Apple container.")
        info=json.loads(result.stdout)
        require(info["ran"] is False and info["selected"] is False,"Unexpected response from the project probe.")
        return "\n\n".join(["**Iceblock · Apple projects**",
          *[c["type"]+" · `"+c["container"].replace("`","ˋ")+"`" for c in info["candidates"][:40]],
          "Review the intended scheme and tests before enabling a procedure." if info["candidates"] else "No candidate at this level.",
          "This was a read-only probe. No build, simulation, test or approval was started."])
    if op=="test-list":
        require(rest and len(rest.splitlines())==1,"Use test-list followed by the exact trusted project folder.")
        return inventory(checkout(flow,rest.strip()))
    if op=="test-setup":
        folder,fid,spec=parse(text)
        core=checkout(flow,folder)
    else:
        match=re.fullmatch(r"([0-9a-f]{16}) ([0-9a-f]{64}) ([^\r\n]{1,128})",rest)
        require(op=="test-enable" and match and item and match[1]==item["id"]
            and secrets.compare_digest(match[2],item["fingerprint"]),"Use the current preview and exact independently reviewed fingerprint in its original chat.")
        reviewer=match[3].strip()
        require(reviewer and reviewer.isprintable() and not set("<>`")&set(reviewer) and reviewer.lower() not in
                ("reviewer","reviewer name","your name","frostbolt"),"Enter the actual reviewer’s identity.")
        layer=item["inputs"]
        core=checkout(flow,layer["root"])
        fid,spec=layer["feature"],layer["native"]
    with db.connect() as conn:
        opened=conn.execute("SELECT 1 FROM runs WHERE json_extract(public,'$.phase') IS NOT 'closed' AND "
            "(session=? OR json_extract(public,'$.project')=?) LIMIT 1",(sid,str(core.source))).fetchone()
    require(not opened,"Finish the open project in this chat or checkout before changing its test registrations.")
    record=inspect(core,fid,spec)
    if op=="test-setup":
        item=dict(**record,id=secrets.token_hex(8),created=now())
        db.test_preview(sid,item)
        return display(item)
    require(all(item[k]==v for k,v in record.items()),"The reviewed test, checkout or runtime changed. Prepare a new preview.")
    seal=publish(core,record,reviewer)
    db.test_preview(sid,None)
    return ("**Iceblock · registered "+fid+"**\n\nNo test has run yet. Start a whole-project review of the same trusted folder with **In place**. "
            "The native test runs automatically. A native pass alone leaves the independent feature open.\n\nApproval `"+seal+"`.")
