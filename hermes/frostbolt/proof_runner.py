"""One independent pass. No original checkout or project-supplied commands are loaded."""
from __future__ import annotations

from collections import OrderedDict
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import proof_tools as tools
from proof_tools import need, Unavailable
import provers
import contracts
import trial_runner

def encoded(value):
    return json.dumps(value,ensure_ascii=False,allow_nan=False,sort_keys=True,separators=(",",":")).encode()


def digest(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def load_wheels(root):
    """Validate the private cache before loading either solver or generator."""
    root=Path(root)
    env=root/'iceblock/.venv'
    packages=env/'lib/python3.14/site-packages'
    receipt=root/'.wheels'
    need(root.resolve(strict=True)==root and receipt.resolve(strict=True)==receipt
         and packages.resolve(strict=True)==packages,"The private Python tool environment moved.")
    files={}
    for p in sorted(env.rglob("*")):
        k=p.relative_to(env).as_posix()
        if p.is_symlink():
            need(k.startswith("bin/") or k=="lib64","Unrecognized verification library link.")
            files[k]="link "+os.readlink(p)
        elif p.is_file():
            files[k]=tools.filehash(p)
        else:
            need(p.is_dir(),"Unexpected entry in the private toolkit.")
    need(receipt.read_text()==digest(files),"The private verifier cache changed.")
    need(files.get("lib/python3.14/site-packages/z3/__init__.py")==tools.filehash(HERE/"z3_link.py"),
         "The private solver bridge changed.")
    sys.path.append(str(packages))


def vectors(rule):
    from hypothesis import given, settings, strategies as st, Phase, __version__
    need(__version__=="6.177.1","The generator version changed.")
    collected=OrderedDict()
    def add(args):
        collected[encoded(args)]=args
    if "expression" in rule:
        limits=[b or [-10_000,10_000] for b in rule["ranges"]]
        strategy=st.tuples(*(st.integers(min_value=a,max_value=b) for a,b in limits))
        center=[max(a,min(0,b)) for a,b in limits]
        add(center)
        for sample in rule.get("rule_examples",[]):
            need(sample["expect"]==contracts.expected(rule,sample["args"]),"A derived boundary case changed.")
            add(sample["args"])
        for i,(low,high) in enumerate(limits):
            for n in [low,high,low+1,high-1,0,-1,1]:
                if low<=n<=high:
                    add([*center[:i],n,*center[i+1:]])
    elif rule["operation"]=="sorted":
        strategy=st.tuples(st.lists(st.integers(-100,100),max_size=14))
        for arg in [[],[0],[4,4,-1],[3,2,1]]:add([arg])
    else:
        strategy=st.tuples(st.text(alphabet="AaBbCcXxZzKk 01_-,.!?\t\n",max_size=28))
        for arg in [""," ","x"," a ","a B !","\tA\n"]:add([arg])

    @settings(derandomize=True, database=None, max_examples=52, deadline=None, phases=(Phase.generate,))
    @given(strategy)
    def collect(values):
        add(list(values))
    collect()
    if "expression" in rule:
        # Exercise piecewise boundaries in the agreed RULE, independently of
        # the implementation. Use a nonzero context as well as the origin so
        # an early return in another parameter cannot hide every threshold.
        context=[max(a,min(1,b)) for a,b in limits]
        hints=[[] for _ in limits]
        def thresholds(e):
            if type(e) is not list:return
            if e[0] in ("min","max","if"):
                a,b=e[2:4] if e[0]=="if" else e[1:3]
                if type(a) is int:a,b=b,a
                if type(b) is int:
                    # Include translated tier edges, e.g. min(max(n-10,0),30).
                    while type(a) is list and a[0] in ("min","max","+","-") and type(a[2]) is int:
                        if a[0] in ("+","-"):b+=a[2] if a[0]=="-" else -a[2]
                        a=a[1]
                    if type(a) is str:
                        i=int(a[1:])
                        if b not in hints[i]:hints[i].append(b)
            for arg in e[1:]:thresholds(arg)
        thresholds(rule["expression"])
        for i,values in enumerate(hints):
            low,high=rule["ranges"][i] or (-1_000_000_000,1_000_000_000)
            for pivot in values:
                for n in (pivot,pivot-1,pivot+1):
                    if low<=n<=high and len(collected)<150:
                        add([*context[:i],n,*context[i+1:]])
    return list(collected.values())


def isolated(rule, source, inputs, env):
    kind=rule["language"]
    if kind=="ts":
        source=trial_runner.typescript(source,env)
        need(isinstance(source,str),"The property needs a standalone TypeScript function.")
        kind="js"
    raw=dict(kind=kind,code=source,name=rule["call"],batch=True,args=inputs)
    if kind=="js" and rule.get("precision_examples"):raw["exact_integers"]=True
    out=trial_runner.child([sys.executable,"-IBS",HERE/"cell.py"],raw,6,env)
    if type(out) is dict and "gap" in out:
        raise Unavailable(str(out["gap"])[:180])
    need(type(out) is dict and set(out)=={"batch"} and len(out["batch"])==len(inputs),
         "No complete, isolated property observation.")
    return out["batch"]


def controls(language,env,exact=False):
    rule=dict(language=language,call="sample")
    args=[[0],[-2],[3]]
    good="def sample(n): return n+1" if language=="py" else "function sample(n){return n+1;}"
    healthy=isolated(rule,good,args,env)
    faulty=isolated(rule,good.replace("+1","+2"),args,env)
    need(healthy==[{"value":i} for i in (1,-1,4)] and faulty==[{"value":i} for i in (2,0,5)],
         "The function controls did not distinguish a known error.")
    if exact:
        rule["precision_examples"]=True
        top=contracts.JS_SAFE
        exact_good=("function sample(n){return BigInt(n)+2n;}" if language=="js" else "def sample(n): return n+2")
        bad=("function sample(n){return n+2;}" if language=="js" else "def sample(n): return n+1")
        need(isolated(rule,exact_good,[[top]],env)==[{"value":top+2}] and
             isolated(rule,bad,[[top]],env)==[{"value":top+1}],
             "Exact integer calibration failed at the JavaScript precision boundary.")
        return "The three known values and offset control passed. The exact answer and its one-unit error were distinguished."
    return "Three known values agreed. The offset error was detected."


def gap(reason):
    return dict(status="INCONCLUSIVE",reason=reason)


def attempt(fn,reason):
    try:
        return fn()
    except (Unavailable,contracts.Unsupported) as e:
        return gap(str(e)[:256])
    except (Exception,RecursionError):
        return gap(reason)


def sample(rule,source,witness,model,env):
    # Never derive the expected observation from the candidate or from a solver prediction.
    inputs=vectors(rule)
    need(2<=len(inputs)<=150 and all(contracts.applies(rule,v) for v in inputs),
         "No usable generated input domain.")
    wide=contracts.precision_inputs(rule)
    for args in wide:
        if args not in inputs:inputs.append(args)
    for prior in rule.get("regressions", []):
        need(contracts.measured_input(rule,prior), "The prior counterexample belongs to another domain.")
        if prior not in inputs:inputs.append(prior)
    if witness is not None and witness["args"] not in inputs:
        inputs.append(witness["args"])
    answers=[]
    for start in range(0,len(inputs),96):
        answers.extend(isolated(rule,source,inputs[start:start+96],env))
    mismatches=[]
    prediction=True
    precision=[]
    for args,row in zip(inputs,answers,strict=True):
        need(type(row) is dict and set(row) in ({"value"},{"defect"}),"The isolated example could not run.")
        expected=contracts.expected(rule,args)
        if model is not None and encoded({"value":contracts.evaluate(model,args)})!=encoded(row):
            prediction=False
        if args in wide:
            precision.append(dict(args=args,exact=str(expected),observed=encoded(row).decode()))
        if encoded({"value":expected})!=encoded(row):
            mismatches.append(dict(args=args,expected=expected,observed=row))
    result=dict(count=len(inputs),inputs_sha256=digest(inputs),observations_sha256=digest(answers),
                model_agreed=prediction if model is not None else None,
                # Store actual vectors with the result. Bound the displayed preview in the parent.
                inputs=inputs)
    if precision:result["precision"]=precision
    if mismatches:
        first=min(mismatches,key=lambda m:len(encoded(m["args"])))
        if first["args"] in wide:
            got=encoded(first["observed"]).decode()[:100]
            why=("Exact integer "+str(first["expected"])+" required. Observed "+got+
                 ". Preserve integer precision before arithmetic, including results beyond Number.MAX_SAFE_INTEGER.")
            return dict(**result,status="VIOLATION",witness=first,failed=len(mismatches),reason=why)
        return dict(**result,status="VIOLATION",witness=first,failed=len(mismatches),
                    reason="Generated input "+encoded(first["args"]).decode()[:105]+" contradicted the reviewed property.")
    return dict(**result,status="TESTED",reason="The isolated function matched the rule on "+str(len(inputs))+" inputs.")


def run_case(rule, source, chain, env, calibrated, ready):
    methods=rule["methods"]
    rows=[]
    def once(key,fn):
        if key not in calibrated:
            calibrated[key]=attempt(fn,"The positive and negative controls were unavailable.")
        return calibrated[key]
    def run(name,fn,reason,key,calibrate):
        control=once(key,calibrate)
        if isinstance(control,dict):
            record=dict(control)
        else:
            record=attempt(fn,reason)
            record["control"]=control
        record.update(method=name)
        rows.append(record)
        return record
    def lean(fn):
        return run("Lean",fn,"The approved compiler or its isolated process was unavailable.",
                   "Lean",lambda:provers.lean_controls(env))
    if not source or not source.strip():
        return [dict(method=m,**gap("No candidate source is available for this rule.")) for m in methods]
    if rule["kind"]=="lean":
        lean(lambda:provers.standalone(source,chain,env,rule.get("required_statement")))
        return rows
    if len(source.encode())>65536:
        return [dict(method=m,**gap("Select a standalone module up to 64 KiB.")) for m in methods]

    model=None
    witness=None
    if "Z3" in methods:
        try:
            model=contracts.python_model(source,rule["call"],len(rule["parameters"]))
        except Exception as e:
            message=str(e) if isinstance(e,contracts.Unsupported) else "The source has no supported integer translation."
            rows.extend(dict(method=method,**gap(message)) for method in ("Z3","Lean"))
    if model is not None:
        def z3(controls=False):
            need(ready,"The private solver environment could not be validated.")
            import z3
            return provers.z3_controls(z3) if controls else provers.z3_model(z3,rule,model)
        solved=run("Z3",z3,"The approved Python solver is unavailable.","Z3",lambda:z3(True))
        if solved["status"]=="WITNESS":
            witness=solved
    def test():
        need(ready,"The private property environment could not be validated.")
        return sample(rule,source,witness,model,env)
    precise=bool(rule.get("precision_examples"))
    samples=run("Hypothesis",test,"The generated property could not be measured.",
                "Hypothesis-"+rule["language"]+("-exact" if precise else ""),
                lambda:controls(rule["language"],env,precise))
    if model is not None:
        solved["model"]=contracts.render(model)
        solved["reference"]=contracts.render(rule["expression"])
        if witness is not None:
            def replay():
                need(contracts.applies(rule,witness["args"]),"The solver result needs another domain.")
                actual=isolated(rule,source,[witness["args"]],env)[0]
                need(encoded(actual)==encoded({"value":witness["predicted"]}),
                     "The isolated function did not confirm the solver's prediction.")
                return dict(status="VIOLATION",reason="Replayed the solver counterexample in the isolated function.",
                    witness=dict(args=witness["args"],expected=witness["expected"],observed=actual))
            solved.update(attempt(replay,"The solver witness did not replay."))
        if solved["status"]=="VIOLATION":
            rows.append(dict(method="Lean",**gap("A counterexample disproved equivalence. Repair before proving.")))
        elif samples.get("model_agreed") is not True or samples["status"]!="TESTED":
            if solved["status"]=="VERIFIED":
                solved.update(gap("No matching implementation replay for this model."))
            rows.append(dict(method="Lean",**gap("The translation was not confirmed by execution.")))
        else:
            result=lean(lambda:provers.lean_model(rule,model,env))
            result["model"]=contracts.render(model)
            result["reference"]=contracts.render(rule["expression"])
    return sorted(rows,key=lambda x:methods.index(x["method"]))


def main(req):
    try:
        load_wheels(req["kit"])
        ready=True
    except Exception:
        ready=False
    records=[]
    checked={}
    for case in req["obligations"]:
        name=case["file"]
        source=req["files"].get(name)
        chain=req["files"].get(case["toolchain"],"") if case.get("toolchain") else None
        with tempfile.TemporaryDirectory(prefix="check-") as d:
            env=dict(PATH="/usr/bin:/bin",HOME=d,TMPDIR=d,LANG="en_US.UTF-8",LC_ALL="en_US.UTF-8")
            rows=run_case(case,source,chain,env,checked,ready)
        records.append(dict(id=case["id"],source_sha256=provers.sha(source or ""),results=rows))
    return records


if __name__=="__main__":
    try:
        result=main(json.loads(sys.stdin.buffer.read()))
        sys.stdout.buffer.write(encoded(result))
    except Exception:
        sys.exit(2)
