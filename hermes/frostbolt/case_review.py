"""Check numeric literals in brand new unit tests before requesting permission.

Only a frozen rule sets an expected value. Never take it from the candidate or
change imported suites, examples, properties, assertions or test arguments.
"""
from __future__ import annotations
import ast
import json
from pathlib import Path
import secrets
from . import contracts,project,trials
from .kit import sha
from .store import require,checkfile

def integer(node):
    if type(node) is ast.Constant and contracts.integer(node.value):return node.value
    if type(node) is ast.UnaryOp and type(node.op) is ast.USub and type(node.operand) is ast.Constant and contracts.integer(node.operand.value):
        return -node.operand.value
    raise ValueError

def named(node,name):
    return type(node) is ast.Name and node.id==name

def method(node,name):
    return type(node) is ast.Call and not node.keywords and type(node.func) is ast.Attribute and named(node.func.value,"self") and node.func.attr==name

def table_method(fn,rule):
    """Only a plain, order-preserving unittest table loop (optionally with subTest)."""
    if not fn.name.startswith("assert") or fn.decorator_list or len(fn.body)!=1 or len(fn.args.args)!=2:return False
    if fn.args.args[0].arg!="self" or fn.args.defaults or fn.args.kwonlyargs or fn.args.vararg or fn.args.kwarg or fn.args.posonlyargs:return False
    loop=fn.body[0]
    if type(loop) is not ast.For or loop.orelse or len(loop.body)!=1 or not named(loop.iter,fn.args.args[1].arg):return False
    if type(loop.target) is not ast.Tuple or not all(type(x) is ast.Name for x in loop.target.elts):return False
    fields=[x.id for x in loop.target.elts]
    if len(fields)!=len(rule["parameters"])+1 or len(set(fields))!=len(fields) or rule["call"] in fields:return False
    line=loop.body[0]
    if type(line) is ast.With and len(line.items)==len(line.body)==1:
        cmd=line.items[0].context_expr
        if (type(cmd) is not ast.Call or type(cmd.func) is not ast.Attribute or cmd.func.attr!="subTest"
                or not named(cmd.func.value,"self") or line.items[0].optional_vars):return False
        line=line.body[0]
    if type(line) is not ast.Expr or not method(line.value,"assertEqual") or len(line.value.args)!=2:return False
    call,expected=line.value.args
    return (named(expected,fields[-1]) and type(call) is ast.Call and named(call.func,rule["call"]) and
            not call.keywords and len(call.args)==len(fields)-1 and all(named(a,b) for a,b in zip(call.args,fields)))

def values(tree,rule):
    func=rule["call"]
    module=Path(rule["file"]).stem
    imports=[n for n in tree.body if type(n) is ast.ImportFrom and n.module==module and not n.level and
            len(n.names)==1 and n.names[0].name==func and not n.names[0].asname]
    if len(imports)!=1 or Path(rule["file"]).name!=rule["file"]:return
    for n in ast.walk(tree):
        if isinstance(n,ast.Name) and n.id==func and not isinstance(n.ctx,ast.Load):return
        if isinstance(n,(ast.FunctionDef,ast.ClassDef,ast.AsyncFunctionDef)) and n.name==func:return
        if isinstance(n,ast.arg) and n.arg==func:return
        if isinstance(n,ast.alias) and (n.asname==func or n.name=="*" or
                (not n.asname and n.name.split(".")[0]==func and n is not imports[0].names[0])):return
    for cls in tree.body:
        if not (type(cls) is ast.ClassDef and not cls.decorator_list and len(cls.bases)==1 and
                ast.unparse(cls.bases[0])=="unittest.TestCase"):continue
        names=[n.name for n in cls.body if type(n) is ast.FunctionDef]
        if len(names)!=len(set(names)) or "assertEqual" in names or "subTest" in names:continue
        helpers={f.name for f in cls.body if type(f) is ast.FunctionDef and table_method(f,rule)}
        for fn in cls.body:
            if type(fn) is not ast.FunctionDef or not fn.name.startswith("test") or fn.decorator_list:continue
            for line in fn.body:
                if type(line) is not ast.Expr or type(line.value) is not ast.Call:continue
                t=line.value
                if method(t,"assertEqual") and len(t.args)==2:
                    call,expected=t.args
                    if type(call) is ast.Call and named(call.func,func) and not call.keywords:
                        yield call.args,expected
                if any(method(t,h) for h in helpers) and len(t.args)==1 and type(t.args[0]) in (ast.List,ast.Tuple):
                    for row in t.args[0].elts:
                        if type(row) is ast.Tuple and row.elts:yield row.elts[:-1],row.elts[-1]

def examine(source,rule):
    """Return only cheap, unambiguous line-local edits to expected integer literals."""
    if len(source.encode())>65536 or "\r" in source:return source,[]
    tree=ast.parse(source)
    lines=source.encode().split(b"\n")
    changes=[]
    for nodes,expected in values(tree,rule):
        try:
            args=list(map(integer,nodes))
            proposed=integer(expected)
        except ValueError:continue
        if not contracts.applies(rule,args):continue
        result=contracts.expected(rule,args)
        if not contracts.integer(result) or proposed==result:continue
        if expected.lineno!=expected.end_lineno:continue
        a,b=expected.col_offset,expected.end_col_offset
        if lines[expected.lineno-1][a:b]!=str(proposed).encode():continue
        changes.append(dict(line=expected.lineno,start=a,end=b,call=rule["call"],args=args,
                            proposed=proposed,expected=result,rule=rule["id"]))
        if len(changes)>24:return source,[]
    for r in reversed(changes):
        i=r["line"]-1
        lines[i]=lines[i][:r["start"]]+str(r["expected"]).encode()+lines[i][r["end"]:]
    revised=b"\n".join(lines).decode()
    if changes:ast.parse(revised)
    return revised,changes

def prepare(flow,files,job):
    v,s=flow.view,flow.s
    if (v.get("form")!="project" or v["inplace"] or v["kind"]!="change" or not v.get("automaticRepair") or
        not v.get("trialDrafts") or v["mode"]!="auto" or flow.pause_after or v.get("sourceOnly")):return files
    draft=v["trialDrafts"][-1]
    evidence=draft.get("examples") or {}
    if (draft["job"]!=job or draft["round"]!=v["round"] or draft["artifact"]!=project.digests(files)
        or evidence.get("outcome")!="TESTED"):return files
    suite=trials.verify(v,s)
    verified={item["id"] for item in evidence.get("verification",[]) if
        {r["method"]:r["status"] for r in item["results"]}=={"Hypothesis":"TESTED","Lean":"VERIFIED","Z3":"VERIFIED"}}
    rules=[r for r in suite["obligations"] if r["id"] in verified and "expression" in r and r["file"] in files]
    if not rules:return files
    result=dict(files)
    notes=[]
    for name,source in files.items():
        if not (Path(name).name.startswith("test_") and name.endswith(".py") and name in s["newFiles"] and
                name in s["approvedTargets"] and name not in v.get("protected",[]) and
                s["stamp"][name]==sha(b"\n" if s.get("procedureFolder") else b"")):continue
        for rule in rules:
            try:fixed,changes=examine(result[name],rule)
            except (TypeError,ValueError,RecursionError,SyntaxError,UnicodeError):continue
            if not changes:continue
            if len(changes)+len(notes)>24:return files
            notes.extend(dict(row,file=name) for row in changes)
            result[name]=fixed
    if not notes:return files
    summary=dict(round=v["round"],job=job,suite=s["suite"]["sha256"],changes=notes,
                 before=project.digests(files),after=project.digests(result))
    path=project.save(Path(s["review"])/("proposed-tests-"+secrets.token_hex(8)+".json"),
        dict(summary=summary,original={r["file"]:files[r["file"]] for r in notes}))
    v["setup"]["testDraft"]=summary
    s["testDraftRecord"]=dict(path=path,sha256=sha(Path(path).read_bytes()))
    flow.log("evidence","Iceblock","Checked new test expectations against the frozen rule",
             str(len(notes))+" numeric corrections in the uncommitted test draft. Existing suites and frozen checks are unchanged.",job)
    flow.save()
    return result

def verify(v,s):
    info=(v.get("setup") or {}).get("testDraft")
    record=s.get("testDraftRecord")
    if not info and not record:return
    error="The new test expectation record changed."
    require(info and record and info["round"]==v["round"] and info["suite"]==s["suite"]["sha256"],error)
    path=Path(record["path"])
    require(path.parent==Path(s["review"]) and path.resolve()==path and checkfile(path).is_file(),error)
    raw=path.read_bytes()
    require(sha(raw)==record["sha256"] and json.loads(raw)["summary"]==info,error)
