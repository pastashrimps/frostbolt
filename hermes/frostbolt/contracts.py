"""Small, total expressions for independent expectations and integer program models.

No project expression reaches Python eval, the Lean parser or the solver. Parse
once, validate every node and render from an algebra with no I/O or free names.
"""
from __future__ import annotations
import ast
import json
import keyword
import re
from pathlib import PurePosixPath


class Unsupported(ValueError):
    pass


def require(test, text="Outside the supported integer expression language."):
    if not test:
        raise Unsupported(text)


def integer(value):
    return type(value) is int and abs(value) <= 1_000_000_000


def expression(node, names, depth=0):
    require(depth <= 16)
    part = lambda n: expression(n, names, depth+1)
    if type(node) is ast.Name:
        require(node.id in names)
        return names[node.id]
    if type(node) is ast.Constant:
        require(integer(node.value))
        return node.value
    if type(node) is ast.UnaryOp and type(node.op) in (ast.UAdd, ast.USub):
        val = part(node.operand)
        if type(node.op) is ast.UAdd:
            return val
        return -val if type(val) is int else ["-", 0, val]
    if type(node) is ast.BinOp:
        op = {ast.Add:"+",ast.Sub:"-",ast.Mult:"*"}.get(type(node.op))
        require(op)
        a, b = part(node.left), part(node.right)
        require(op != "*" or type(a) is int or type(b) is int,
                "Products of two variables need a separately reviewed model.")
        return [op, a, b]
    if type(node) is ast.Call and type(node.func) is ast.Name:
        name = node.func.id
        require(name not in names and not node.keywords and name in ("abs","min","max"))
        if name == "abs":
            require(len(node.args) == 1)
            x = part(node.args[0])
            return ["max",x,["-",0,x]]
        require(2 <= len(node.args) <= 5)
        value = part(node.args[0])
        for arg in node.args[1:]:
            value = [name, value, part(arg)]
        return value
    if type(node) is ast.IfExp:
        return condition(node.test, names, part(node.body), part(node.orelse), depth+1)
    raise Unsupported("A call or operation needs a reviewed model.")


def condition(test, names, yes, no, depth):
    require(depth<=20)
    if type(test) is ast.BoolOp and type(test.op) in (ast.And,ast.Or):
        # Encode the predicate once. Duplicating a pricing expression for each
        # inactive path can blow the proof budget for a small multi-input guard.
        both=type(test.op) is ast.And
        require(2<=len(test.values)<=8)
        cond=int(both)
        for value in reversed(test.values):
            cond=size(condition(value,names,cond if both else 1,0 if both else cond,depth+1))
        return ["if","==",cond,1,yes,no]
    require(type(test) is ast.Compare and len(test.ops)==1)
    symbol = {ast.Lt:"<",ast.Gt:">",ast.LtE:"<=",ast.GtE:">=",ast.Eq:"==",ast.NotEq:"!="}.get(type(test.ops[0]))
    require(symbol)
    return ["if",symbol,expression(test.left,names,depth+1),expression(test.comparators[0],names,depth+1),yes,no]


def size(expr, limit=96):
    pending = [expr]
    count = 0
    while pending:
        item = pending.pop()
        count += 1
        require(count <= limit, "Use a smaller arithmetic model.")
        if type(item) is list:
            pending.extend(item[1:])
    return expr


def parse_rule(source, parameters):
    require(type(source) is str and 0<len(source)<=260 and
            re.fullmatch(r"[A-Za-z0-9_ +*()=<>!,.-]+",source), "Use a short integer formula.")
    require(type(parameters) is list and 1<=len(parameters)<=4 and
            all(type(x) is str and re.fullmatch("[a-zA-Z][a-zA-Z_0-9]{0,30}",x)
                and not keyword.iskeyword(x) and x not in ("min","max","abs") for x in parameters)
            and len(set(parameters))==len(parameters), "Use distinct integer argument names.")
    tree=ast.parse(source.strip(),mode="eval")
    require(sum(1 for _ in ast.walk(tree))<=96)
    return size(expression(tree.body,{n:"x"+str(i) for i,n in enumerate(parameters)}))


def body(statements, names, depth=0):
    require(statements and depth < 16)
    head,*rest=statements
    if type(head) is ast.Return:
        require(not rest)
        return size(expression(head.value,names))
    if type(head) is ast.If:
        # Terminal branches and early returns. Nested guards with a common
        # fall-through are equivalent to a short-circuit conjunction.
        require(not head.orelse or not rest)
        tests=[head.test]
        inner=head
        while not inner.orelse and len(inner.body)==1 and type(inner.body[0]) is ast.If and not inner.body[0].orelse:
            inner=inner.body[0]
            tests.append(inner.test)
        test=tests[0] if len(tests)==1 else ast.BoolOp(op=ast.And(),values=tests)
        yes=body(inner.body,names,depth+1)
        no=body(head.orelse or rest,names,depth+1)
        return size(condition(test,names,yes,no,0))
    if type(head) is ast.Assign and len(head.targets)==1 and type(head.targets[0]) is ast.Name:
        target=head.targets[0].id
        require(target not in ("min","max","abs"))
        return body(rest,{**names,target:size(expression(head.value,names))},depth+1)
    if type(head) in (ast.AugAssign, ast.AnnAssign) and type(head.target) is ast.Name:
        # The algebra contains only immutable integers. Expand a local update
        # using its PREVIOUS value, with exactly the ordinary expression limits.
        # No subscript, attribute, alias, mutable object or overloaded operator.
        target=head.target.id
        require(target not in ("min","max","abs"))
        value=head.value
        if type(head) is ast.AugAssign:
            require(target in names, "The accumulator has no integer starting value.")
            value=ast.BinOp(left=ast.Name(id=target,ctx=ast.Load()),op=head.op,right=value)
        else:
            require(type(head.annotation) is ast.Name and head.annotation.id=="int" and value is not None)
        return body(rest,{**names,target:size(expression(value,names))},depth+1)
    raise Unsupported("Model supports integer expressions, local values and returning branches.")


def python_model(source, call, count):
    """Refuse imports, shadowed builtins, dispatch, mutable globals and unmodeled code."""
    require(0<len(source.encode())<=65536 and source.isascii(), "A small ASCII Python module is required for translation.")
    tree=ast.parse(source)
    target=None
    for node in tree.body:
        if type(node) is ast.Expr and type(node.value) is ast.Constant and type(node.value.value) is str:
            continue
        # Ignore only the common inert __main__ entry point.
        if type(node) is ast.If and ast.unparse(node.test)=="__name__ == '__main__'" and not node.orelse:
            continue
        require(type(node) is ast.FunctionDef and node.name not in ("abs","min","max") and not node.decorator_list
                and not node.type_params and not node.args.defaults and not node.args.kwonlyargs
                and not node.args.vararg and not node.args.kwarg,
                "Imports, globals or a complex signature need a separate model.")
        args = [*node.args.posonlyargs,*node.args.args]
        require(all(x is None or type(x) is ast.Name and x.id=="int"
                    for x in [node.returns,*(arg.annotation for arg in args)]))
        if node.name==call:
            require(target is None and len(args)==count, "The integer interface differs from the contract.")
            require(all(a.arg not in ("min","max","abs") for a in args))
            stmts=node.body
            if stmts and type(stmts[0]) is ast.Expr and type(stmts[0].value) is ast.Constant and type(stmts[0].value.value) is str:
                stmts=stmts[1:]
            require(len(list(ast.walk(node)))<=240)
            target=body(stmts,{a.arg:"x"+str(i) for i,a in enumerate(args)})
    require(target is not None, "No matching Python function was found.")
    return target


def evaluate(expr, values, solver=None):
    if type(expr) is int:
        return expr
    if type(expr) is str:
        return values[int(expr[1:])]
    op=expr[0]
    def read(i):return evaluate(expr[i], values,solver)
    def choose(test,yes,no):
        if solver is not None and type(test) is not bool:
            return solver.If(test,yes,no)
        return yes if test else no
    if op=="if":
        a,b=read(2),read(3)
        cond={"==":a==b,"!=":a!=b,"<":a<b,">":a>b,"<=":a<=b,">=":a>=b}[expr[1]]
        return choose(cond,read(4),read(5))
    a,b=read(1),read(2)
    if op=="+":return a+b
    if op=="-":return a-b
    if op=="*":return a*b
    if op=="min":return choose(a<=b,a,b)
    if op=="max":return choose(a>=b,a,b)
    raise Unsupported("Unsupported operation.")


def render(expr, lean=False):
    if type(expr) is int:
        return "("+str(expr)+")" if expr<0 else str(expr)
    if type(expr) is str:
        require(re.fullmatch("x[0-3]",expr))
        return expr
    def read(i):return render(expr[i],lean)
    op=expr[0]
    if op=="if":
        rel={"<":"<",">":">","==":"=","!=":"≠","<=":"≤",">=":"≥"}[expr[1]] if lean else expr[1]
        cond=f"{read(2)} {rel} {read(3)}"
        return f"(if {cond} then {read(4)} else {read(5)})" if lean else f"({read(4)} if {cond} else {read(5)})"
    a,b=read(1),read(2)
    if op in ("min","max"):
        return f"({op} {a} {b})" if lean else f"{op}({a}, {b})"
    require(op in ("+","-","*"))
    return f"({a} {op} {b})"


OPERATIONS={"trim":"Remove surrounding whitespace","uppercase":"Convert to uppercase",
            "lowercase":"Convert to lowercase","reverse":"Reverse a string",
            "sorted":"Sort an integer list in ascending order, preserving duplicates"}


def expected(row,args):
    if "expression" in row:
        return evaluate(row["expression"],args)
    x=args[0]
    return {"trim":str.strip,"uppercase":str.upper,"lowercase":str.lower,"reverse":lambda s:s[::-1],
            "sorted":sorted}[row["operation"]](x)


def applies(row,args):
    if "expression" in row:
        return len(args)==len(row["ranges"]) and all(integer(x) and (not bounds or bounds[0]<=x<=bounds[1])
                   for x,bounds in zip(args,row["ranges"]))
    if len(args)!=1:return False
    if row["operation"]=="sorted":
        return type(args[0]) is list and all(integer(n) for n in args[0])
    return type(args[0]) is str


JS_SAFE = (1 << 53) - 1


def precision_examples(rule):
    """Find up to three exact integer answers a binary64 return value cannot represent.

    All arguments are individually safe JS integers. This is a small fixed
    search inside an unrestricted rule, never a widening of designer input
    bounds, a new language for expressions or an assumption about the source.
    """
    bounds=rule.get("ranges") or []
    if (rule.get("kind")!="property" or rule.get("language") not in ("py","js")
            or "expression" not in rule or "Hypothesis" not in rule.get("methods",[])
            or not 1<=len(bounds)<=4 or bounds!=[None]*len(rule["parameters"])):return []
    n=len(bounds)
    def points():
        for sign in (1,-1):
            for pivot in (JS_SAFE,JS_SAFE-1):
                for i in range(n):
                    vals=[0]*n
                    vals[i]=sign*pivot
                    yield vals
                    for j in range(n):
                        if j==i:continue
                        for v in (2,-2,1,-1):
                            yield [*vals[:j],v,*vals[j+1:]]
                yield [sign*pivot]*n
                # Some rules need demand and capacity high at once. Equal
                # maxima can give an exactly representable even sum.
                for i in range(n):
                    values=[sign*pivot]*n
                    values[i]=sign*(pivot-1)
                    yield values
    found=[]
    for args in points():
        answer=expected(rule,args)
        if type(answer) is not int or not 54<=answer.bit_length()<=63:continue
        # A double at this magnitude can only represent multiples of this spacing.
        if not answer % (1 << (answer.bit_length()-53)):continue
        row=dict(args=args,exact=str(answer))
        if row not in found:found.append(row)
        if len(found)==3:break
    return found


def precision_inputs(rule):
    """Only the exact fixed set recomputed from the sealed property may exceed normal bounds."""
    if "precision_examples" not in rule:return []
    actual=rule["precision_examples"]
    require(type(actual) is list and actual and len(actual)<=3)
    required=precision_examples(rule)
    require(actual==required and all(type(x) is int for row in actual for x in row["args"]),
            "The exact-integer boundary examples no longer match the property.")
    return [row["args"] for row in required]


def measured_input(rule,args):
    if applies(rule,args):return True
    return (type(args) is list and all(type(x) is int for x in args)
            and args in precision_inputs(rule))


def interaction_examples(rule,examples):
    """Pair input extremes from frozen examples. Their answers come only from the rule."""
    if "expression" not in rule or len(rule["parameters"])<2:return []
    ranges=rule["ranges"]
    origin=[max(bound[0],min(0,bound[1])) if bound else 0 for bound in ranges]
    extremes=[(min(row["args"][i] for row in examples),max(row["args"][i] for row in examples))
              for i in range(len(origin))]
    seen={tuple(row["args"]) for row in examples}
    output=[]
    def add(args):
        if len(output)>=16 or tuple(args) in seen or not applies(rule,args):return
        seen.add(tuple(args))
        answer=expected(rule,args)
        if integer(answer):output.append(dict(args=args,expect=answer))
    for i in range(len(origin)):
        for n in (-1,1):
            x=origin.copy()
            x[i]=n
            add(x)
    for p,q in [(1,1),(1,0),(0,1),(0,0)]:
        for i in range(len(origin)):
            for j in range(i+1,len(origin)):
                x=origin.copy()
                x[i],x[j]=extremes[i][p],extremes[j][q]
                add(x)
    return output

def constrained_inputs(goal,names):
    """Identify declared input restrictions before extrapolating an integer rule.

    An interval, signedness or representation in the brief can qualify an
    earlier integer declaration. Do not treat example data, an output clamp
    or a conditional branch as an input range. Leave exact bounds to a
    validated property supplied for the restricted inputs.
    """
    all_args=set(range(len(names)))
    subjects=re.compile(r"\b(?:inputs?|arguments?|args?|parameters?|operands?|each value|valid values?|"
                        r"allowed values?|neither|both|all values|domain)\b",re.I)
    params=[re.compile(r"(?<![\w#])"+re.escape(name)+r"\b",re.I) for name in names]
    result=set()
    number=r"[+\-−]?\d[\d_]*"
    interval=re.compile(number+r"\s*(?:\.\.\.?|[-–—]|to|through|thru|until)\s*"+number+
                        r"|\[\s*"+number+r"\s*,\s*"+number+r"\s*\]",re.I)
    tests=re.compile(r"(?:<=?|>=?|≤|≥)\s*(?:[-+−]?\d|zero\b)|\d\s*(?:<=?|>=?|≤|≥)|"
                     r"\b(?:between|within|only from|ranges?|bounded|below|above|at most|at least|up to|down to|"
                     r"(?:less|greater|smaller|larger|more|lower|higher) than|cannot exceed|may not exceed|"
                     r"exceeds?|caps?|capped|limits?|limited to|minimum|maximum|under|over)\b[^.;\n]{0,36}(?:\d|\bzero\b)",re.I)
    signs=re.compile(r"\b(?:non[- ]?negative|non[- ]?positive|unsigned|positive only|only positive|"
                     r"natural numbers?|cannot be negative|never negative|no negatives?)\b|"
                     r"\b(?:are|is|be|remain|must|require[ds]?|accepts?|allow(?:ed|s)?|only)\s+"
                     r"(?:(?:strictly|only|always|never|not|be|a|all)\s+){0,4}(?:negative|positive)\b",re.I)
    widths=re.compile(r"\b(?:[ui](?:nt|int)?(?:8|16|32|64|128)|(?:8|16|32|64|128)[- ]bits?|"
                      r"(?:javascript |js )?safe integers?|number\.max_safe_integer)\b",re.I)
    # A signed subset returning a specific result is a branch, e.g.
    # "Nonpositive units ship for 0." Match only complete consequences.
    # A qualifier such as "only" or a second restriction still needs review.
    branch=re.compile(r"(?:non[- ]?)?(?:positive|negative)\s+"
                      r"(?:"+"|".join(map(re.escape,names))+r"|inputs?|arguments?|values?)\s+"
                      r"(?:returns?|yields?|costs?|produces?|gives?|becomes?|ships? for|maps? to|"
                      r"(?:is|are) (?:treated as|mapped to|charged))\s+"
                      r"(?:"+number+r"|zero|nothing)(?:\s+(?:cents?|seconds?|minutes?))?[.!]?",re.I)
    for clause in re.split(r"(?<=[.!?])\s+|[\r\n;]+",goal):
        t=clause.strip()
        if not t:continue
        if branch.fullmatch(t):continue
        if re.match(r"(?i)^in \S+\.(?:json|csv|tsv|toml|md)\b",t):continue
        if re.match(r"(?i)^(?:if|when|whenever|return|output|display|show|subtract|add|multiply|"
                    r"clamp|treat|convert|count|replace|calculate|set|reset)\b",t) and not re.search(
                    r"(?i)\b(?:valid inputs?|accept only|restricted to|inputs? must|arguments? must)\b",t):continue
        general=bool(subjects.search(t))
        fields={i for i,name in enumerate(params) if name.search(t)}
        if widths.search(t) and (general or fields or re.search(r"(?i)\b(?:use|accept|require|only|integers?)\b",t)):
            result.update(all_args if general or not fields else fields)
            continue
        if not general and not fields:
            if re.search(r"(?i)\b(?:accept|allow|require|permit|reject|use)\b.{0,45}\b(?:integers?|values?|numbers?|negatives?)\b",t):
                general=True
            else:continue
        if not (interval.search(t) or tests.search(t) or signs.search(t)):continue
        if re.search(r"(?i)\bonly .{0,50}\b(?:can|may) be negative\b",t):
            result.update(all_args-fields if fields and not general else all_args)
        else:result.update(all_args if general else fields)
    return result


def validate(raw,goal,cases):
    require(type(raw) is dict and set(raw)<=
            {"file","call","basis","parameters","rule","ranges","operation"},"Use only data for a property.")
    name,call,quote=raw.get("file"),raw.get("call"),raw.get("basis")
    require(type(quote) is str and 4<=len(quote.strip())<=240 and quote.strip() in goal,
            "A property needs an exact quote from your request.")
    linked=[c for c in cases if c.get("call")==call and c["file"]==name and c["kind"] in ("py","js","ts")]
    require(len({json.dumps(c["args"],sort_keys=True) for c in linked})>=2,"A property needs two different frozen input examples for the same function.")
    item=dict(kind="property",file=name,call=call,basis=quote.strip(),language=linked[0]["kind"])
    if "operation" in raw:
        require(set(raw)=={"file","call","basis","operation"} and raw["operation"] in OPERATIONS)
        op=raw["operation"]
        item.update(operation=op,label=call+" · "+OPERATIONS[op],domain="short ASCII strings" if op!="sorted" else "short integer lists")
    else:
        params=raw.get("parameters")
        expr=parse_rule(raw.get("rule"),params)
        bounds=raw.get("ranges",[None]*len(params))
        require(type(bounds) is list and len(bounds)==len(params) and
                all(b is None or type(b) is list and len(b)==2 and all(map(integer,b)) and b[0]<b[1] for b in bounds),
                "Integer ranges must be explicit, ordered and nonempty.")
        # No dimension can silently shrink to exclude one of the reviewed examples.
        domain=", ".join(f"x{i} = {n} "+(f"in [{b[0]}, {b[1]}]" if b else "in ℤ") for i,(n,b) in enumerate(zip(params,bounds)))
        label=call+"("+", ".join(params)+") = "+raw["rule"]
        item.update(parameters=params,expression=expr,ranges=bounds,label=label,domain=domain)
        require(all(integer(c["expect"]) for c in linked),"A model must return integer values.")
    require(all(applies(item,c["args"]) and type(c["expect"]) is type(expected(item,c["args"])) and
                c["expect"]==expected(item,c["args"]) for c in linked),
            "A property contradicted the frozen examples or excluded a reviewed input.")
    item["links"]=[c["id"] for c in linked]
    combos=interaction_examples(item,linked)
    if combos:item["rule_examples"]=combos
    item["methods"]=["Hypothesis"]
    if item["language"]=="py" and "expression" in item:
        item["methods"]+=["Z3","Lean"]
    return item


GUIDANCE = """Only when the request gives a precise general rule for a named function, ALSO return
"properties" next to "tests", an array of objects. Provide at least two ordinary tests per property.
Only the property forms below are supported. For a boolean argument, boolean output or a choice of named labels,
omit properties and give ordinary test examples. If finite_table is present return ONLY the requested outcomes.
Integer rule example: {"file":"main.py","call":"clamp_score","parameters":["score"],
"basis":"Clamp integers","rule":"max(0,min(100,score))"}. Quote the actual owner’s request.
Use 1–4 integer arguments and a formula with +, -, constant multiplication, min, max, abs or a simple
Python conditional expression. All integers are assumed unless the request explicitly limits the INPUT
domain, in which case use "ranges":[[1,20]] in parameter order. Output limits are NOT input limits.
For a single ASCII string or an integer list, supply "operation" instead of rule and parameters:
trim, uppercase, lowercase, reverse, or sorted (ascending with duplicates). Do not generalize from
examples, read the answer from code, propose shell commands, or claim proof yourself. If the goal is
a Lean theorem, the verifier checks standalone Proof.lean files with Init or Std directly. No example
syntax is needed for a Lean file. Describe what the theorem may leave open."""


def inferred(goal, cases):
    """Conservative defaults only for an explicit rule, never extrapolate from samples."""
    calls={(r["file"],r["call"]) for r in cases if r.get("call")}
    if len(calls)!=1:return None
    name,call=next(iter(calls))
    linked=[r for r in cases if r.get("call")==call]
    if len(linked)<2 or any(len(r["args"])!=1 for r in linked):return None
    base=dict(file=name,call=call)
    if re.search(r"(?i)\bclamp(?:s|ing|ed)?\b",goal) and re.search(r"(?i)\bintegers?\b",goal):
        m=re.search(r"(?i)\b(?:range|between|from|to|within)\s*([+-]?\d+)\s*(?:to|through|and|[-–…]|\.{2})\s*([+-]?\d+)\b",goal)
        if m and int(m[1])<int(m[2]) and not re.search(r"(?i)\b(?:excluding|exclusive|round(?:ing)?|except)\b",goal):
            arg=re.search(r"\b"+re.escape(call)+r"\(([A-Za-z][A-Za-z0-9_]*)\)",goal)
            var=arg[1] if arg else "x"
            return dict(**base,parameters=[var],rule=f"max({int(m[1])}, min({int(m[2])}, {var}))",basis=m[0])
    if re.search(r"(?i)\bintegers?\b",goal):
        m=re.search(r"\b"+re.escape(call)+r"\(\s*([a-zA-Z][A-Za-z0-9_]*)\s*\)\s*=\s*([^\n;.:]{1,160})",goal)
        if m:
            return dict(**base,parameters=[m[1]],rule=m[2].strip(),basis=m[0])
    return None


def policy(v, targets, goal, cases, proposal):
    issues=[]
    if v.get("sourceOnly"):
        return [],issues
    obligations=[]
    files=v["files"]
    # The local checker is for individual theorem files. Never evaluate a package manifest.
    lean=[x for x in files if x.lower().endswith(".lean") and PurePosixPath(x).name!="lakefile.lean"]
    names=set(files)
    for name in lean:
        chain=next(((p/"lean-toolchain").as_posix() for p in PurePosixPath(name).parents
                    if (p/"lean-toolchain").as_posix() in names),None)
        obligations.append(dict(kind="lean",language="lean",file=name,toolchain=chain,methods=["Lean"],
           label="Check the declared theorems and list their axioms",domain="Standalone Init or Std declarations",
           basis=goal[:200],expect="Every supported statement checks without placeholders or new axioms."))
    # An explicit standalone theorem header is an independently supplied
    # obligation. Never obtain its type from a candidate or a worker.
    if len(files)==1 and len(lean)==1:
        quoted=re.findall(r"`((?:theorem|lemma)\s+[a-zA-Z][a-zA-Z_0-9']*\s*[^`\r\n]{1,170})`",goal)
        if len(quoted)==1 and ":" in quoted[0] and ":=" not in quoted[0] and len(quoted[0])<=200:
            item=obligations[0]
            item.update(required_statement=" ".join(quoted[0].split()),basis=quoted[0],
                        label="Check the exact theorem in the request and audit its axioms",
                        expect="Exactly the named declaration with the requested type and an accepted proof.")
    if lean and v.get("form")=="files" and not v.get("whole") and any(not x.get("toolchain") for x in obligations):
        issues.append("No lean-toolchain is selected for some files. These standalone proofs use the pinned Lean version. Include the project toolchain to check compatibility.")
    if any(PurePosixPath(x).name in ("lakefile.lean","lakefile.toml") for x in files) and not v.get("features"):
        issues.append("A Lake package needs a separately reviewed build. Only supported standalone theorems can run automatically.")
    if any(PurePosixPath(x).name in ("Package.swift","project.pbxproj","contents.xcworkspacedata") for x in files) and not v.get("features"):
        issues.append("Apple build inputs found. Swift parsing is separate from an approved XCTest or Swift test run.")
    props=proposal.get("properties",[]) if type(proposal) is dict else []
    if type(props) is not list:
        props=[]
        issues.append("The proposed property list was unreadable.")
    if len(props)>6:
        issues.append("Only the first six proposed properties could be reviewed this round.")
    default=inferred(goal,cases)
    by_call={}
    conflicts=set()
    for raw in props[:6]:
        try:
            item=validate(raw,goal,cases)
            item["expect"]="Match the reviewed rule for the stated domain."
            key=(item["file"],item["call"])
            if key in by_call:
                earlier=by_call[key]
                if any(earlier.get(x)!=item.get(x) for x in ("expression","ranges","operation")):
                    conflicts.add(key)
                    issues.append("Conflicting property rules were discarded. Review the requirement.")
                continue
            by_call[key]=item
        except Unsupported as e:issues.append(str(e))
        except (ValueError,TypeError,KeyError,RecursionError,OverflowError,SyntaxError,UnicodeError):
            issues.append("An invalid property was discarded.")
    # A malformed worker reply cannot suppress a directly stated rule. Do not
    # override a valid domain restriction or resolve conflicts by guessing.
    if default and (default["file"],default["call"]) not in by_call:
        try:
            item=validate(default,goal,cases)
            item["expect"]="Match the reviewed rule for the stated domain."
            by_call[(item["file"],item["call"])]=item
        except (ValueError,TypeError,KeyError,RecursionError,OverflowError,SyntaxError,UnicodeError):
            issues.append("The rule in the request could not be matched to the examples.")
    for key,item in by_call.items():
        if key in conflicts:continue
        # Scope belongs to selection policy. Keep structural validation usable
        # on archived rules and allow the designer to supply matching ranges.
        if "expression" in item:
            constrained=constrained_inputs(goal,item["parameters"])
            if any(item["ranges"][i] is None for i in constrained):
                issues.append(item["file"]+" · the request limits some inputs. Supply explicit per-argument ranges matching the request before testing a broader property.")
                continue
        obligations.append(item)
    for i,item in enumerate(obligations,1):
        item["id"]="rule-"+str(i)
    methods={m for item in obligations for m in item["methods"]}
    if re.search(r"(?i)\b(lean ?4?|theorem|formal(?:ly)? (?:proof|prove|verification)|z3)\b",goal) and not methods&{"Z3","Lean"}:
        issues.append("The request mentions proof. No supported formal statement was identified. Example success is not a proof.")
    if re.search(r"(?i)\b(?:hypothesis|property[- ]based)\b",goal) and "Hypothesis" not in methods:
        issues.append("No supported property with two matching examples was identified.")
    return obligations,list(dict.fromkeys(issues))


def typed_signature(goal,name):
    """A direct, unambiguous annotation can be checked in the standalone compiler."""
    forms=list(re.finditer(r"\b"+re.escape(name)+r"\s*\(([^()]{0,260})\)\s*:\s*(boolean|number|string)\b(?![\s]*[|&\[<])",goal))
    if len(forms)!=1:return
    args=[]
    params=forms[0][1].strip()
    for arg in params.split(",") if params else ():
        part=re.fullmatch(r"\s*[A-Za-z_]\w{0,60}\s*:\s*(boolean|number|string)\s*",arg)
        if not part:return
        args.append(part[1])
    return dict(name=name,params=args,result=forms[0][2])


# A finite labeling task can be checked point by point. The set of inputs
# comes from the declared signature and bounds. Never infer it from the samples.
def finite_schedule(goal, cases):
    from itertools import product
    from math import prod
    calls = {(c["file"], c["call"]) for c in cases if c.get("call")}
    if len(calls)!=1 or len(cases)<2 or not all(c.get("call") for c in cases):return
    file,call=next(iter(calls))
    signatures=list(re.finditer(r"\b"+re.escape(call)+r"\s*\(([^()]{1,260})\)\s*(?:->|:)\s*(str(?:ing)?|bool(?:ean)?)\b",goal))
    if len(signatures)!=1:return
    signature=signatures[0]
    parameters=[]
    for declaration in signature[1].split(","):
        p=re.fullmatch(r"\s*([A-Za-z_]\w{0,39})\s*:\s*(number|int|boolean|bool)\s*",declaration)
        if not p:return
        parameters.append((p[1],p[2] in ("int","number")))
    if not 1<=len(parameters)<=6 or len({p[0] for p in parameters})!=len(parameters):return
    axes=[]
    quotes=[signature[0]]
    if any(is_int for name,is_int in parameters):
        # A single, shared inclusive bound for every integer input. Ambiguous
        # exceptions, restricted subsets and differently bounded axes stay open.
        ranges=list(re.finditer(r"(?i)\b(?:each|all|every)\s+(?:(?:numeric|integer)\s+)?"
                r"(?:arguments?|inputs?|numbers?|counts?|parameters?|values?|integers?)\s+"
                r"(?:(?:is|are|must be)\s+)?(?:(?:an )?integers?\s+)?(?:from |in (?:the )?range )?"
                r"(-?\d{1,7})\s*(?:to|through|–|\.\.)\s*(-?\d{1,7})(?![\d.]?\d)",goal))
        if len(ranges)!=1 or not re.search(r"(?i)\b(?:integers?|counts?)\b",ranges[0][0]):return
        bounds=ranges[0]
        lo,hi=int(bounds[1]),int(bounds[2])
        if not 1<=hi-lo<=63:return
        quotes.append(bounds[0])
    if re.search(r"(?i)\b(except|excluding|exclusive(?:ly)?|unequal|distinct|unreachable|invalid (?:inputs?|values?))\b",goal):return
    for name,is_int in parameters:
        axes.append(list(range(lo,hi+1)) if is_int else [False,True])
    size=prod(map(len,axes))
    if not len(cases)<size<=64:return
    if signature[2] in ("bool","boolean"):
        choices=[False,True]
    else:
        choices=list(dict.fromkeys(re.findall(r"""["‘“']([A-Za-z0-9][A-Za-z0-9 _.-]{0,38})["’”']""",goal)))
        if not 2<=len(choices)<=12:return
    for c in cases:
        if (len(c["args"])!=len(axes) or
                any(type(x) is not type(axis[0]) or x not in axis for x,axis in zip(c["args"],axes)) or
                type(c["expect"]) is not type(choices[0]) or c["expect"] not in choices):return
    # Do not extend a lone observed class into other classes on speculation.
    if len({r["expect"] for r in cases})<2:return
    return dict(file=file,call=call,signature=signature[0],basis=quotes,choices=choices,
                arguments=[list(a) for a in product(*axes)],parameters=[p[0] for p in parameters])


def complete_table(schedule, cases, answers):
    """Require a full set of labels and agreement at every earlier point."""
    vectors=schedule["arguments"]
    choices=schedule["choices"]
    require(type(answers) is list and len(answers)==len(vectors)
            and all(type(x) is type(choices[0]) and x in choices for x in answers),
            "The second designer did not supply all requested labels. Only the original cases are available.")
    index={tuple(c["args"]):c["expect"] for c in cases}
    for args,answer in zip(vectors,answers):
        if tuple(args) in index:
            require(index[tuple(args)]==answer,"The designers disagreed on a shared input. The proposed table was rejected.")
    return [(args,answer) for args,answer in zip(vectors,answers) if tuple(args) not in index]


def signals(files, goal):
    types={PurePosixPath(x).suffix.lower() for x in files}
    names={PurePosixPath(x).name for x in files}
    out=[]
    if ".lean" in types:
        out.append("Lean · theorem checking and axiom audit")
    if {"lakefile.lean","lakefile.toml","lean-toolchain"}&names:
        out.append("Lake · reviewed package build only")
    if ".py" in types:
        out.append("Integer expressions · Z3 and Lean when independently specified")
    if types & {".py",".js",".ts",".mjs",".cjs",".mts",".cts"}:
        out.append("Hypothesis · generated properties for supported pure functions")
    if ".swift" in types or names & {"project.pbxproj","contents.xcworkspacedata"}:
        out.append("Swift syntax and applicable approved native tests · XCTest, xcresulttool or Swift Testing")
        if re.search(r"(?i)\b(crash|memory|profile|performance|latency|hang)\b",goal):
            out.append("LLDB and Instruments · separate authorized diagnosis for a test build only")
    return out
