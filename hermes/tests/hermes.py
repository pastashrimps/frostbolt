"""Disposable Hermes integration check. Offline by default. Loopback-only synthetic fixture with --local."""
from pathlib import Path
import os, json, sys, shutil, time, tempfile, subprocess
HERE=Path(__file__).resolve().parent
PKG=HERE.parent/"frostbolt"
LIVE="--local" in sys.argv
LAYOUT="--layout" in sys.argv
WEB="--web" in sys.argv or LAYOUT
SEED="--seed-regression" in sys.argv
LEAN="--lean" in sys.argv
PROOF="--proof" in sys.argv
FREIGHT="--freight" in sys.argv
PILOT="--autopilot" in sys.argv or WEB or LEAN or PROOF or FREIGHT
assert not FREIGHT or not (WEB or LEAN or PROOF or SEED)
assert not LEAN or LIVE and not WEB and not SEED
assert not PROOF or not WEB and not LEAN
assert not WEB or LIVE
assert not SEED or (LIVE and PILOT and not WEB)
SESSION_MODEL=next((x.partition("=")[2] for x in sys.argv if x.startswith("--session-model=")), "")
assert not SESSION_MODEL or (LIVE and 0<len(SESSION_MODEL)<200 and all(c.isalnum() or c in "-._" for c in SESSION_MODEL))
TRUSTED="--trusted" in sys.argv
MANY="--many" in sys.argv or TRUSTED
WIDE="--project" in sys.argv or MANY
SURFACE="cli" if "--cli" in sys.argv else "desktop"
# Only the synthetic project below can be sent to the model.
GOAL="start web Build one self-contained accessible HTML page called My books. Show an Add book button that adds a new numbered book to an initially empty list. Use inline JavaScript and CSS. Do not access the network.\nExpect: Add book"
# This constant runs in the temporary host only. Read data, never import generated code.
CHECK_LABELS = """import json,unittest
from pathlib import Path
class Cards(unittest.TestCase):
    pass
def case(number):
    def check(self):
        actual=json.loads(Path(f'cards/book-{number}.json').read_text())
        self.assertEqual(actual,{'id':number,'label':'Add book'})
    return check
for n in range(1,9):
    setattr(Cards,'test_card_'+str(n),case(n))
unittest.main()
"""

def launch():
    real=Path.home()/".hermes"
    model,token="offline","dummy"
    default_model=model
    if LIVE:
        import yaml
        modelcfg=yaml.safe_load((real/"config.yaml").read_text())["model"]
        key="HERMES_CUSTOM_OMLX_API_KEY"
        assert modelcfg["provider"]=="omlx" and modelcfg["key_env"]==key
        assert modelcfg["base_url"].rstrip("/") in ("http://localhost:8000/v1","http://127.0.0.1:8000/v1")
        default_model=modelcfg["default"]
        model=SESSION_MODEL or default_model
        token=next(x.partition("=")[2].strip().strip("\"'") for x in (real/".env").read_text().splitlines() if x.startswith(key+"="))
        assert token and token.isascii()
    with tempfile.TemporaryDirectory(prefix="frostbolt-host-") as tmp:
        root=Path(tmp).resolve()
        home=root/".hermes"
        for path in (root/"exercise",root/"tmp",home/"plugins"):
            path.mkdir(parents=True,mode=0o700)
        names=["frostbolt"]
        for p in ("native-agents","advanced-delegation"):
            source=real/"plugins"/p
            if source.is_dir():
                shutil.copytree(source,home/"plugins"/p,ignore=shutil.ignore_patterns("__pycache__",".env",".git","*.db","*.sqlite*"))
                names.append(p)
        shutil.copytree(real/"plugins/frostbolt" if "--installed" in sys.argv else PKG,home/"plugins/frostbolt")
        # Keep the saved default in this disposable config, even when the conversation
        # selects another already-loaded local model. Workers should inherit that chat.
        config=dict(model=dict(default=default_model,provider="omlx",base_url="http://127.0.0.1:8000/v1",api_mode="chat_completions"),
            platform_toolsets={"cli":["hermes-cli"]},plugins=dict(enabled=names),
            delegation=dict(backend="native_agents",fallback_providers=[],max_iterations=32 if WIDE or PILOT else 6),
            memory=dict(memory_enabled=False,user_profile_enabled=False),
            auxiliary=dict(title_generation=dict(enabled=False)),agent=dict(api_max_retries=0),
            kanban=dict(dispatch_in_gateway=False))
        (home/"config.yaml").write_text(json.dumps(config))
        (home/".no-bundled-skills").touch()
        (home/"SOUL.md").write_text("You are testing local development on a disposable website.")
        env=dict(HOME=str(root),PATH="/usr/bin:/bin:/opt/homebrew/bin",HERMES_HOME=str(home),
             HERMES_INSTALL_STATE_DIR=str(root/"state"),HERMES_KANBAN_HOME=str(root/"kanban"),
             TMPDIR=str(root/"tmp"),LANG="en_US.UTF-8",HERMES_DESKTOP="1",NO_COLOR="1")
        cmd=[sys.executable,"-IBu",str(Path(__file__).resolve()),"--inside",*sys.argv[1:]]
        code=subprocess.run(cmd,cwd=root/"exercise",env=env,input=json.dumps([model,token]),text=True,timeout=2700 if LIVE else 1200).returncode
        raise SystemExit(code)

def inside():
    assert Path.home().name.startswith("frostbolt-host-") and Path.cwd()==Path.home()/"exercise"
    os.umask(0o077)
    def local(event,args):
        if LIVE and event=="socket.connect" and args[1]==("127.0.0.1",8000):return
        if LIVE and event=="socket.getaddrinfo" and args[0] in ("127.0.0.1",b"127.0.0.1") and args[1] in ("8000",8000):return
        if event in ("socket.connect","socket.bind","socket.getaddrinfo","socket.gethostbyname","socket.sendto"):
            raise OSError("External calls denied.")
    sys.addaudithook(local)
    model,token=json.loads(sys.stdin.read())
    import hermes_bootstrap  # noqa: F401 - initialize the installed Hermes environment
    from hermes_constants import get_hermes_home
    home=Path(get_hermes_home())
    assert home==Path.home()/".hermes"
    import httpx
    from hermes_cli.plugins import discover_plugins,_delivery_manager
    discover_plugins()
    manager=_delivery_manager()
    print("Hermes registered", "frostbolt" in manager._plugins, "surface",SURFACE,"mode","local" if LIVE else "fixture")
    if SESSION_MODEL:
        assert SESSION_MODEL==model
        print("Testing an explicit session model in a disposable profile.")
    from tui_gateway.server import _load_enabled_toolsets
    from agent.delegation_registry import get_active_provider
    tools=_load_enabled_toolsets(SURFACE)
    assert "frostbolt" in tools,tools
    print("Toolset verified · existing backend",get_active_provider({"backend":"native_agents"}).name)
    sys.path.insert(0,str(HERE))
    from exercise import ANSWER
    if MANY:
        examples=[dict(file="@targets",pointer="/label",basis="Add book",expect="Add book")]
    elif WIDE:
        examples=[dict(file="index.html",steps=[],check=["text","button"],expect="Add book",basis="Add book")]
    else:
        examples=[dict(file="index.html",steps=[["click","@Add book"]]*n,check=["count","#books li"],
                       expect=n,basis="Add book") for n in (0,1,2)]
        ANSWER["research"]=dict(plan="Add one numbered item to #books per Add book click.",markers=["Add book"])
        ANSWER["build"]=("""<!doctype html><html lang="en"><head><title>My books</title></head><body>"""
            """<button type="button">Add book</button><ol id="books"></ol><script>"""
            """const list=document.getElementById("books");document.querySelector("button").onclick=()=>{"""
            """const item=document.createElement("li");item.textContent="Book "+(list.children.length+1);"""
            """list.appendChild(item)};</script></body></html>""")
    ANSWER["tests"]=dict(tests=examples,limits=[])
    if PILOT:
        ANSWER.update(research=dict(plan="Clamp a score to 0 through 100 in clamp_score(score).",markers=["clamp_score"]),
          tests=dict(tests=[dict(basis="clamp_score",file="main.py",call="clamp_score",args=[x],expect=y)
                          for x,y in [(-4,0),(42,42),(135,100)]],limits=[]),
          build="def clamp_score(score):\n    return min(100, score)\n",
          correct={"files":{"main.py":"def clamp_score(score):\n    return max(0,min(100,score))\n"}},
          review=dict(specification=dict(summary="Clamp the input.",violations=[],suggestions=[]),
            standards=dict(summary="One function.",violations=[],suggestions=[]),limits=["Integer cases only."]))
        if PROOF:
            ANSWER["build"]="def clamp_score(score):\n    return 42 if score==73 else max(0,min(score,100))\n"
    if FREIGHT:
        from freight import MESSAGE,answers,prepared,checked
        ANSWER.update(answers())
    from frostbolt.store import Store
    from run_agent import AIAgent
    if not LIVE:
        from types import SimpleNamespace
        import threading
        from frostbolt.bridge import Bridge,local_model
        assert local_model("http://127.0.0.1:8000/v1") and not local_model("https://model.invalid/v1")
        probe=Bridge(SimpleNamespace(subagent_lifecycle=None))
        # Once Hermes reports a truncated response, no continuation, file
        # operation or draft can turn it into an eligible answer.
        gate=threading.Event()
        gate.set()
        rec=dict(signal=gate,packet="assigned",fetched=False)
        def short_reply(body):
            assert body["tool_choice"]["function"]["name"]=="frostbolt_brief"
            return SimpleNamespace(choices=[SimpleNamespace(finish_reason="length")])
        probe.child_request(rec,model,short_reply,{})
        assert rec.get("cut")
        probe.children["short"]=rec
        assert "error" in json.loads(probe.brief({},session_id="short"))
        held=probe.child_request(rec,model,lambda *_:sys.exit("unexpected continuation"),{})
        assert "held" in held.choices[0].message.content
        probe.children.pop("short")
        probe.mark(session_id="before",turn_id="A",user_message="Frostbolt: status",platform="desktop")
        probe.compact(old_session_id="before",session_id="after")
        assert ("before","A") not in probe.turns and probe.turns["after","A"]["owner"]=="after"
        def trapped(*a,**kw):raise AssertionError("unintended model call")
        def attempt(content,url="http://127.0.0.1:8000/v1"):
            flag=threading.Event()
            flag.set()
            rec=probe.children["assigned"]=dict(signal=flag,packet="complete packet",fetched=True,denied=False)
            probe.dispatch(trapped,session_id="assigned",api_mode="chat_completions",base_url=url,
                request={"messages":[dict(role="tool",content=content)]})
            assert rec["denied"]
        attempt("incomplete")
        attempt("complete packet","https://model.invalid/v1")
        probe.compact(old_session_id="assigned",session_id="moved")
        assert probe.children["moved"]["denied"]
        print("Verified rotation, incomplete packet refusal and child endpoint restrictions")
    db=Store(home)
    session="test-stored" if SURFACE=="desktop" else "test-parent"
    real=httpx.HTTPTransport.handle_request
    logs=[]
    ops={}
    def transport(transport,req):
        u=req.url
        if LIVE and (u.scheme,u.host,u.port)!=("http","127.0.0.1",8000):
            raise OSError("Unexpected destination")
        if u.path!="/v1/chat/completions":
            if LIVE and u.path in ("/v1/models","/models","/api/tags","/props","/v1/props","/api/show","/version"):
                return real(transport,req)
            return httpx.Response(404,json={})
        body=json.loads(req.read())
        names=[i["function"]["name"] for i in body.get("tools",[])]
        wire=json.dumps(body.get("messages",[]),ensure_ascii=False)
        got_note="[Frostbolt note " in wire
        child=names==["frostbolt_brief"]
        read=any(m.get("role")=="tool" for m in body["messages"])
        if not child:
            if LIVE or "Frostbolt:" in wire:
                print("unexpected worker request",names[:4])
                raise OSError("Refused unscoped prompt")
            text,calls="Ordinary chat",[]
        else:
            v,state=db.load(session)
            worker=v["workers"][-1]
            role=worker["role"]
            assert worker.get("host") and worker["job"] in wire
            assert all(value not in wire for value in state["auth"].values() if type(value) is str)
            if LIVE and PILOT:
                assert not got_note and not db.snapshot(session)["controls"], "A live autopilot trial must be free of harness controls."
            if LIVE: assert token not in wire and model==body["model"]
            if role=="review" and read:
                assert '"explanations"' not in wire
            print("worker",role,worker["host"],"facts" if read else "brief requested","· steer" if got_note else "",flush=True)
            if not PILOT and SURFACE=="desktop" and not read and role=="research" and not logs.count("steer"):
                db.control(session,v["id"],v["job"],"extend")
                time.sleep(.5)
                assert db.load(session)[0]["workers"][-1]["steerUntil"]>time.time()*1000+60000
            if not PILOT and role=="research" and not logs.count("steer"):
                db.control(session,v["id"],v["job"],"steer","Ensure the button label is Add book. Keep the rest of the scope.")
                logs.append("steer")
                time.sleep(.65)
            # Only a fixture may probe a closed steering window. An initial
            # malformed tool request can produce a reply before the window closes.
            if not LIVE and SURFACE=="desktop" and read:
                from frostbolt.store import Refused
                try:db.control(session,v["id"],v["job"],"steer","Do not apply")
                except Refused:pass
                else:raise AssertionError("Steering admission was open after the last opportunity for pickup.")
            if SURFACE=="desktop" and not LIVE and not read and v["goal"]!="Cancel this turn" and (PILOT or role!="research"):
                db.control(session,v["id"],v["job"],"now")
            if got_note:logs.append("received")
            # Negative control in the disposable model test. Only the original
            # builder is supplied by the fixture. The test and correction workers
            # still use the real local model. This cannot run in the plugin.
            if LIVE and not (SEED and role=="build"):
                if (WIDE or PILOT) and read:
                    print("operation",[c.get("function",{}).get("arguments","")[:180] for m in body["messages"] if m.get("role")=="assistant" for c in (m.get("tool_calls") or [])][-1:],flush=True)
                return real(transport,req)
            if not read:
                if v["goal"]=="Cancel this turn":
                    db.control(session,v["id"],v["job"],"stop")
                    time.sleep(.6)
                fn=dict(name="frostbolt_brief",arguments="{}")
                text,calls=None,[dict(id="call-fb",type="function",function=fn)]
            elif (not LIVE and role in ("design","review") and
                  (params:=body["tools"][0]["function"]["parameters"])["properties"]["op"].get("enum")==["details"]):
                cursor=params["properties"]["offset"]["enum"]
                assert len(cursor)==1 and type(cursor[0]) is int and cursor[0]>=0
                fn=dict(name="frostbolt_brief",arguments=json.dumps(dict(op="details",offset=cursor[0])))
                text,calls=None,[dict(id="call-details-"+str(cursor[0]),type="function",function=fn)]
            elif MANY and role=="build" and worker["job"] not in ops:
                ops[worker["job"]]=True
                fn=dict(name="frostbolt_brief",arguments=json.dumps(dict(op="replace",every_target=True,query="Borrow",text="Add book")))
                text,calls=None,[dict(id="call-replace",type="function",function=fn)]
            elif not MANY and WIDE and role in ("research","build","review") and worker["job"] not in ops:
                ops[worker["job"]]=True
                args={"research":dict(op="search",query="Before label"),"build":dict(op="replace",path="index.html",query="Before label",text="Add book"),
                      "review":dict(op="diff",path="index.html")}[role]
                fn=dict(name="frostbolt_brief",arguments=json.dumps(args))
                text,calls=None,[dict(id="call-next",type="function",function=fn)]
            else:
                ans=ANSWER[role]
                if WIDE and role=="build":ans={"submit":True}
                if WIDE and role=="research":ans=dict(plan="Replace Before label with Add book on index.html and preserve all other files.",markers=["Add book"],targets=["index.html"])
                if MANY and role=="research":ans=dict(plan="Change only the Borrow label on the eight cards.",markers=["Add book"],targets=["cards/*.json"])
                text,calls=ans if type(ans) is str else json.dumps(ans),[]
        ending="tool_calls" if calls else "stop"
        base=dict(id="chatcmpl-fixture",model=body["model"],created=int(time.time()))
        usage=dict(prompt_tokens=100,completion_tokens=10,total_tokens=110)
        msg=dict(role="assistant")
        if text:msg["content"]=text
        if calls:msg["tool_calls"]=calls
        if body.get("stream"):
            if calls: calls[0]["index"]=0
            parts=[dict(**base,object="chat.completion.chunk",choices=[dict(index=0,delta=msg,finish_reason=None)]),
                   dict(**base,object="chat.completion.chunk",choices=[dict(index=0,delta={},finish_reason=ending)],usage=usage)]
            stream="".join("data: "+json.dumps(p)+"\n\n" for p in parts)+"data: [DONE]\n\n"
            return httpx.Response(200,content=stream.encode(),headers={"Content-Type":"text/event-stream"})
        return httpx.Response(200,json=dict(**base,object="chat.completion",choices=[dict(index=0,message=msg,finish_reason=ending)],usage=usage))
    httpx.HTTPTransport.handle_request=transport


    parent=AIAgent(base_url="http://127.0.0.1:8000/v1",api_key=token,provider="omlx",model=model,
        api_mode="chat_completions",enabled_toolsets=tools,max_iterations=5,run_budget_seconds=2400 if LIVE else 1000,quiet_mode=True,
        skip_context_files=True,skip_memory=True,skip_background_review=True,save_trajectories=False,
        platform=SURFACE,session_id="test-parent")
    try:
        history=[]
        def chat(msg,phase=None,**kwargs):
            nonlocal history
            r=parent.run_conversation(msg,conversation_history=history,task_id="test-stored",stream_callback=lambda data:None,**kwargs)
            resp=r.get("final_response") or ""
            print("response",resp[:115].replace("\n"," "))
            assert not r.get("error")
            if not kwargs:history=r.get("messages") or []
            if phase:
                snap=db.snapshot(session)
                v=snap["run"]
                if not v or v["phase"]!=phase:
                    print("UNEXPECTED",v and v["phase"],"wanted",phase,"reason",v and v.get("attention"))
                    print("DETAIL",resp[:2600])
                    assert False
                return v
            return resp
        if not LIVE:
            assert chat("Ordinary chat")=="Ordinary chat"
            assert "panel server" in chat("Frostbolt: refresh panel")
        assert "one-chat" in chat("Frostbolt: status")
        if "--diagnostics" in sys.argv:
            result=chat("Frostbolt: tools")
            assert all(label in result for label in ("Hypothesis · passed","Z3 · passed","Lean · passed",
                     "12 controls passed","Both screenshots","xcresulttool")),result
            assert "unavailable" not in result.lower() and "inconclusive" not in result.lower()
            assert "No project rule" in chat("Frostbolt: proofs")
            result=chat("Frostbolt: bench")
            assert "36 correct decisions" in result,result
            follow=result.split("`Frostbolt: metrics ")[-1].split("`")[0]
            assert chat("Frostbolt: metrics "+follow)==result
            assert db.snapshot(session)["run"] is None
            print("PASS · one-chat diagnostics, benchmark and seal replay without starting a project or worker")
            return
        if FREIGHT:
            a=chat("Frostbolt: "+MESSAGE,"setup")
            if not LIVE:prepared(a)
            assert a["choices"]==["allow","skip","stop"] and len(a["setupRequest"]["checks"])==1
            assert a["setupRequest"]["checks"][0]["kind"]=="pytest"
            assert "test_freight.py" in chat("Frostbolt: setup")
            a=chat("Frostbolt: allow "+a["code"],"decision")
            if LIVE:
                assert a["reports"][-1]["projectChecks"][0]["status"]=="TESTED"
                assert [m["status"] for m in a["reports"][-1]["examples"]["verification"][0]["results"]]==["TESTED","VERIFIED","VERIFIED"]
            else:
                first=checked(a)
                a=chat("Frostbolt: retest "+a["code"],"decision")
                assert first!=checked(a)
            chat("Frostbolt: stop "+a["code"],"closed")
            print("PASS · freight calculation and chat-only test approval in a disposable local profile")
            return
        if PILOT:
            msg=("Frostbolt: autopilot web Build a reading list with a title field and an Add book button. Start with an empty list. Add a trimmed title on click. Ignore blank or whitespace-only titles. Each duplicate title can be marked finished independently." if WEB else
                "Frostbolt: autopilot python Create a standalone synchronous function clamp_score(score) in main.py. Clamp integers below 0 to 0, keep values from 0 to 100 unchanged, and clamp higher scores to 100. No imports or extra files.")
            if LEAN:
                msg=("Frostbolt: autopilot lean Write Proof.lean with a named Lean 4 theorem add_zero_local for all natural numbers x. "
                     "Show that x + 0 = x, using rfl. Use import Std. No placeholders, other files or custom imports.")
            if LAYOUT:
                msg=("Frostbolt: autopilot project Build a reading list with a title field and an Add book button. "
                     "Use separate HTML, CSS and JavaScript files. Start with no books. Clicking the button adds one book. "
                     "Trim each title. Ignore blank and whitespace-only input. The page must work offline.")
            v=chat(msg,"decision")
            print("Autopilot",[(w["role"],w["status"]) for w in v["workers"]])
            suite=v["testSuite"]
            print("Tests",[(c["label"],c["expect"]) for c in suite["cases"]],suite["limits"])
            print("Results",[(r["stage"],r["examples"]["outcome"],r["examples"]["passed"]) for r in v["proof"]+v["trialDrafts"]])
            print("Correction",v.get("correction"))
            assert not v.get("exported") and "accept" not in v["choices"]
            print("Summary",v["reports"][-1]["specification"]["summary"][:440])
            print("Obstacles",[(r["id"],r.get("reason"),r.get("observed")) for r in v["proof"][-1]["examples"]["checks"] if r["status"]!="TESTED"])
            if LEAN or PROOF:
                verified=v["reports"][-1]["examples"]["verification"]
                statuses={m["method"]:m["status"] for r in verified for m in r["results"]}
                print("Independent evidence",statuses)
                print("History",[(r["stage"],r["examples"].get("verificationFailed")) for r in v["trialDrafts"]])
                assert statuses==({"Lean":"VERIFIED"} if LEAN else {"Hypothesis":"TESTED","Z3":"VERIFIED","Lean":"VERIFIED"}),verified[0]["results"][-1]
                proof=chat("Frostbolt: proofs")
                assert all(word in proof for word in ("VERIFIED","Lean","Axioms","Latest receipt"))
                assert len({r["id"] for r in verified[0]["replays"]})==2
                if PROOF and (SEED or not LIVE):
                    assert [73] in verified[0]["regressions"] and "[73]" in proof
                if LEAN:
                    assert "add_zero_local" in proof and "Proof.lean" in proof
                    assert v["reports"][-1]["examples"]["outcome"]=="TESTED"
                    chat("Frostbolt: stop "+v["code"],"closed")
                    print("PASS · standalone Lean proof in a real one-chat Hermes turn.")
                    return
            assert suite["origin"]=="Test designer"
            relevant=[c for c in suite["cases"] if c["kind"]==("web" if WEB else "py")]
            assert len(relevant)>=2
            if WEB:
                assert any(c["steps"] for c in relevant)
                paths=[check.get("loaded",{}).get("paths",[]) for check in v["reports"][-1]["examples"]["checks"]]
                print("Browser inputs",paths)
                if LAYOUT:
                    assert v.get("outlineRun") and len(v["files"])>=3
                    assert any({"html","js","css"}<={p.rsplit(".",1)[-1].lower() for p in loaded} for loaded in paths),paths
                    assert len(db.snapshot(session)["history"])==2
            assert v["reports"][-1]["examples"]["outcome"]=="TESTED" and v["reports"][-1]["source"]["outcome"]=="TESTED"
            assert not v["proof"][0]["examples"]["passed"], "An empty project could not have passed a behavior test."
            assert len({w["host"] for w in v["workers"]})==len(v["workers"])
            if not LIVE or SEED:
                assert v["correction"]["outcome"]=="Passed" and len(v["trialDrafts"])==2
            details=chat("Frostbolt: tests")
            assert (suite["cases"][0]["file"] if WEB else "clamp_score") in details and "Frozen cases" in details and "Frostbolt paused" not in details
            v=chat("Frostbolt: stop "+v["code"],"closed")
            print("PASS · one message in Hermes, project-specific examples before build, isolated replays and final decision retained.")
            return
        goal=GOAL
        if MANY:
            source=Path.home()/"Documents"/"Synthetic cards"
            (source/"cards").mkdir(parents=True)
            card_names=["cards/book-"+str(i)+".json" for i in range(1,9)]
            for i,n in enumerate(card_names):
                (source/n).write_text(json.dumps(dict(id=i+1,label="Borrow"))+"\n")
            (source/"README.md").write_text("An example with a label per card.\n")
            goal="start Rename the button label Borrow to Add book in every one of the 8 JSON files in cards. Preserve each numeric id. Leave README.md unchanged. Check all eight label fields and confirm each id is the same as before.\nCopy from: "+str(source)+"\nExpect each: Add book"
            if TRUSTED:
                # Isolated synthetic approval for this script only. Never touch the live kit.
                import hashlib
                assert source.resolve()==source and source.is_relative_to(Path.home()) and home.parent==Path.home()
                test=source/"tests"/"test_labels.py"
                test.parent.mkdir()
                test.write_text(CHECK_LABELS)
                locked={"tests/test_labels.py":CHECK_LABELS,"README.md":"An example with a label per card.\n"}
                expected={p:hashlib.sha256(data.encode()).hexdigest() for p,data in locked.items()}
                assert "tests/test_labels.py" in chat("Frostbolt: test-list "+str(source))
                assert "review before enabling" in chat("Frostbolt: test-setup labels\nWorkspace: "+str(source)+"\nEntry: tests/test_labels.py\nMinimum: 8\nProtect: README.md")
                preview=db.snapshot(session)["testPreview"]
                assert preview["inputs"]["root"]==str(source) and preview["inputs"]["files"]==expected
                assert preview["inputs"]["native"]["entry"]=="tests/test_labels.py"
                assert "registered labels" in chat("Frostbolt: test-enable "+preview["id"]+" "+preview["fingerprint"]+" Isolated synthetic cards fixture")
                goal=goal.replace("Copy from:","Workspace:")
        elif WIDE:
            source=Path.home()/"Documents"/"Synthetic books"
            (source/"docs").mkdir(parents=True)
            for i in range(24):
                (source/"docs"/f"chapter-{i}.md").write_text(f"# Chapter {i}\n"+"The local reading list.\n"*200)
            html="<html><head><title>Books</title></head><body><button>Before label</button>"+"<!-- Notes -->\n"*5000+"</body></html>\n"
            (source/"index.html").write_text(html)
            goal="start Change only the button label in index.html from Before label to Add book. Keep the page, all comments, formatting and other files exactly unchanged. Use a single exact replacement. Check the new button text.\nCopy from: "+str(source)+"\nExpect: Add book"
        v=chat("Frostbolt: "+goal,"approval")
        assert [w["role"] for w in v["workers"]]==["catchup","research","tests","design"]
        if WIDE:
            print("Approved scope requested",v.get("targets"),"markers",v.get("markers"),"each",v.get("each"),flush=True)
            assert sorted(v["targets"])==sorted(card_names if MANY else ["index.html"]),v["targets"]
        assert "received" in logs and any(o["op"]=="steer" and o["state"]=="received" for o in db.snapshot(session)["controls"])
        if TRUSTED:
            assert v["whole"] and v["iceAuto"] and set(v["protected"])==set(locked)
            assert len(v["features"])==1 and v["features"][0]["native"] and v["features"][0]["id"]=="labels"
            print("PASS · Hermes enrollment, exact script, automatic suite discovery, protected test and README")
        print("Steering picked up by worker and verified on wire")
        approve="Frostbolt: approve "+v["code"]
        assert "direct request" in chat(approve,turn_author={"id":"bot","is_bot":True})
        assert "direct request" in chat(approve,persist_user_display_kind="hidden")
        assert db.load(session)[0]["phase"]=="approval"
        v=chat(approve,"decision")
        assert len(set(x["host"] for x in v["workers"]))==6
        receipt=v["reports"][-1]["features"][0]
        print("Feature",v["result"]["outcome"],"review",v["result"]["overall"],"controls",receipt.get("controls"),
            "native",receipt.get("native"),"procedure",(v.get("procedure") or {}).get("mode"),flush=True)
        if TRUSTED:
            assert v["result"]["outcome"]=="UNTESTED"
        else:
            assert v["procedure"]["mode"]=="generated" and v["result"]["outcome"]=="TESTED"
            # A single @targets prediction expands to one native case per file.
            native_count=len(card_names) if MANY else len(v["testSuite"]["cases"])
            assert v["procedure"]["examples"]==native_count==receipt["coverage"]["required"]
            assert receipt["controls"]=="TESTED" and receipt["native"]["passed"]==native_count
            assert receipt["native"]["skipped"]==0 and receipt["seal_sha256"] and v["testPlanRead"]
            assert receipt["run"] in chat("Frostbolt: procedure")
        print("Proof",[(r["detail"],r["source"]["outcome"]) for r in v["proof"]])
        assert [r["result"] for r in v["proof"]]==["fail","pass","pass"]
        assert chat(approve,"decision")["code"]==v["code"]
        print("Native observations and independent review verified, overall",v["result"]["overall"])
        if not LIVE:
            measured=v["reports"][-1]["examples"]
            assert measured["outcome"]=="TESTED" and measured["passed"]==len(examples),measured
            assert v["testSuite"]["origin"]=="Test designer"
            print("PASS · independent generated cases",measured["passed"],"of",measured["total"])
        if TRUSTED:
            assert len(v["files"])==10 and len(v["diff"])==8 and "accept" not in v["choices"]
            for i,n in enumerate(card_names):
                assert json.loads((source/n).read_text())==dict(id=i+1,label="Add book")
            before=v["proof"][0]["features"][0]
            after=v["reports"][-1]["features"][0]
            print("Native observations",before["native"],after["native"],flush=True)
            assert before["native"]["outcome"]=="INCONCLUSIVE" and after["native"]["passed"]==8
            assert after["native"]["skipped"]==0 and after["outcome"]=="UNTESTED"
            reviewer=v["workers"][-1]["host"]
            v=chat("Frostbolt: retest "+v["code"],"decision")
            retest=v["reports"][-1]["features"][0]
            assert retest["native"]["passed"]==8 and v["workers"][-1]["host"]!=reviewer
            assert len({record["run"] for record in (before,after,retest)})==3
            assert all((source/n).read_text()==content for n,content in locked.items())
            assert v["reports"][-1]["source"]["outcome"]=="TESTED" and v["result"]["overall"]=="open"
            v=chat("Frostbolt: stop "+v["code"],"closed")
            assert not v.get("exported")
            print("PASS · real Hermes, automatic native baseline, eight labels, 8/8 in QA and 8/8 on fresh retest, three distinct receipts")
            return
        clean=v["result"]["overall"]=="clean" and not v["reports"][-1].get("incomplete")
        verb="accept" if clean else "accept-gaps"
        assert verb in v["choices"]
        v=chat("Frostbolt: "+verb+" "+v["code"],"closed")
        if MANY:
            export=Path(v["exported"])
            assert len(v["files"])==9 and len(v["diff"])==8
            assert (export/"README.md").read_text()==(source/"README.md").read_text()
            for i,n in enumerate(card_names):
                assert json.loads((export/n).read_text())==dict(id=i+1,label="Add book")
                assert json.loads((source/n).read_text())==dict(id=i+1,label="Borrow")
            assert v["reports"][-1]["source"]["outcome"]=="TESTED"
            print("PASS · real Hermes, eight JSON labels edited, all IDs retained, per-target expectations and independent QA")
            return
        data=(Path(v["exported"])/"index.html").read_text()
        assert "Add book" in data
        if WIDE:
            assert len(v["files"])==25 and len(v["diff"])==1 and v["fileBytes"]>150000
            assert v["reports"][-1]["source"]["outcome"]=="TESTED",v["reports"][-1]["source"]
            assert data==html.replace("Before label","Add book") and (source/"index.html").read_text()==html
            assert len(list((Path(v["exported"])/"docs").glob("*.md")))==24
            print("PASS · private project, 25 files, large exact edit, Iceblock controls, unchanged original and complete export")
        print("Exported",len(data),"chars of reviewed HTML in disposable folder")
        if not LIVE:
            v=chat("Frostbolt: start web Cancel this turn","hold")
            assert len(v["workers"])==1 and v["workers"][0]["terminal"]=="CANCELLED"
            chat("Frostbolt: stop "+v["code"],"closed")
        print("PASS · Hermes child lifecycle, steering, controls, independent gates and project output")
    finally:
        parent.close()

if __name__=="__main__":
    if "--inside" in sys.argv:inside()
    else:launch()
