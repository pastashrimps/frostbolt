"""Finite witnesses from a complete, explicit setup and per-item tariff.

The planner has no candidate code. Calculate directly from the brief, then
require the frozen model and every existing call to corroborate those values.
Unsupported or inconsistent instructions cannot create observations.
"""
from __future__ import annotations
import re

from . import contracts

COUNT_WORDS = dict(zip("one two three four five six seven eight nine ten eleven twelve".split(), range(1,13)))
UNIT = r"(?:units?|minutes?|seconds?|hours?|credits?|tokens?|points?|cents?|dollars?|bytes?)"
POS = r"[1-9][0-9]{0,4}"
NOUN = r"[a-z]{2,32}"
ZERO = re.compile(r"(?:(?:treat|count) (?:each|every) negative input as|clamp (?:all )?negative inputs to) (?:0|zero)")
EMPTY = re.compile(r"(?:an |the )?empty ("+NOUN+r") costs (?:nothing|zero|0)")
ONCE = re.compile(r"(?:charge|add) ("+POS+r") ("+UNIT+r") (?:of|for) setup (?:exactly )?once per non-?empty ("+NOUN+r")")
RATE = re.compile(r"each ("+NOUN+r") costs ("+POS+r") ("+UNIT+r")")
TIER = re.compile(r"(?:the )?first ([1-9][0-9]?|"+"|".join(COUNT_WORDS)+r") ("+NOUN+r") cost ("+POS+
                  r") ("+UNIT+r") each and each (?:further|additional) ("+NOUN+r") costs ("+POS+r")(?: ("+UNIT+r"))?")
RETURN = re.compile(r"return (?:the )?total cost minus (?:the )?([a-z][a-z0-9_]{0,49}),? with a minimum of (?:0|zero)")
CONFLICT = re.compile(r"\b(?:fees?|costs?|charges?|setup|rebates?|tax(?:es)?|discounts?|surcharges?|overrid\w*|"
                      r"waiv\w*|refunds?|coupons?|unless|instead|except\w*|caps?|multipliers?|"
                      r"earn\w*|double\w*|minimum|maximum|deduct\w*|bonuses|bonus|only (?:if|when|for|on|under)|ignore|never|optional\w*|"
                      r"qualif\w*|negativ\w*|nonnegative|positiv\w*|between|limited|bounded|limits?|at (?:least|most)|"
                      r"example|hypothetical|different|subtract\w*|replace\w*|multiply|excluding|waiver|"
                      r"conditions?|but|might|could|rather than|under certain|do not|don't|zero[- ]?out)\b|[%$<>]")

def schedule(parts):
    """One contiguous tariff with a single unit, every count named, and an explicit zero floor."""
    lines=[" ".join(t.removesuffix(".").split()).lower() if t.isascii() and len(t)<=240 else "" for t in parts]
    starts=[i for i,t in enumerate(lines) if ZERO.fullmatch(t)]
    if len(starts)!=1:return
    i=starts[0]
    if i+4>=len(lines):return
    empty=EMPTY.fullmatch(lines[i+1])
    base=ONCE.fullmatch(lines[i+2])
    if not empty or not base or empty[1]!=base[3]:return
    unit=base[2].removesuffix("s")
    rates={}
    at=i+3
    while at<len(lines) and len(rates)<3:
        plain=RATE.fullmatch(lines[at])
        tier=TIER.fullmatch(lines[at])
        if plain:
            key=plain[1]+"s"
            if plain[3].removesuffix("s")!=unit:return
            limit,first,rest=0,int(plain[2]),int(plain[2])
        elif tier:
            key=tier[2]
            if key!=tier[5]+"s" or any(x and x.removesuffix("s")!=unit for x in (tier[4],tier[7])):return
            limit=int(tier[1]) if tier[1].isdecimal() else COUNT_WORDS[tier[1]]
            first,rest=int(tier[3]),int(tier[6])
            if first==rest:return
        else:break
        if key in rates:return
        rates[key]=(at,limit,first,rest)
        at+=1
    if not rates or at==len(lines):return
    result=RETURN.fullmatch(lines[at])
    if not result or result[1] in rates:return
    # Extra qualifications can change a fee even if the literal rate is present.
    if any(not text or CONFLICT.search(text) or text.endswith(":") for text in lines[:i]+lines[at+1:]):return
    return i,at,int(base[1]),base[2],rates,result[1]


def samples(spec,params):
    start,last,base,unit,rates,balance=spec
    def bill(args):
        quantities=dict(zip(params,(max(x,0) for x in args)))
        total=base if any(quantities[k] for k in rates) else 0
        for name,(_,cut,first,rest) in rates.items():
            n=quantities[name]
            total+=min(n,cut)*first+max(n-cut,0)*rest
        return max(0,total-quantities[balance])
    def point(**values):
        return tuple(values.get(k,0) for k in params)
    empty=point()
    all_one={k:1 for k in rates}
    combined=point(**all_one)
    once=[empty]
    core=[]
    for name,(at,cut,first,rest) in rates.items():
        if cut:
            counts=sorted({1,cut,cut+1})
            message="check "+name+" at "+str(cut)+" and "+str(cut+1)+" for the two rates "+str(first)+" and "+str(rest)
        else:
            counts=[1,2]
            message="compare one and two "+name+" at "+str(first)+" "+unit+" each"
        points=[point(**{name:n}) for n in counts]
        core.append((at,message,points))
        once.extend([points[0],points[-1]])
    once.append(combined)
    core.extend([(start+1,"empty collection with zero budget",[empty]),
        (start+2,"compare empty, single and repeated items for one setup charge of "+str(base)+" "+unit,once)])
    # Prefer complete contrasts. If only the basic set fits, leave the other claims alone.
    signed=[point(**{**all_one,k:-1}) for k in rates]
    total=bill(combined)
    edge=[point(**{**all_one,balance:x}) for x in (total-1,total,total+1)]
    extra=[(start,"make each item count negative separately",signed),
           (start,"negative "+balance+" with positive quantities",[point(**{**all_one,balance:-1})]),
           (last,"one below, at and above the exact cost",edge)]
    return bill, [core,*[[g] for g in extra]]

def sample(parts,rows,params):
    """An explicit sample input array can be checked in storage and as a call."""
    candidates=[]
    for at,t in enumerate(parts):
        m=re.fullmatch(r"(?i:in) ([A-Za-z][\w./-]*\.json) (?i:store the sample input array) "
                       r"([A-Za-z_]\w*) \[(-?\d{1,9}(?:, *-?\d{1,9}){1,3})\]\.?",t,re.ASCII)
        if not m:continue
        args=tuple(map(int,m[3].split(",")))
        if len(args)!=len(params):continue
        matching=[c["expect"] for c in rows if c["kind"]=="json" and c["file"]==m[1] and c.get("pointer")=="/"+m[2]]
        if len(matching)!=1 or not isinstance(matching[0],list) or not all(map(contracts.integer,matching[0])):continue
        if tuple(matching[0])==args:candidates.append((at,args))
    if len(candidates)==1:return candidates[0]


def propose(parts,goal,rows,supported,index,signature,mentions,paired):
    """Return complete independent contrasts, or a reason to request review."""
    spec=schedule(parts)
    if not spec or not supported:return [],""
    i,last,_,_,rates,balance=spec
    scope="The pricing checks need one named interface, an unambiguous integer rule and matching examples."
    conflict="The written rates disagree with a proposed answer or integer rule. Check the units, parameter order and setup condition."
    keys=list(supported)
    if (len(keys)>2 or len({k[1] for k in keys})!=1 or (len(keys)>1 and not paired)
            or any(key not in index for key in keys)):return [],scope
    params=index[keys[0]]["parameters"]
    if set(params)!={*rates,balance} or len(params)!=len(rates)+1:return [],scope
    seen=[(text,signature(text,keys[0][1])) for text in parts]
    calls=[text for text,sig in seen if sig==params]
    if not calls or any(sig and sig!=params for _,sig in seen):return [],scope
    # Calling a different named file with an identical-looking signature can
    # violate a file-specific requirement. Only use the stated target.
    if len(keys)==1 and any(re.search(r"\.(?:py|js|ts|mjs|cjs)\b",t) and not mentions(t,keys[0][0]) for t in calls):return [],scope
    if len(keys)>1 and not any(all(mentions(text,k[0]) for k in keys) for text in calls):return [],scope
    bill,bundles=samples(spec,params)
    requested={parts[k].removesuffix(".") for k in range(i,last+1)}
    stored=sample(parts,rows,params)
    if stored:
        at,args=stored
        bundles.insert(1,[(at,"run the specified sample as well as checking the stored numbers",[args])])
    probes=dict.fromkeys(x for b in bundles for _,_,cases in b for x in cases)
    by_key={k:{} for k in keys}
    for key in keys:
        rule=index[key]
        basis=rule.get("basis","")
        if (not basis or basis not in goal or not any(t in basis for t in requested)
                or any(rule["ranges"]) or rule["parameters"]!=params):return [],scope
    for c in rows:
        key=c["file"],c.get("call")
        if key not in by_key:continue
        if (len(c["args"])!=len(params) or not all(contracts.integer(t) for t in [*c["args"],c["expect"]])):return [],scope
        point=tuple(c["args"])
        if bill(point)!=c["expect"]:return [],conflict
        by_key[key][point]=c
        probes[point]=None
    answers={p:bill(p) for p in probes}
    for p,y in answers.items():
        for key in keys:
            rule=index[key]
            if not contracts.applies(rule,p) or not contracts.integer(y) or contracts.expected(rule,p)!=y:
                return [],conflict
    return (bundles,answers,by_key),""


def separate(plan,goal):
    """Mask a planner's untrusted output guesses on the test designer's copy.

    Accept only a complete standalone list of simple integer calls with literal
    numeric predictions. An owner example or a conditional instruction stays
    intact. Never evaluate text from a worker.
    """
    sections=list(re.finditer(r"(?:^|(?<=[.!?])\s+)(?i:examples): +([^.!?\n]{1,800})\.(?=\s|$)",plan))
    if len(sections)!=1:return
    section=sections[0]
    items=section[1].split(";")
    if not 2<=len(items)<=8:return
    calls=[]
    for item in items:
        m=re.fullmatch(r"(([A-Za-z_]\w{0,55})\( *(-?\d{1,9}(?: *, *-?\d{1,9}){0,3}) *\)) *= *(-?\d{1,9})",item.strip(),re.ASCII)
        if not m:return
        calls.append((m[1],m[2],tuple(map(int,m[3].split(","))),int(m[4])))
    name=calls[0][1]
    if (len({(n,len(p)) for _,n,p,_ in calls})!=1 or len({p for _,_,p,_ in calls})!=len(calls)
            or re.search(r"(?<!\w)"+re.escape(name)+r"\s*\(\s*-?\d",goal)
            or re.search(r"(?i)\b(?:worked|expected|examples?|illustration|hypothetical|instead|counterexample)\b",goal)):return
    start,end=section.span(1)
    isolated=plan[:start]+"; ".join(c[0] for c in calls)+plan[end:]
    return isolated,calls,start,end


def reconcile(parts,plan,isolated,suite):
    """Correct a *draft* sample only with two independent sources before review.

    The exact sample must be supplied as a literal in the brief, be tested as
    JSON data, and have a corroborated, controller-linked numeric call on each
    named implementation. A fresh reviewer still decides on the whole plan.
    """
    _,calls,start,end=isolated
    spec=schedule(parts)
    if not spec or not suite or suite.get("origin")!="Test designer":return
    rows=suite["cases"]
    name=calls[0][1]
    rules=[r for r in suite["obligations"] if r.get("call")==name and "expression" in r]
    if not rules:return
    params=rules[0]["parameters"]
    if (len(params)!=len(calls[0][2]) or set(params)!={*spec[4],spec[5]} or
            any(r["parameters"]!=params or any(r["ranges"]) for r in rules)):return
    stored=sample(parts,rows,params)
    if not stored:return
    at,args=stored
    references=suite.get("references",[])
    def ids(i):return {q for link in references if link["clause"]==i for q in link["ids"]}
    if not ids(at) or not ids(spec[0]+2):return
    bill,_=samples(spec,params)
    wrong=[(c,p,y,bill(p)) for c,_,p,y in calls if bill(p)!=y]
    if len(wrong)!=1 or wrong[0][1]!=args:return
    shown,_,guess,answer=wrong[0]
    for rule in rules:
        for _,_,p,_ in calls:
            if not contracts.applies(rule,p) or contracts.expected(rule,p)!=bill(p):return
        checks=[q for q in rows if q["file"]==rule["file"] and q.get("call")==name]
        if not any(q["id"] in ids(at) and tuple(q["args"])==args and
                   contracts.integer(q["expect"]) and q["expect"]==answer for q in checks):return
        if not any(q["id"] in ids(spec[0]+2) for q in checks):return
    revised="; ".join(c+"="+str(bill(p)) for c,_,p,_ in calls)
    message=("Iceblock corrected a planning estimate for "+shown+" from "+str(guess)+" to "+str(answer)+
             " using the written rates and the independent test plan. Review this prediction before building.")
    draft=plan[:start]+revised+plan[end:]+"\n\n"+message
    if len(draft)<=1600:return draft,message
