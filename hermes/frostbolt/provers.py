"""Proof backends for typed integer models and standalone Lean declarations.

Host-generated expressions are rendered from the checked algebra. Standalone
theorems have a narrower interface than arbitrary Lean or Lake projects. Require
a locked system toolchain, a fresh sandbox and Lean's own axiom reports.
"""
from __future__ import annotations
import hashlib
import json
import re
import subprocess
from pathlib import Path
from functools import lru_cache

if __package__:
    from . import contracts as expr, proof_tools as tools
else:
    import contracts as expr, proof_tools as tools

need=tools.need
Unavailable=tools.Unavailable

# The compiler receives only standard-library access, its own executable and
# source bytes on stdin. No project paths, user home, package manager, network,
# write, process creation or interactive server. A missing sandbox is a gap.
SANDBOX = """(version 1)
(deny default (with no-log))
(allow process-exec (literal (param "LEAN")))
(allow file-read* (subpath (param "LEANROOT")) (subpath "/System") (subpath "/usr/lib")
  (literal "/dev/null") (literal "/dev/urandom") (literal "/dev/random")
  (literal "/") (literal "/etc/localtime") (literal "/private/etc/localtime"))
(allow file-read-metadata)
(allow sysctl-read)
(allow mach-lookup (global-name "com.apple.system.logger") (global-name "com.apple.system.notification_center"))
"""
AXIOMS={"propext","Classical.choice","Quot.sound"}
FORBIDDEN=re.compile(r"\b(?:unsafe|partial|noncomputable|axioms?|postulate|constant|opaque|native_decide|"
    r"eval|run_tac|run_cmd|run_meta|run_elab|IO|MetaM|Elab|Lean|macro|macro_rules|syntax|elab|elab_rules|initialize|"
    r"builtin_initialize|set_option|extern|implemented_by|deriving|attribute|infix[lr]?|notation|"
    r"prefix|postfix|command_elab|do|by_elab|local|open|export|section|scoped|private|protected|"
    r"mutual|where|inductive|class|instance|structure|abbrev|example|alias|declare_syntax_cat)\b")
IDENT=r"[A-Za-z][A-Za-z_0-9']{0,99}"
AXIOM_REPORT=re.compile(r"'([a-zA-Z][\w.']*)' (?:does not depend on any axioms|depends on axioms: \[([^\]]*)\])")


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def strip_comments(text):
    """Erase only unambiguous comments. Keep diagnostic positions intact."""
    need(len(text.encode())<=128*1024,"Choose a standalone theorem file up to 128 KiB.")
    result=[]
    depth=0
    i=0
    while i<len(text):
        if text.startswith("/-",i):
            result.append("  ")
            i+=2
            depth+=1
        elif depth and text.startswith("-/",i):
            result.append("  ")
            i+=2
            depth-=1
        elif not depth and text.startswith("--",i):
            end=text.find("\n",i)
            if end<0:end=len(text)
            result.append(" "*(end-i))
            i=end
        else:
            c=text[i]
            if not depth:
                need(c not in '"`«»\\@' and (c.isprintable() or c in "\n\t"),
                     "Standalone proofs require ordinary declarations, without strings or metaprogramming.")
            result.append(c if not depth or c=="\n" else " ")
            i+=1
    need(depth==0,"An unclosed comment prevents theorem inspection.")
    return "".join(result)


def declarations(source):
    """Extract names for new independent #print queries. Never accept a submitted report."""
    clean=strip_comments(source.removeprefix("\ufeff").replace("\r\n","\n"))
    stack=[]
    decls=[]
    body=[]
    current=False
    for line in clean.split("\n"):
        item=line.strip()
        if not item:
            body.append("")
            continue
        if re.fullmatch(r"#print\s+axioms\s+"+IDENT+r"(?:\."+IDENT+r")*",item):
            body.append("")
            continue
        need("#" not in line and not FORBIDDEN.search(line) and not re.search(r"\bimport\b",item.replace("import Std","").replace("import Init","")),
             "Custom imports or executable Lean commands need a reviewed project check.")
        if item.startswith("import "):
            need(item in ("import Std","import Init") and not current and not stack and not decls,
                 "This theorem requires a different or project-specific import.")
        elif m:=re.fullmatch(r"namespace\s+("+IDENT+")",item):
            stack.append(m[1])
            current=False
        elif m:=re.fullmatch(r"end(?:\s+("+IDENT+"))?",item):
            need(stack and (not m[1] or m[1]==stack[-1]),"Use simple, matching named namespaces.")
            stack.pop()
            current=False
        elif m:=re.match(r"(theorem|lemma|def)\s+("+IDENT+r")(?=\s|:|\(|\{|$)",item):
            current=True
            if m[1]!="def":
                decls.append((".".join([*stack,m[2]]),len(body)))
        else:
            need(current and (line[0].isspace() or item.startswith(("|",":="))),
                 "Use top-level theorem or def declarations with ordinary proof terms.")
        body.append(line)
    need(not stack and decls and len(decls)<=64 and len(set(k for k,_ in decls))==len(decls),
         "Supply a complete standalone file with one to 64 distinct named theorems.")
    names=[k for k,_ in decls]
    statements=[]
    for name,index in decls:
        # A := inside a binder, local definition or default argument does
        # not end a theorem's type. Decline ambiguous statements rather than
        # recording a prefix that a repair could keep while changing the goal.
        header,sep,_="\n".join(body[index:]).partition(":=")
        text=" ".join(header.split())
        need(sep and len(text)<=2400 and not re.search(r"\b(?:let|have|where|show|by)\b",text)
             and not re.search(r"\b(?:theorem|lemma|def|end|namespace)\b",text.split(" ",1)[1])
             and all(text.count(a)==text.count(b) for a,b in ("()","[]","{}","⟨⟩","⦃⦄"))
             and ":" in text,"Use an explicit theorem type and a separate proof term.")
        statements.append(dict(name=name,statement=text,statement_sha256=sha(text)))
    return "\n".join(body),statements


@lru_cache(maxsize=1)
def compiler():
    # Cache only inside this single, disposable verification process.
    return tools.lean_runtime()


def lean_check(source, statements, env):
    binary=compiler()
    need(len(source.encode())<=150*1024, "The selected theorem is too large.")
    suffix="\n".join("#print axioms "+s["name"] for s in statements)
    start=source.count("\n")+2
    text=source+"\n"+suffix+"\n"
    cmd=["/usr/bin/sandbox-exec","-D","LEAN="+str(binary),"-D","LEANROOT="+str(tools.LEANROOT),
         "-p",SANDBOX,str(binary),"--stdin","--json","-j1","-M768","-T600000","-DwarningAsError=true"]
    p=subprocess.run(cmd,cwd=env["HOME"],env=env,input=text.encode(),capture_output=True,timeout=15)
    need(p.returncode in (0,1) and not p.stderr and 0<len(p.stdout)<=262144,
         "The isolated Lean process or compiler sandbox was unavailable.")
    messages=[json.loads(x) for x in p.stdout.splitlines() if x.strip()]
    need(all(type(x) is dict and x.get("fileName")=="<stdin>" and x.get("pos") for x in messages),
         "Unexpected Lean response.")
    if p.returncode:
        errors=[x for x in messages if x.get("severity")=="error"]
        need(errors,"The compiler failed without a usable diagnostic.")
        message=errors[0]
        detail=" ".join(message["data"].split())[:240]
        need(not re.search(r"(?i)(timeout|heartbeat|memory|stack overflow|resource exhausted|unknown module|file not found|failed to open)",detail),
             "Lean ran out of resources or needed another dependency.")
        return dict(status="REJECTED",line=message["pos"]["line"],reason=detail)
    need(len(messages)==len(statements),"Lean did not return one axiom report for every requested theorem.")
    verified=[]
    for i,(m,stmt) in enumerate(zip(messages,statements,strict=True)):
        match=AXIOM_REPORT.fullmatch(m["data"])
        need(m["severity"]=="information" and m["pos"]==dict(line=start+i,column=0)
             and match and match[1]==stmt["name"],"Lean's report did not match the declared theorem.")
        names=sorted(match[2].split(", ")) if match[2] else []
        need(set(names)<=AXIOMS,"The proof used a new axiom or a placeholder.")
        verified.append(dict(**stmt,axioms=names))
    return dict(status="VERIFIED",theorems=verified,checked_sha256=sha(text))


def lean_controls(env):
    positive="import Std\ntheorem calibration (x : Int) : x + 1 = 1 + x := by omega"
    good=lean_check(positive,[dict(name="calibration")],env)
    bad=lean_check("import Std\ntheorem broken : (3 : Nat) = 4 := by rfl",[dict(name="broken")],env)
    need(good["status"]=="VERIFIED" and bad["status"]=="REJECTED" and bad["line"]==2
         and "rfl" in bad["reason"],"The Lean controls did not distinguish a false equality.")
    return "Valid equality accepted. Invalid equality rejected."


def proof_scope(body, statements):
    # Retain the definitions and each theorem type. A draft correction may
    # replace proof terms, never make the proposition easier or alter the model.
    chunks=re.split(r"(?m)^(?=[ \t]*(?:theorem|lemma|def|end|namespace|import)\s)",body)
    protected=[x.split(":=",1)[0] if re.match(r"\s*(theorem|lemma)\s",x) else x for x in chunks]
    return sha("\n".join(" ".join(x.split()) for x in protected if x.strip())+
               "\n".join(x["statement_sha256"] for x in statements))


def standalone(source, chain, env, required=None):
    need(chain is None or chain.strip()==tools.TOOLCHAIN, "The requested lean-toolchain does not match the pinned compiler.")
    body,statements=declarations(source)
    bound=proof_scope(body,statements)
    if required is not None:
        # Exact header matching covers just one literal declaration in an
        # ordinary standalone context. Additional local definitions, namespaces
        # or unexpected declarations can change that context.
        if (len(statements)!=1 or statements[0]["statement"]!=required or
            re.search(r"(?m)^\s*(?:namespace|def)\s",body)):
            return dict(status="VIOLATION",scope=bound,
                reason="The standalone declaration differs from the exact statement requested. A weaker proposition cannot substitute for it.")
    if re.search(r"\b(?:sorry|admit|sorryAx)\b",body):
        return dict(status="VIOLATION",scope=bound,reason="The proof contains a placeholder. Remove sorry or admit and prove the statement.")
    info=lean_check(body,statements,env)
    info["scope"]=bound
    if info["status"]=="REJECTED":
        info.update(status="VIOLATION",reason="Lean rejected line "+str(info["line"])+" · "+info["reason"])
    else:
        info["reason"]="Lean checked the named declarations. Their relationship to the requested behavior needs review."
    return info


def statement(rule, model):
    names=["x"+str(i) for i in range(len(rule["parameters"]))]
    params=" ".join(f"({n} : Int)" for n in names)
    domain=" ".join(f"(_h{i} : {bounds[0]} ≤ {n} ∧ {n} ≤ {bounds[1]})"
                    for i,(n,bounds) in enumerate(zip(names,rule["ranges"])) if bounds)
    left=expr.render(model,True)
    right=expr.render(rule["expression"],True)
    # Make the type explicit even for constant-returning functions.
    return f"theorem iceblock_equivalence {params} {domain} : ({left} : Int) = ({right} : Int)"


def lean_model(rule,model,env):
    stmt=statement(rule,model)
    expected=rule["expression"]
    record=dict(name="iceblock_equivalence",statement=stmt,statement_sha256=sha(stmt))
    # Reversing the arguments to min or max should not require an expensive
    # case split over every tier. Always send the ORIGINAL equality to Lean.
    steps=[]
    if model==expected:
        steps=["rfl"]
    else:
        bounds=[name for name in ("min","max") if "("+name+" " in stmt]
        if bounds:steps.append("simp only ["+", ".join("Int."+n+"_comm" for n in bounds)+"]")
        steps += (["grind","omega"] if len(stmt)>250 else ["omega","grind"])
    result={}
    for step in steps:
        source="import Std\n"+stmt+" := by "+step
        try:
            result=lean_check(source,[record],env)
        except Unavailable:
            # No compiler or non-matching proof output never earns credit.
            if step==steps[-1]:raise
            continue
        if result["status"]=="VERIFIED":break
    if result.get("status")!="VERIFIED":
        return dict(status="INCONCLUSIVE",reason="Lean could not discharge this expression equality. A tactic failure is not a counterexample.",
                    statement=stmt)
    result["source"]=source
    result["reason"]="The translated integer expression equals the reviewed rule under the displayed assumptions."
    return result


def z3_controls(z3):
    x=z3.Int("control")
    solver=z3.Solver()
    solver.set(timeout=1500)
    solver.add(x>=0, x<=10, x+1 != 1+x)
    need(solver.check()==z3.unsat,"The solver rejected its matching control.")
    solver=z3.Solver()
    solver.set(timeout=1500)
    solver.add(x>=0, x<=10, x+1 != z3.If(x==7,9,x+1))
    need(solver.check()==z3.sat and solver.model()[x].as_long()==7,
         "The solver did not find the planted boundary error.")
    return "Equivalent control proved. Planted fault at 7 found."


def z3_model(z3,rule,model):
    xs=[z3.Int("x"+str(i)) for i in range(len(rule["parameters"]))]
    solver=z3.Solver()
    solver.set(timeout=2500)
    for x,bounds in zip(xs,rule["ranges"]):
        if bounds:
            solver.add(bounds[0]<=x,x<=bounds[1])
    need(solver.check()==z3.sat,"The modeled input domain was not reachable.")
    source=expr.evaluate(model,xs,z3)
    reference=expr.evaluate(rule["expression"],xs,z3)
    solver.add(source!=reference)
    answer=solver.check()
    if answer==z3.unsat:
        return dict(status="VERIFIED",reason="Z3 proved the model and rule agree throughout the stated integer domain.")
    need(answer==z3.sat,"Z3 could not decide the stated problem.")
    found=solver.model()
    args=[found.eval(x,model_completion=True).as_long() for x in xs]
    need(expr.applies(rule,args) and expr.expected(rule,args)!=expr.evaluate(model,args),
         "The solver witness could not be reconstructed within the runtime input budget.")
    return dict(status="WITNESS",args=args,expected=expr.expected(rule,args),
                predicted=expr.evaluate(model,args),reason="The model predicts a counterexample. Replay it against the implementation.")
