"""Trusted Hermes bridge. Only a live, bound parent can operate a lifecycle handle."""
from __future__ import annotations
from collections import OrderedDict
from pathlib import Path
import re
import threading
import time
from urllib.parse import urlsplit
from openai.types.chat import ChatCompletion, ChatCompletionMessage
from openai.types.chat.chat_completion import Choice
from openai.types.completion_usage import CompletionUsage
from hermes_constants import get_hermes_home
from . import roles
from .store import Store, Refused, require, encode, now, valid_id, WORKER_LIMIT_MINUTES
from .workflow import Flow, safe_reason

SURFACES=("cli","desktop","tui")
PREFIX=re.compile(r"(?i)^frostbolt\s*:\s*")
TURN_LIMIT=512
# This is the maximum for one ready assignment. Each fresh helper gets its own clock.
DEADLINE=WORKER_LIMIT_MINUTES*60
STOP_GRACE=75
# Desktop offers a short, visible window while the child reads its only tool.
# Hermes delivers steering just after that tool. It cannot revise a final reply.
STEER_SECONDS=10
EXTEND_SECONDS=80

def local_model(url):
    try:
        parts=urlsplit(str(url or ""))
        return (parts.scheme in ("http","https") and parts.hostname in ("127.0.0.1","localhost","::1")
                and not parts.username and not parts.password and not parts.query and not parts.fragment)
    except ValueError:
        return False

def completion(model,text):
    return ChatCompletion(id="chatcmpl-frostbolt-"+str(time.time_ns()),model=model or "frostbolt",
        created=int(time.time()),object="chat.completion",
        choices=[Choice(index=0,message=ChatCompletionMessage(role="assistant",content=text),finish_reason="stop")],
        usage=CompletionUsage(prompt_tokens=0,completion_tokens=0,total_tokens=0))

def refresh_panel():
    """Use the same consent-checked router refresh as Hermes' own plugin updater."""
    import sys
    if "hermes_cli.web_server" not in sys.modules:
        return "This chat host has no panel server. Reopen Hermes Desktop to load the installed controls."
    from hermes_cli.web_server_plugin_remount import mounted_api_revision,remount_updated_plugin_apis
    from hermes_cli.plugins_revision import source_digest
    before=mounted_api_revision("frostbolt")
    expected=source_digest(Path(__file__).resolve().parent/"dashboard")
    if before and before!=expected:
        remount_updated_plugin_apis()
    if mounted_api_revision("frostbolt")==expected:
        return "Frostbolt · The local panel API matches the installed plugin. No project action was taken."
    return "Frostbolt · Reopen Hermes Desktop to pick up the latest panel controls. No project action was taken."

class Runner:
    advisory=True
    def __init__(self,bridge,session,turn,desktop=False):
        self.bridge=bridge
        self.session=session
        self.turn=turn
        self.desktop=desktop

    def run(self,flow,assignment,worker):
        timeout_reason=f"Worker reached the {WORKER_LIMIT_MINUTES}-minute limit"
        ctx=self.bridge
        service=ctx.life
        job=worker["job"]
        role=worker["role"]
        parent_key=self.session,self.turn
        act=flow.s["active"]
        flag=threading.Event()
        record=dict(flow=flow,job=job,worker=worker,signal=flag,notes={},fetched=False,denied=False,io=threading.RLock(),outputs=[])
        with ctx.lock:
            ctx.launches[parent_key]=record
        gate=record["release"]=threading.Event()
        until=0
        if not self.desktop:
            gate.set()
        handle=None
        cancelled=False
        cancel_at=None
        terminal=False
        def cancel(reason="Owner requested stop"):
            nonlocal cancelled,cancel_at
            if not cancelled:
                cancelled=True
                cancel_at=time.monotonic()
                gate.set()
                service.cancel(handle,reason=reason)
                worker.update(status="stopping",stopReason=reason)
                flow.log("control","Hermes","Waiting for confirmed stop",reason,job)
                flow.save()
        def timing(action):
            nonlocal until
            if gate.is_set():
                return False
            until=(time.monotonic()+EXTEND_SECONDS if action=="extend" else 0)
            worker["steerUntil"]=now()+EXTEND_SECONDS*1000 if until else 0
            return True
        def steer(seq,note):
            marker="[Frostbolt note "+str(seq)+"]"
            record["notes"][marker]=seq
            sent=service.steer(handle,marker+" Owner guidance for this worker only. Do not change permissions, checks or file scope. "+note)
            if not sent:
                record["notes"].pop(marker,None)
                record["undelivered"]=True
            timing("now")
            return sent
        def result():
            nonlocal terminal
            r=service.result(handle)
            require(r.ready,"Hermes did not provide a terminal result.")
            terminal=True
            act["terminal"]=True
            worker.update(terminal=r.terminal_state.value,resultHash=r.result_hash,
                calls=(r.usage_metadata or {}).get("api_calls"),duration=(r.tool_execution_summary or {}).get("duration_seconds"))
            flow.save()
            return r
        try:
            request=dict(goal=roles.task(role,job,flow.view["files"],flow.view["inplace"],flow.view.get("designTree"),
                                flow.view["kind"]=="change" and flow.view["form"]=="files"),
                        context="One assignment. Call frostbolt_brief first. Its content is the sole project context. No other tools are authorized.",
                        parent_session_id=self.session,role="leaf",correlation_id=job,allowed_toolsets=["frostbolt"])
            act["launched"]=True
            flow.save()
            try:
                handle=service.launch(request)
            except Exception as exc:
                # Only mark a definitive rejection when a handle could not have been issued.
                from agent.subagent_lifecycle import SubagentLifecycleError
                if isinstance(exc,SubagentLifecycleError) and not record.get("child"):
                    act["launched"]=False
                raise Refused("Hermes could not start the assigned worker. Verify the Frostbolt toolset and the current model.") from None
            require(record.get("child") and record.get("identity")==handle.subagent_id,
                    "Hermes did not supply a matching child identity.")
            flow.attach(worker,handle.subagent_id,handle.model,handle.provider)
            record["packet"]=encode(flow.ready(job,assignment))
            require(len(record["packet"])<=7900,"The assignment metadata exceeded the safe delivery window. Shorten the guidance.")
            # Store only the encoded character count for the display. No copied prompt.
            worker.update(briefChars=len(record["packet"]),limitMinutes=WORKER_LIMIT_MINUTES,limitStarted=now())
            if self.desktop:
                until=time.monotonic()+STEER_SECONDS
                worker.update(steering="open",steerUntil=now()+STEER_SECONDS*1000)
            flow.save()
            deadline=time.monotonic()+DEADLINE
            flag.set()
            while True:
                flow.handle_controls(job,steer,cancel,timing)
                if not gate.is_set() and time.monotonic()>=until:
                    # Close admission in the ledger before the last drain. Any
                    # notes accepted at the boundary must reach this exact job.
                    worker.update(steering="closed",steerUntil=0)
                    flow.save()
                    flow.handle_controls(job,steer,cancel,lambda op:False)
                    gate.set()
                if time.monotonic()>=deadline:
                    cancel(timeout_reason)
                if cancelled and time.monotonic()-cancel_at>STOP_GRACE:
                    raise Refused(worker["stopReason"]+". Hermes has not confirmed the stop yet. The worker slot remains occupied.")
                wait=service.wait(handle,timeout_seconds=0.35)
                if wait.completed:
                    # A completion can cross the deadline during the last poll.
                    arrived_late=time.monotonic()>=deadline
                    break
            r=result()
            if cancelled:
                raise Refused(worker["stopReason"]+". Stop confirmed. Hermes reported "+worker["terminal"].lower()+
                              ". The result was discarded and no next worker started.")
            require(not arrived_late,timeout_reason+". The late result was discarded and no next worker started.")
            require(worker["terminal"]=="SUCCEEDED",
                    record.get("reason") or "Hermes confirmed "+worker["terminal"].lower()+". No next worker was started.")
            require(not record["denied"],record.get("reason") or "A worker requested an out-of-scope tool. Its result is held.")
            require(record["fetched"] and record.get("delivered"),"The worker did not receive its complete assignment. No output was applied.")
            require(record.get("ended") and not record["outputs"],
                    "Hermes did not confirm a complete worker turn and receipt delivery. All unfinished drafts were held.")
            require(not record.get("cut"),"Hermes cut the worker response short. No partial result was applied. Revise the plan to use smaller staged sections.")
            require(not record["notes"] and not record.get("undelivered") and
                    "[steer did not land" not in (r.summary or ""),
                    "The worker finished without confirmed pickup of your note. Its output was held. Revise the goal or stop the project.")
            return r.summary
        finally:
            gate.set()
            if not flag.is_set():
                record["denied"]=True
                flag.set()
            if handle is not None and not terminal:
                try:
                    cancel("Frostbolt could not confirm the assignment")
                    if service.wait(handle,timeout_seconds=6).completed:
                        result()
                except Exception:
                    pass
            with ctx.lock:
                ctx.launches.pop(parent_key,None)
                if record.get("child"):
                    if terminal:
                        for sid in [key for key,value in ctx.children.items() if value is record]:
                            ctx.children.pop(sid,None)
                    else:
                        # Leave denied access in place while an uncertain child is alive.
                        record["denied"]=True
                        record.pop("packet",None)

class Bridge:
    def __init__(self,ctx):
        self.ctx=ctx
        self.life=ctx.subagent_lifecycle
        self.turns=OrderedDict()
        self.launches={}
        self.children={}
        self.lock=threading.RLock()

    def install(self):
        for hook,handler in (("pre_llm_call",self.mark),("subagent_start",self.born),
                ("pre_tool_call",self.pretool),("on_steer_drained",self.drained),("post_compaction",self.compact),("on_session_end",self.ended)):
            self.ctx.register_hook(hook,handler)
        self.ctx.register_tool(roles.TOOL,"frostbolt",roles.access.schema("build"),self.brief,default_platforms=SURFACES)
        self.ctx.register_middleware("llm_execution",self.dispatch)

    def mark(self,session_id="",turn_id="",user_message="",platform="",parent_session_id="",**kw):
        if (platform not in SURFACES or parent_session_id or not isinstance(user_message,str)
                or not valid_id(session_id) or not turn_id or not PREFIX.match(user_message.strip())):
            return
        key=session_id,turn_id
        with self.lock:
            if key not in self.turns:
                self.turns[key]={"message":user_message.strip(),"lock":threading.Lock()}
            while len(self.turns)>TURN_LIMIT:
                self.turns.popitem(last=False)

    def born(self,parent_session_id="",parent_turn_id="",child_session_id="",child_subagent_id="",child_goal="",**kw):
        with self.lock:
            rec=self.launches.get((parent_session_id,parent_turn_id))
            if (rec and child_session_id and child_subagent_id and isinstance(child_goal,str)
                    and child_goal.startswith("Frostbolt job "+rec["job"]+".") and not rec.get("child")):
                rec.update(child=child_session_id,identity=child_subagent_id)
                self.children[child_session_id]=rec

    def compact(self,session_id="",old_session_id="",**kwargs):
        if not valid_id(session_id) or not valid_id(old_session_id) or session_id==old_session_id:
            return
        with self.lock:
            rec=self.children.get(old_session_id)
            if rec:
                rec.update(denied=True,reason="The worker changed session during its assignment. No partial output was applied.")
                self.children[session_id]=rec
                return
            rotating=[(key,row) for key,row in self.turns.items() if key[0]==old_session_id]
            for key,row in rotating:
                row["owner"]=session_id
                self.turns[session_id,key[1]]=self.turns.pop(key)
            try:
                home=Path(get_hermes_home())
                if (home/"plugin-data/frostbolt/desk.sqlite3").is_file():
                    Store(home).move(old_session_id,session_id)
            except Exception:
                for _,row in rotating:row["rotation_failed"]=True

    def pretool(self,session_id="",tool_name="",**kw):
        rec=self.children.get(session_id)
        if rec and (tool_name!=roles.TOOL or rec.get("denied")):
            if not rec.get("denied"):
                label=tool_name if isinstance(tool_name,str) and re.fullmatch(r"[\w-]{1,64}",tool_name) else "unrecognized tool"
                rec["reason"]="The worker requested "+label+" outside its assigned tool. Nothing was applied."
            rec["denied"]=True
            return {"action":"block","message":"Only this worker’s scoped Frostbolt tool is permitted."}

    def ended(self,session_id="",completed=False,interrupted=False,failed=False,platform="",**kw):
        rec=self.children.get(session_id)
        if rec and platform=="subagent":
            rec["ended"]=bool(completed and not failed and not interrupted)

    def brief(self,args,session_id="",**kw):
        rec=self.children.get(session_id)
        if not rec or rec.get("denied") or rec.get("cut") or not rec.get("packet"):
            return encode({"error":"No assigned Frostbolt handoff is available to this caller."})
        flow=rec["flow"]
        with rec["io"]:
            # Hermes providers sometimes wrap zero arguments in an empty object.
            # Never unwrap a nonempty request or broaden the scoped operation schema.
            if args in ({"params":{}},{"arguments":{}}):args={}
            if not rec["fetched"]:
                if args:return encode({"error":"Read the assignment with {} first."})
                rec["fetched"]=True
                flow.log("worker",rec["worker"]["label"],"Read the assignment",
                    rec["worker"].get("guide") or "Scoped project facts",rec["job"])
                if not rec["release"].wait(120) or rec.get("denied"):
                    rec["denied"]=True
                    return encode({"error":"The handoff window expired."})
                # A longer generated plan can move essential evidence into a
                # page before a reviewer has made its first read. Narrow the
                # next schema to that read. No page is counted until delivered.
                if (rec["worker"]["role"]=="tests" and getattr(flow,"data",{}).get("extendable")
                    and flow.access.missing("objective","public_interface","previous_test_objection","frozen_examples")):
                    rec["next_page"]=dict(op="details",offset=0)
                if rec["worker"]["role"] in ("design","review") and flow.access.missing(
                        "test_examples","objective","reviewed_plan","verification_procedure","previous_test_objection",
                        "test_limits","new_test_expectations","project_test_results","generated_results"):
                    rec["next_page"]=dict(op="details",offset=0)
                return rec["packet"]
            if not rec.get("delivered") or rec.get("denied"):
                return encode({"error":"Wait for the original brief before requesting files."})
            if not args:return rec["packet"]
            access=flow.access
            try:
                answer=access.call(args)
            except Refused as exc:
                answer={"error":str(exc)}
                if access.denials:rec.update(denied=True,reason="The worker requested a path or edit outside its approved scope.")
            except Exception:
                rec.update(denied=True,reason="A scoped file operation could not be verified. The draft was discarded.")
                return encode({"error":rec["reason"]})
            op=args.get("op") if type(args) is dict else None
            record=access.record()
            rec["worker"]["access"]=record
            flow.save()
            name=args.get("path") if type(args) is dict else ""
            detail=name if type(name) is str and name in access.scope else ""
            flow.log("files",rec["worker"]["label"],("Checked · " if not answer.get("error") else "Held · ")+
                (op if type(op) is str and op in (*roles.access.READ,*roles.access.WRITE) else "operation"),
                detail or str(record["opened"])+" opened · "+str(record["indexed"])+" indexed",rec["job"])
            output=encode(dict(page=access.operations,**answer))
            if len(output)>6900:
                rec.update(denied=True,reason="A scoped response was too large to deliver. No draft was accepted.")
                return encode({"error":rec["reason"]})
            if op=="details" and (rec["worker"]["role"] in ("design","review") or
                                  rec["worker"]["role"]=="tests" and getattr(flow,"data",{}).get("extendable")):
                rec["next_page"]=answer.get("continue_with")
            rec["outputs"].append(output)
            return output

    def drained(self,session_id="",text="",stage="",**kw):
        rec=self.children.get(session_id)
        if rec and isinstance(text,str):
            for marker,seq in list(rec["notes"].items()):
                if marker in text:
                    flow=rec["flow"]
                    flow.db.ack(flow.view["id"],rec["job"],seq,"received")
                    rec["notes"].pop(marker,None)


    def child_request(self,rec,model,next_call,request):
        # Hermes may continue a truncated stream with a new model call. The
        # worker is already ineligible to submit. Do not spend another model
        # turn (or accept staged operations) after a known incomplete reply.
        if rec.get("cut"):
            return completion(model,"This incomplete assignment has been held. No partial result was applied.")
        try:
            if not rec["signal"].wait(DEADLINE) or rec.get("denied") or not rec.get("packet"):
                rec["denied"]=True
                return completion(model,"The assignment is on hold.")
            # Hermes can defer tools behind the tool_search group. Supply only the bound schema.
            body=dict(request,tools=[{"type":"function","function":roles.SCHEMA}])
            body.pop("parallel_tool_calls",None)
            if not rec["fetched"]:
                body["tool_choice"]={"type":"function","function":{"name":roles.TOOL}}
            else:
                rows=body.get("messages",[])
                tools=[m.get("content") for m in rows if m.get("role")=="tool" and isinstance(m.get("content"),str)]
                if not any(rec["packet"] in value for value in tools):
                    rec.update(denied=True,reason="Hermes shortened the assignment. No partial result was applied.")
                    return completion(model,"Incomplete assignment held.")
                with rec["io"]:
                    if not all(any(page in value for value in tools) for page in rec["outputs"]):
                        rec.update(denied=True,reason="Hermes shortened a file or draft receipt. The incomplete work was held.")
                        return completion(model,"Missing file page.")
                    rec["outputs"].clear()
                    rec["delivered"]=True
                body["messages"]=roles.worker_history(rows)
                schema=roles.access.schema(rec["worker"]["role"])
                following=rec.pop("next_page",None)
                if following:
                    # First missing review page or the exact continuation.
                    # The host still authenticates every request.
                    schema["description"]="Continue reading the current evidence. Call frostbolt_brief once with "+encode(following)
                    schema["parameters"]=dict(type="object",additionalProperties=False,required=["op","offset"],
                        properties=dict(op=dict(type="string",enum=["details"]),
                            offset=dict(type="integer",enum=[following["offset"]])))
                    body["tool_choice"]={"type":"function","function":{"name":roles.TOOL}}
                else:body.pop("tool_choice",None)
                body["tools"]=[{"type":"function","function":schema}]
        except Exception:
            rec["denied"]=True
            return completion(model,"The restricted model request could not start.")
        # Preserve downstream exceptions so Hermes can distinguish a real interruption.
        answer=next_call(body)
        if any(str(getattr(choice,"finish_reason","")) in ("length","content_filter") for choice in getattr(answer,"choices",())):
            rec["cut"]=True
        return answer

    def dispatch(self,next_call,session_id="",turn_id="",platform="",model="",api_mode="",request=None,task_id="",base_url="",**kw):
        with self.lock:
            rec=self.children.get(session_id)
            item=self.turns.get((session_id,turn_id))
        if rec:
            if api_mode!="chat_completions" or not local_model(base_url):
                rec.update(denied=True,reason="A worker was routed outside local chat completions. Check your delegation model.")
                return completion(model,"This assignment needs a local model.")
            return self.child_request(rec,model,next_call,request)
        if not item:
            return next_call()
        with item["lock"]:
            if "report" not in item:
                try:
                    from tools.cronjob_consent import turn_user_request,turn_user_steered
                    from pm.plugins_state import read_home_selection
                    home=Path(get_hermes_home()).resolve()
                    prefs=(read_home_selection(home) or {}).get("plugins",{})
                    require((home/"plugins/frostbolt/plugin.yaml").is_file()
                            and "frostbolt" in (prefs.get("enabled") or [])
                            and "frostbolt" not in (prefs.get("disabled") or []),
                            "This profile has no active Frostbolt plugin. No project was started.")
                    msg=item.pop("message")
                    require(not self.ctx.in_delegated_child() and not self.ctx.fork_origin() and not self.ctx.turn_origin()
                            and turn_user_request()==msg and not turn_user_steered(),
                            "Frostbolt requires your direct request in the active local conversation. No action was taken.")
                    require(not item.get("rotation_failed"),"The chat changed during compaction. Open the original chat before resuming.")
                    require(api_mode=="chat_completions" and local_model(base_url),
                            "Select your local chat-completions model to run Frostbolt.")
                    owner=item.get("owner") or (task_id if platform in ("desktop","tui") and valid_id(task_id) else session_id)
                    runner=Runner(self,session_id,turn_id,desktop=platform=="desktop")
                    flow=Flow(get_hermes_home(),owner,runner)
                    command=PREFIX.sub("",msg,count=1)
                    if command.lower().strip()=="refresh panel":
                        item["report"]=refresh_panel()
                    else:
                        item["report"]=flow.command(command)
                except Exception as exc:
                    item["report"]="**Frostbolt paused**  \n"+safe_reason(exc)
            return completion(model,item["report"])
