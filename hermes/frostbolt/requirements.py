"""Derive narrowly scoped checks from the owner's words and frozen examples.

No subject code is available during planning. Only the host may construct syntax
and resource probes. Links are evidence references, never outcomes.
"""
from __future__ import annotations

from collections import defaultdict
import json
import keyword
import re

from . import contracts, pricing, source_rules


MAX_EXTRA = 24
IDENT = r"[A-Za-z_][A-Za-z_0-9]{0,99}"
OPTIONAL = re.compile(r"(?i)\b(?:unless|optional(?:ly)?|if possible|prefer(?:ably)?|might|maybe|could|"
                      r"instead of|except|illustration|example of|e\.g\.|not (?:needed|required|necessary)|"
                      r"need not|doesn['’]t need to|do not require|don['’]t require|not mandatory|not essential)\b")
DOMAIN = re.compile(r"(?i)\b(?:(?:(?:all|both|these|the|one|two|three|four|[1-4])\s+)*"
                    r"(?:inputs?|arguments?|parameters?)\s+(?:are|is|must be|will be)\s+(?:an? )?integers?"
                    r"|(?:for |on |accepts? )?all integers?(?: (?:inputs?|arguments?|parameters?))?"
                    r"|(?:takes?|accepts?)\s+(?:(?:one|two|three|four|[1-4])\s+)?integer (?:inputs?|arguments?|parameters?))\b")
OFFLINE = re.compile(r"(?i)\b(?:offline|no (?:network|internet)(?: access)?|without (?:a |the )?(?:network|internet))\b")
IMPORT = re.compile(r"(?i)\b(?:no|without|forbid(?:den)?|avoid|do not use|don['’]t use)\s+(?:any\s+)?imports?\b")
NO_IO = re.compile(r"(?i)\b(?:no|without|forbid(?:den)?|avoid|do not use|don['’]t use)\s+"
                   r"(?:(?:any\s+)?imports?(?:\s*,\s*(?:or\s+|and\s+)?|\s+(?:or|and)\s+))?"
                   r"(?:any\s+)?(?:file\s+)?(?:i\s*/\s*o|input (?:or|and) output)\b")
NOT_OFFLINE = re.compile(r"(?i)\b(?:not|never|no|avoid|isn['’]t|don['’]t|rather than)\s+(?:an? |be |work )?offline\b|"
                         r"\boffline\s+(?:is\s+)?(?:unnecessary|not|optional|unsupported)\b")
PURE = re.compile(r"(?i)\bpure(?:\s+(?:synchronous|python|standalone)){0,3}\s+function\b|\b(?:no|without) side effects\b")
SYNC = re.compile(r"(?i)\b(?:sync|synchronous)\b")
SINGLE = re.compile(r"(?i)\b(?:one|single|exactly 1|only one)(?:\s+(?:pure|standalone|synchronous|sync|python)){0,4}\s+function\b")
LINK = re.compile(r"(?i)\b(?:load(?:s|ing)?|include(?:s)?|link(?:s)?|import(?:s)?)\b")
WEB_EXCLUSION = re.compile(
    r"(?i)\b(?:no|none|not|never|avoid|without|except|after|later|optional(?:ly)?|instead|dynamically|lazy|if|unless|when|"
    r"or|either|alternatively|don['’]t|shouldn['’]t|isn['’]t|mustn['’]t|cannot|can['’]t|forbid|forbidden|disable|remove|prohibit)\b")
SAME = re.compile(r"(?i)\b(?:same|identical|matching|match exactly|must agree|same results?)\b")


def clauses(goal):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", goal) if s.strip()]


def mentions(text, name):
    return bool(re.search(r"(?<![\w./-])"+re.escape(name)+r"(?![\w/-]|\.\w)", text))


def signature(text, call):
    pattern = r"(?<![\w.])" + re.escape(call) + r"\s*\(\s*("+IDENT+r"(?:\s*,\s*"+IDENT+r"){0,15})\s*\)"
    match = re.search(pattern, text, re.ASCII)
    if not match or not re.fullmatch(IDENT, call, re.ASCII) or keyword.iskeyword(call):
        return None
    names = [s.strip() for s in match[1].split(",")]
    if len(set(names)) == len(names) and not any(keyword.iskeyword(n) for n in names):
        return names


def tag(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":"))


def ids(text):
    return set(re.findall(r"#[A-Za-z][\w-]*",text,re.ASCII))


def page_for(clause, files, exercised):
    """Unqualified browser instructions need exactly one possible page."""
    pages = {n for n in files if n.lower().endswith((".html",".htm"))}
    named = {n for n in pages if mentions(clause,n)}
    if not named and not re.search(r"(?i)\.html?\b",clause):
        named = pages
    if len(named)==1 and named.issubset(exercised):
        return next(iter(named))


def history_sentence(text):
    # "after reload" applies to the saved state, not to initial page loads.
    stripped = re.sub(r"(?i)\bafter (?:a |the )?(?:page )?(?:reload|refresh)(?:ing)?\b","on reload",text)
    return (0<len(text)<=240 and not OPTIONAL.search(text) and not WEB_EXCLUSION.search(stripped)
            and not re.search(r"(?i)\b(?:ignore|skip|only|defer\w*|until|unless|conditional\w*|enabled|"
                              r"except|provided|rather|or|but|before saving|once|afterwards)\b",stripped))


def persists_list(text):
    """A count or conditional restore never implies preservation of the whole list."""
    return bool(history_sentence(text) and
                re.search(r"(?i)\b(?:persist\w*|restor\w*|remember\w*|preserv\w*|surviv\w*)\b",text) and
                re.search(r"(?i)\b(?:reload\w*|refresh\w*)\b",text) and
                re.search(r"(?i)\b(?:list|order|history|entries|rows|items)\b",text) and
                not re.search(r"(?i)\b(?:empt\w*|clear\w*|reset\w*|sort\w*|revers\w*|count\w*|length|size|"
                              r"number of|first|last|subset|part\w*|click\w*|press\w*|toggle\w*|manually)\b",text))


def list_selector(selector):
    match=re.fullmatch(r"(#[a-zA-Z][\w-]*)\s+(?:>\s+)?li",selector,re.ASCII)
    return match[1] if match else None


def ordered_target(parts, clause, page, files):
    """Use one named history target, never an auxiliary total or counter."""
    anchors=set()
    for text in parts:
        if (not history_sentence(item_clause(text)) or page_for(text,files,{page})!=page or
                not re.search(r"(?i)\b(?:prepend\w*|newest|latest|oldest|most recent|reverse chronological|insertion order)\b",text)):
            continue
        targets=ids(text)
        if len(targets)==1:
            anchors.update(targets)
    named=ids(clause)
    if named:
        if len(named)!=1:return None
        anchors.intersection_update(named)
    return next(iter(anchors)) if len(anchors)==1 else None


def repeated_submissions(steps):
    """Preserve a single repeated fill/submit path, including repeated clicks.
    A different button, an unsupported action or a partial final input is not a submit.
    """
    fields, submissions = [], []
    button = None
    for action in steps:
        if action[0]=="fill":
            fields.append(action)
        elif action[0]=="click":
            if not fields and not submissions:return []
            if button is not None and action[1]!=button:return []
            button=action[1]
            if fields and submissions and [a[1] for a in fields]!=[a[1] for a in submissions[0]]:return []
            submissions.append(fields or submissions[-1])
            fields=[]
        else:
            return []
    return [] if fields else submissions


def order_journey(parts, page, web, clause, files=None):
    """Retain the entire declared sequence, including the overflow submission."""
    target=ordered_target(parts,clause,page,files or web)
    if not target:return None
    choices=[]
    for item in web.get(page,[]):
        if item["check"][0]!="count" or item.get("expect",0)<3:continue
        selector=item["check"][1]
        if list_selector(selector)!=target:continue
        steps=item["steps"]
        actions=steps[:-1] if steps[-1:]==[["reload"]] else steps
        submissions=repeated_submissions(actions)
        if len(actions)<18 and len({tag(s) for s in submissions})>=3:
            choices.append((len(submissions),[*actions,["reload"]],selector))
    if choices:
        _,actions,selector=max(choices,key=lambda x:x[0])
        return actions,selector


def clear_journeys(clause, parts, files, web):
    """Pair clear checks only for a named control, a list and a genuine submission."""
    if not (history_sentence(clause) and re.search(r"(?i)\b(?:reload\w*|refresh\w*)\b",clause)
            and re.search(r"(?i)\b(?:clear\w*|empt\w*|reset\w*|erase\w*|remove all)\b",clause)
            and re.search(r"(?i)\b(?:(?:stay\w*|remain\w*|still(?: is)?) (?:empty|cleared)|"
                          r"(?:empty|cleared) (?:both )?before and after (?:a |the )?(?:reload|refresh)|"
                          r"(?:empty|cleared) (?:list |state )?persists?)\b",clause)
            and not re.search(r"(?i)\b(?:restores?|returns?|reappears?|previous|undo|delayed)\b",clause)):
        return
    page=page_for(clause,files,{r["file"] for r in web})
    if not page:return
    roots={list_selector(r["check"][1]) for r in web if r["file"]==page and r["check"][0]=="count"}
    roots.discard(None)
    anchors=set()
    for text in parts:
        if (history_sentence(text) and page_for(text,files,{page})==page and
                re.search(r"(?i)\b(?:list|history|rows|prepend\w*|append\w*|entries|newest)\b",text)
                and len(ids(text))==1):
            anchors.update(ids(text))
    for r in web:
        if r["file"]!=page or r["check"][0]!="count" or r["expect"]!=0 or "excludeText" in r:continue
        root=list_selector(r["check"][1])
        if not root:continue
        steps=r["steps"]
        restored=steps[-1:]==[["reload"]]
        direct=steps[:-1] if restored else steps
        if len(direct)<3 or direct[-1][0]!="click":continue
        button=direct[-1][1]
        if button.startswith("#"):
            if not mentions(clause,button):continue
            control=button
        elif (button.startswith("@") and re.fullmatch(r"(?i)clear(?: all| history)?|reset|erase",button[1:])
              and re.search(r"(?i)\b"+re.escape(button[1:])+r"\b",clause)):
            control="#"+button[1:].split()[0].lower()
        else:continue
        named=ids(clause)-{control}
        if named:
            if named!={root}:continue
        elif roots!={root} or (anchors-{control} and anchors-{control}!={root}):
            continue
        submit=direct[:-1]
        if submit and submit[0][0]=="viewport":submit=submit[1:]
        if not submit or submit[-1][0] not in ("click","press") or submit[-1][1]==button:continue
        if submit[-1][0]=="press":
            if submit[-1][2] not in ("Enter","Space"):continue
            submit=submit[:-1]+[["click",submit[-1][1]]]
        actions=repeated_submissions(submit)
        if not actions or not any(a[2].strip() for a in actions[-1]):continue
        yield r,direct,restored


def reset_plan(parts, files, web, *, include_seen=False):
    """Complete one witnessed reset only. Never borrow values from another path."""
    page=page_for("",files,web)
    if not page or len(web)!=1 or any(r.get("derived") for r in web[page]):return
    target=r"#[A-Za-z][\w-]{0,138}"
    names=target+r"(?:(?:\s*,\s*(?:and\s+)?|\s+and\s+)"+target+r")*"
    words="one two three four five six seven eight nine ten eleven twelve".split()
    number=r"([1-9][0-9]?|"+"|".join(words)+r")"
    declaration=(r"(?:(?:build|make|create|provide|add|use|include) )?"
                 r"(?:(?:a |the )?(?:responsive |simple )?(?:dashboard|form|page|calculator|interface) with )?"
                 r"(?:"+number+r" )?labell?ed (?:(?:integer|numeric|number) )?(?:fields|inputs):? ("+names+r")[.!]?")
    command=(r"clicking ("+target+r") sets all (?:"+number+r" )?(?:fields|inputs) to 0 "
             r"and (?:empties|clears) ("+names+r")[.!]?")
    def matches(pattern):
        return [(i,m) for i,s in enumerate(parts) if len(s)<=200 and not OPTIONAL.search(s)
                and not WEB_EXCLUSION.search(s) and (m:=re.fullmatch(pattern,s,re.I|re.ASCII))]
    labels,resets=matches(declaration),matches(command)
    if len(labels)!=1 or len(resets)!=1:return
    label_at,label=labels[0]
    at,reset=resets[0]
    button=reset[1]
    fields=re.findall(target,label[2],re.ASCII)
    outputs=re.findall(target,reset[3],re.ASCII)
    if len(set(fields+outputs+[button]))!=len(fields)+len(outputs)+1:return
    for count in (label[1],reset[2]):
        if not count:continue
        size=int(count) if count.isdecimal() else 1+words.index(count.lower())
        if size!=len(fields):return
    # A second instruction for the control or field set makes "all" ambiguous.
    submissions=[]
    for i,s in enumerate(parts):
        if i in (label_at,at):continue
        named=ids(s)
        if i+1 in (label_at,at) and re.search(r"(?i)\b(?:ignore|skip|optional|example|illustration|disregard)\b",s):return
        if (named.intersection(fields+[button]) or re.search(r"(?i)\b(?:reset\w*|fields?|labell?ed)\b",s)
                or (named and re.search(r"(?i)\binputs?\b",s))
                or (re.search(r"(?i)\.html?\b",s) and page_for(s,files,web)!=page)):return
        if not named.intersection(outputs):continue
        if (OPTIONAL.search(s) or WEB_EXCLUSION.search(s)
                or re.search(r"(?i)\b(?:doesn['’]t|won['’]t|but|keep|retain|leave|clear|empt|preserv|remain|stay)\w*\b",s)):return
        if re.search(r"(?i)\bclick(?:ing)?\b",s):
            match=re.search(r"(?i)\bclick(?:ing)? ("+target+r")(?=\s|[.!]?$)",s,re.ASCII)
            if not match or named.difference(outputs)!={match[1]}:return
            submissions.append(match[1])
    if len(submissions)!=1:return

    click=["click",button]
    after=[r for r in web[page] if click in r["steps"]]
    if not after:return
    steps=after[0]["steps"]
    if (len(steps)>18 or len(steps)!=len(fields)+2 or steps[-2:]!=[["click",submissions[0]],click]
            or any(r["steps"]!=steps for r in after)):return
    fills=steps[:-2]
    if (any(a[0]!="fill" or not re.fullmatch(r"-?[1-9][0-9]*",a[2]) for a in fills)
            or {a[1] for a in fills}!=set(fields)):return
    seen={}
    for r in web[page]:
        if r["steps"]!=steps[:-1]:continue
        op,name=r["check"]
        value=r["expect"]
        if (op!="text" or name not in outputs or "excludeText" in r or type(value) is not str or not value.strip()
                or seen.setdefault(name,value)!=value):return
    if set(seen)!=set(outputs):return
    effects={name:("value","0") for name in fields}
    effects.update({name:("text","") for name in outputs})
    existing={}
    for r in after:
        op,name=r["check"]
        if "excludeText" in r or effects.get(name)!=(op,r["expect"]):return
        existing[name]=r["id"]
    checks=[dict(kind="web",file=page,steps=steps,check=[op,name],expect=value)
            for name,(op,value) in effects.items() if include_seen or name not in existing]
    if any(len(tag(dict(r,basis=parts[at])).encode())>3200 for r in checks):return
    return at,page,button,list(existing.values()),checks


def label_prefix(journeys, target):
    # A field may be exposed by an earlier action. Use the shortest witnessed
    # prefix, before the first attempted fill of that field.
    options=[]
    for item in journeys:
        for i,step in enumerate(item["steps"]):
            if step[:2]==["fill",target]:
                options.append(item["steps"][:i])
                break
    return min(options,key=len) if options else None


def amount_examples(text, rule):
    """Compile an explicit fixed offset to two independently calculated probes.

    The exact clause must belong to the reviewed rule's quote. Quoting several
    sentences is never sufficient on its own. Accept only an additive formula
    whose named parameters and signed amount have the requested roles.
    """
    if (len(text)>200 or OPTIONAL.search(text) or
        text.rstrip(".!?") not in {q.rstrip(".!?") for q in clauses(rule.get("basis",""))}):
        return []
    raw=text.rstrip(".!?")
    if raw.startswith(("In ","in ")):
        match=re.fullmatch(r"(?i:in) ([^\s,]+),?\s+(.+)",raw)
        if not match or match[1]!=rule["file"]:return []
        raw=match[2]
    params=rule["parameters"]
    if len(rule["ranges"])!=len(params) or not 1<=len(params)<=4:return []
    # Recognize named operands, not arbitrary numbers near an arithmetic verb.
    # In particular a percentage, an example count, a negation or a rate is
    # never a fixed offset. Unknown wording remains available to the reviewer.
    unit=r"(?i:units?|points?|tokens?|credits?|minutes?|hours?|seconds?|days?|bytes?|[kmgt]i?b|litres?|liters?|kg|grams?|dollars?|cents?)"
    amount_word=(r"(?i:(?:(?:an?|the) )?(?:(?:flat|fixed|constant|base) )?(?:(?:fee|cost|offset|reserve) of )?)"
                 r"(?P<amount>[1-9]\d{0,6})(?: "+unit+r")?"
                 r"(?i:(?: (?:(?:system|base|fixed|flat) )?(?:charge|fee|offset|cost|reserve|allowance))?)")
    operand=r"(?P<base>"+IDENT+r")(?: "+unit+r")?"
    expense=r"(?:("+IDENT+r") (?i:and) )?"
    match=re.fullmatch(r"(?i:from) "+operand+r" (?i:subtract|deduct) "+expense+amount_word,raw,re.ASCII)
    minus=None
    sign=-1
    if match:
        minus=match[2]
    else:
        match=re.fullmatch(r"(?i:subtract|deduct) "+amount_word+r" (?i:from) "+operand,raw,re.ASCII)
        if not match:
            match=re.fullmatch(r"(?i:add) "+amount_word+r" (?i:to) "+operand,raw,re.ASCII)
            sign=1
        if not match:
            match=re.fullmatch(operand+r" (?P<operator>(?i:plus|minus)) "+amount_word,raw,re.ASCII)
            if not match:return []
            sign=1 if match["operator"].lower()=="plus" else -1
    if match["base"] not in params or (minus and (minus not in params or minus==match["base"])):return []
    amount=int(match["amount"])
    names=[params.index(match["base"])]
    if minus:names.append(params.index(minus))
    def terms(node,scale=1):
        if isinstance(node,list) and node[0] in ("+","-"):
            yield from terms(node[1],scale)
            yield from terms(node[2],scale if node[0]=="+" else -scale)
        else:yield node,scale
    expr=rule["expression"]
    if isinstance(expr,list) and expr[0]=="max" and 0 in expr[1:]:
        expr=expr[2] if expr[1]==0 else expr[1]
    flat=list(terms(expr))
    if [k for n,k in flat if type(n) is int and n!=0]!=[sign] or (amount,sign) not in flat:return []
    roles={}
    for i in names:
        x="x"+str(i)
        direct=[k for term,k in flat if term in (x,["max",0,x],["max",x,0])]
        if len(direct)!=1 or tag(expr).count(tag(x))!=1:return []
        roles[i]=direct[0]
    if roles[names[0]]!=1 or (minus and roles[names[1]]!=-1):return []
    # Two nearby, non-clipped outputs. A fixed deduction is exactly exposed
    # at the threshold and one unit above it. Keep unnamed inputs neutral.
    probes=[]
    for offset in (0,1):
        args=[0]*len(params)
        for i,role in roles.items():
            if role<0:args[i]=offset
            else:args[i]=(amount if sign<0 else 0)+offset*len(names)
        expected=(amount if sign>0 else 0)+offset
        if not contracts.applies(rule,args) or contracts.expected(rule,args)!=expected:return []
        probes.append((args,expected))
    return sign,amount,probes


def item_clause(text):
    # "containing only the result" restricts each item's contents, not when
    # persistence is enabled. Keep ordinary conditional exclusions intact.
    return re.sub(r"(?i)\bcontaining only (?:the )?(?:number|result|value)\b","containing the result",text)


def cap(text):
    if not history_sentence(item_clause(text)):return None
    cardinal="zero one two three four five six seven eight nine ten eleven twelve".split()
    tokens=re.findall(r"(?i)\b(?:newest|latest|most recent|last)\s+([1-9][0-9]?|[a-z]+)\b",text)
    if len(tokens)!=1:return None
    token=tokens[0].lower()
    n=int(token) if token.isdecimal() else cardinal.index(token) if token in cardinal else 0
    return n if 0<n<18 else None


def exact_pair(parts,rules):
    """Identify the explicit cross-language agreement, scoped to matching unrestricted rules."""
    if len(rules)!=2:return
    a,b=rules
    if a.get("call")!=b.get("call") or a.get("file")==b.get("file"):return
    if {a.get("language"),b.get("language")}!={"py","js"}:return
    if not all(r.get("kind")=="property" and "expression" in r and r.get("ranges")
               and not any(r["ranges"]) and "Hypothesis" in r.get("methods",[]) for r in rules):return
    if a["parameters"]!=b["parameters"] or a["expression"]!=b["expression"]:return
    params=a["parameters"]
    if not 1<=len(params)<=4 or contracts.constrained_inputs("\n".join(parts),params):return
    file=r"([\w./-]+\.(?:js|py))"
    header=re.compile(r"in "+file+r" and "+file+r",? (?:implement|write|provide) the same function "+
        re.escape(a["call"])+r"\s*\(\s*"+r"\s*,\s*".join(map(re.escape,params))+
        r"\s*\) with (?:identical|matching|the same) integer results?\.?",re.I|re.ASCII)
    matches=[(i,m) for i,t in enumerate(parts) if (m:=header.fullmatch(t))]
    if len(matches)!=1:return
    at,pair=matches[0]
    if (set(pair.groups())!={a["file"],b["file"]} or signature(parts[at],a["call"])!=params
            or any(signature(t,a["call"]) not in (None,[],params) for t in parts)):return
    if any(re.search(r"(?i)\b(?:nonnegative|non-negative|unsigned|positive only|except|optional|unless|"
                     r"overflow|modulo|non-integer|approximate\w*|differ\w*|rounding|bounded|integer range|restricted)\b",t)
           or re.search(r"(?i)\b(?:only|must be|are|require\w*|accept\w*) (?:strictly )?positive\b",t)
           for t in parts):return
    return at


def precision_plan(goal,files,rows,rules):
    """Probe large exact answers only under an explicit promise of matching integer results."""
    parts=clauses(goal)
    if exact_pair(parts,rules) is None:return
    py=next(r for r in rules if r["language"]=="py")
    if not all(r["file"] in files for r in rules):return
    # Avoid widening a contract from a single matching example or from a
    # restriction on how many integer values the input form can represent.
    declaration=r"(?i:in) "+re.escape(py["file"])+r",? (?i:all (?:inputs|arguments) are integers)[.]?"
    if sum(bool(re.fullmatch(declaration,t)) for t in parts)!=1:return
    for t in parts:
        if OPTIONAL.search(t) or re.search(r"(?i)\b(?:limits?|up to|at most|at least|between|positive inputs?|"
                r"truncat\w*|saturat\w*|fixed.width|safe|within|ranges?|small integers?|large integers?|"
                r"wrap\w*|bigint|floats?|decimals?|[0-9]+.bits?|excluding|ignore|override)\b|[<>≤≥]",t):return
        if (re.search(r"(?i)\b(?:inputs?|arguments?|integers?)\b",t)
                and re.search(r"(?i)\b(?:from|only|less|greater|under|over|through|maximum|minimum)\b",t)):return
    for r in rules:
        linked=[c for c in rows if c.get("call")==r["call"] and c["file"]==r["file"]]
        if len({tag(c["args"]) for c in linked})<2 or any(
                not contracts.applies(r,c["args"]) or not contracts.integer(c["expect"])
                or contracts.expected(r,c["args"])!=c["expect"] for c in linked):return
    left,right=[contracts.precision_examples(r) for r in rules]
    if left and left==right:
        rules[0]["precision_examples"]=left
        rules[1]["precision_examples"]=right


def opposite_pair(parts, peers, rows, rules):
    """Promote one signed cancellation witness from a checked rule to both functions.

    A function that clips after combining two arguments can pass single-input
    boundary tests. Keep the original rule probes. Use one of *their* input
    pairs and its reverse, with answers recomputed on both reviewed rules.
    """
    if len(peers)!=1 or len(rules)!=2:return
    at,keys=peers[0]
    by={(r.get("file"),r.get("call")):r for r in rules}
    if set(keys)!=set(by):return
    if exact_pair(parts,rules)!=at:return
    params=rules[0]["parameters"]
    if len(params)<2:return
    current={k:{} for k in keys}
    def value(point):
        if not all(contracts.applies(r,point) for r in rules):return
        left,right=(contracts.expected(r,point) for r in rules)
        if contracts.integer(left) and contracts.integer(right) and left==right:return left
    zero=value([0]*len(params))
    if zero is None:return
    for c in rows:
        key=(c["file"],c.get("call"))
        if key not in by:continue
        if not contracts.integer(c["expect"]) or value(c["args"])!=c["expect"]:return
        current[key][tuple(c["args"])]=c["id"]
    options=[]
    for rule in rules:
        for item in rule.get("rule_examples",[]):
            args=item["args"]
            if not contracts.integer(item["expect"]) or value(args)!=item["expect"]:return
            if sum(x!=0 for x in args)!=2 or sum(args)!=0:continue
            rev=[-x for x in args]
            other=value(rev)
            if other is None or other==zero or item["expect"]==zero:continue
            points={tuple(args):item["expect"],tuple(rev):other}
            if any(p not in current[k] for k in keys for p in points):options.append(points)
    if options:return at,current,options[0]


def shared_property(goal,files,rows,rules,proposal):
    """Apply one validated integer rule to an explicitly identical second function.

    Require the owner's exact file pair, call, arguments and integer result type.
    Keep the normal validator and the available methods specific to each runtime.
    """
    props=proposal.get("properties",[]) if type(proposal) is dict else []
    if len(rules)!=1 or type(props) is not list or len(props)!=1:return
    rule=rules[0]
    if (rule.get("kind")!="property" or "expression" not in rule or any(rule["ranges"])
            or rule["language"] not in ("py","js") or type(props[0]) is not dict
            or props[0].get("file")!=rule["file"] or props[0].get("call")!=rule["call"]):return
    name,params=rule["call"],rule["parameters"]
    calls=[c for c in rows if c.get("call")==name and c["kind"] in ("py","js","ts")]
    targets={(c["file"],c["kind"]) for c in calls}
    if (len(targets)!=2 or {lang for _,lang in targets}!={"py","js"}
            or (rule["file"],rule["language"]) not in targets or not all(f in files for f,_ in targets)):return
    peers={p for p,_ in targets}-{rule["file"]}
    if len(peers)!=1 or any(f in rule["basis"] and mentions(rule["basis"],f) for f in files):return
    peer=next(iter(peers))
    parts=clauses(goal)
    # A loose "same" or two matching examples alone cannot confer equivalence.
    fname=r"([\w./-]+\.(?:js|py))"
    header=re.compile(r"in "+fname+r" and "+fname+r",? (?:implement|write|provide) the same function "+
        re.escape(name)+r"\s*\(\s*"+r"\s*,\s*".join(map(re.escape,params))+
        r"\s*\) with (?:identical|matching|the same) integer results?\.?",re.I|re.ASCII)
    found=[]
    for i,text in enumerate(parts):
        if match:=header.fullmatch(text):
            if ({match[1],match[2]}!={rule["file"],peer} or signature(text,name)!=params or len(text)>240):return
            found.append(i)
            continue
        if re.search(r"(?<![\w.])"+re.escape(name)+r"\s*\(",text) and signature(text,name)!=params:return
        if re.search(r"(?i)\b(?:optional|unless|except|override|alternatively|instead|approximate\w*|tolerance|"
                     r"may differ|different (?:results?|outputs?|rules?)|round(?:ing|ed)?|floating[- ]point|"
                     r"non[- ]?integer|unsigned|modulo|wraparound|overflow|bigint)\b",text):return
        if any(mentions(text,f) for f,_ in targets) or re.search(r"(?i)(?<![\w.])(?:python|javascript|js|py)\b",text):
            if re.search(r"(?i)\b(?:if|when|only|not|never|always|ignore|except|return\w*|output\w*|result\w*|"
                         r"skip|different|unlike|cannot|don.t|disable|exclude|avoid|instead)\b",text):return
    if len(found)!=1:return
    try:
        recipe=dict(props[0],file=peer)
        item=contracts.validate(recipe,goal,rows)
    except (contracts.Unsupported,TypeError,ValueError,SyntaxError,RecursionError,OverflowError,KeyError):
        return
    if any(item.get(k)!=rule[k] for k in ("parameters","expression","ranges","basis")):return
    if any(not contracts.applies(rule,c["args"]) or type(c["expect"]) is not int
            or contracts.expected(rule,c["args"])!=c["expect"] for c in calls):return
    item.update(id="rule-2",shared_from=rule["id"],shared_clause=found[0],expect=rule["expect"])
    return item


def display_pairs(parts,files,web,rules,supported,*,include_seen=False,boundary=None):
    """Complete the number and status on existing, corroborated submit paths.

    A status word alone cannot show that zero was printed. Require a complete
    pair on one path, a witness for the opposite branch and a matching rule.
    """
    page=page_for("",files,web)
    js=[r for r in rules if r.get("language")=="js"]
    if not page or len(js)!=1 or "expression" not in js[0]:return []
    rule=js[0]
    name,params=rule["call"],rule["parameters"]
    if rule["file"] not in files or (rule["file"],name) not in supported:return []
    if sum(cases[0]["kind"]=="js" for cases in supported.values())!=1:return []
    if any(not contracts.applies(rule,c["args"]) or not contracts.integer(c["expect"]) or
           contracts.expected(rule,c["args"])!=c["expect"]
           for (_,fn),examples in supported.items() if fn==name for c in examples):return []
    related=[r for r in rules if r.get("call")==name and r is not rule]
    if any("expression" not in r or r.get("parameters")!=params for r in related):return []
    fields=["#"+p for p in params]
    if not fields or len(set(fields))!=len(fields):return []
    # Only plain, named controls and literal, distinct words. Do not guess
    # field order from screen position or associate several pages by ID.
    sel=r"#[A-Za-z][\w-]{0,79}"
    action=re.compile(r"(?:in ([\w./-]+\.m?js),? )?clicking ("+sel+r") calls "
                      r"(the function|"+IDENT+r"(?:\([^()]*\))?) and (?:displays|shows) "
                      r"(?:only )?(?:the )?(?:number|integer|numeric result) in ("+sel+r")\.?",re.I|re.ASCII)
    status=re.compile(r"(?:display|show) ([a-z][\w-]*) in ("+sel+r") for (?:a )?zero "
                      r"([a-z][\w-]*) and ([a-z][\w-]*) otherwise\.?",re.I|re.ASCII)
    declared=re.compile(r"\b(?:integer|numeric) (?:inputs?|fields?)\s*:?\s+("+sel+
                        r"(?:(?:\s*,\s*(?:and\s+)?|\s+and\s+)"+sel+r")*)\.?$",re.I|re.ASCII)
    actions,states,inputs,signatures=[],[],[],[]
    for at,text in enumerate(parts):
        if len(text)>240 or OPTIONAL.search(text):continue
        if m:=action.fullmatch(text):actions.append((at,m))
        if m:=status.fullmatch(text):states.append((at,m))
        if WEB_EXCLUSION.search(text) or page_for(text,files,{page})!=page:continue
        if m:=declared.search(text):
            if boundary is not None and not m[0].lower().startswith("integer "):return []
            count=re.search(r"(?i)\b(\d+|one|two|three|four|five|six) (?:label(?:l)?ed )?$",text[:m.start()])
            if count:
                n=count[1].lower()
                if (int(n) if n.isdecimal() else "zero one two three four five six".split().index(n))!=len(fields):return []
            inputs.append(re.findall(sel,m[1],re.ASCII))
        if mentions(text,rule["file"]) and (sig:=signature(text,name)):signatures.append(sig)
    if len(actions)!=1 or len(states)!=1 or inputs!=[fields] or signatures!=[params]:return []
    at,click=actions[0]
    other,branch=states[0]
    script,button,call,result=click.groups()
    zero,indicator,noun,nonzero=branch.groups()
    if script and script not in files:return []
    if call.lower()!="the function" and call!=name and signature(call,name)!=params:return []
    if len({*fields,button,result,indicator})!=len(fields)+3 or zero.casefold()==nonzero.casefold():return []
    if {zero.lower(),nonzero.lower()} & {"nothing","empty","none","blank","hidden"}:return []
    if noun not in (result[1:],"result","value"):return []
    clears=set()
    for i,text in enumerate(parts):
        if i in (at,other):continue
        if (sig:=signature(text,name)) and sig!=params:return []
        # A condition in the quoted arithmetic rule is distinct from a
        # direction about the display. Keep display overrides out of this path.
        if (len(related)==1 and (rule.get("shared_from") or related[0].get("shared_from"))
                and text==rule.get("basis")==related[0].get("basis") and text.lower().startswith("return ") and not ids(text)
                and re.search(r"(?i)\bwhen\b",text) and not OPTIONAL.search(text)
                and not re.search(r"(?i)\b(?:display\w*|show\w*|screen|labels?|buttons?|page|format\w*|hide|"
                                  r"blank|instead|unless|except|ignore|click\w*|status|prefix\w*|suffix\w*|if|never|override|omit|skip|"
                                  r"currency|percent\w*|digits?|decimal\w*|round\w*|pad\w*)\b",text)):
            continue
        if OPTIONAL.search(text) or re.search(r"(?i)\b(?:prefix\w*|suffix\w*|currency|format\w*|round(?:ing|ed)?|padded|"
                r"leading (?:zeros?|zeroes|digits?)|percent\w*|decimal\w*|hide|omit|suppress\w*|blank|skip|"
                r"if|when|unless|except|ignore|never|override|alternatively|instead|rather than)\b",text):return []
        if call.lower()=="the function" and any(n!=name for n in re.findall(r"\b("+IDENT+r")\s*\(",text,re.ASCII)):return []
        if not ids(text).intersection((button,result,indicator)):
            # An extra instruction for the form can constrain large values
            # without mentioning the exact ID used by the small examples.
            if boundary is not None and not declared.search(text) and (ids(text) or
                    re.search(r"(?i)\b(?:fields?|forms?|buttons?|click\w*|browser|display\w*|show\w*|"
                              r"render\w*|outputs?|status|append\w*|prepend\w*)\b",text)):return []
            continue
        # A separate clear button may refer to both outputs. Other instructions
        # about these exact controls could change the formatting or semantics.
        reset=re.fullmatch(r"clicking ("+sel+r") (?:sets [\w ]+ and )?"
                           r"(?:empties|clears) ("+sel+r") and ("+sel+r")\.?",text,re.I|re.ASCII)
        if (not reset or reset[1] in {*fields,result,indicator,button} or {reset[2],reset[3]}!={result,indicator}):return []
        clears.add(reset[1])
    observed={}
    for case in web[page]:
        method,target=case["check"]
        steps=case["steps"]
        if target not in (result,indicator) or not steps:continue
        if steps[-1][0]=="click" and steps[-1][1] in clears:continue
        if steps[-1]!=["click",button]:return []
        if boundary is not None and case.get("basis")!=parts[at if target==result else other]:return []
        if method not in ("text","rawText") or len(steps)!=len(fields)+1:return []
        if any(step[:2]!=["fill",field] or not re.fullmatch(r"0|-?[1-9]\d{0,8}",step[2],re.ASCII)
               for step,field in zip(steps[:-1],fields)):return []
        args=[int(s[2]) for s in steps[:-1]]
        if not contracts.applies(rule,args):return []
        value=contracts.expected(rule,args)
        if not contracts.integer(value) or any(not contracts.applies(r,args) or contracts.expected(r,args)!=value for r in related):return []
        expected={result:str(value),indicator:zero if value==0 else nonzero}
        if case["expect"]!=expected[target]:return []
        observed.setdefault(tag(steps),(steps,expected,set()))[2].add(target)
    if {pred[result]=="0" for _,pred,_ in observed.values()}!={True,False}:return []
    if not any(len(seen)==2 for _,_,seen in observed.values()):return []
    if boundary is not None:
        # The ordinary submit must already demonstrate both status words
        # and one complete nonzero result also predicted by both functions.
        if not any(pred[result]=="0" and indicator in seen for _,pred,seen in observed.values()):return []
        def corroborated(steps,pred,seen):
            if len(seen)!=2 or pred[result]=="0":return False
            args=[int(s[2]) for s in steps[:-1]]
            return all(any(c["args"]==args and str(c["expect"])==pred[result] for c in cases)
                       for cases in supported.values())
        if not any(corroborated(*item) for item in observed.values()):return []
        steps=[["fill",field,str(n)] for field,n in zip(fields,boundary["args"],strict=True)]+[["click",button]]
        if any(c["steps"]==steps for c in web[page]):return []
        return [(i,button,dict(kind="web",file=page,steps=steps,check=["text",target],expect=value))
                for i,target,value in ((at,result,boundary["exact"]),(other,indicator,nonzero))]
    return [(at if target==result else other,button,
             dict(kind="web",file=page,steps=steps,check=["text",target],expect=val))
            for steps,pred,seen in observed.values() for target,val in pred.items() if include_seen or target not in seen]


def precision_paths(parts,files,web,rules,supported,point):
    """Named clicks can veto a precision check, never authorize one.

    Keep all original tests. Require an independently complete ID-based
    submission and compare the other predictions only on scratch paths.
    """
    page=page_for("",files,web)
    if not page:return []
    direct,named=[],[]
    for row in web[page]:
        clicks=[s[1] for s in row["steps"] if s[0]=="click"]
        (named if any(s.startswith("@") for s in clicks) else direct).append(row)
    plan=display_pairs(parts,files,{page:direct},rules,supported,boundary=point)
    if not plan or not named:return plan
    (_,submit,number),(_,_,state)=plan
    names={s[1] for row in named for s in row["steps"] if s[0]=="click"}
    buttons=[b for t in parts for b in re.findall(r"(?i)\bclicking (#[A-Za-z][\w-]{0,79}) ",t,re.ASCII)]
    targets=set().union(*(ids(t) for t in parts))
    mapping={}
    for name in names:
        if not re.fullmatch(r"@[A-Za-z][\w-]{0,79}",name,re.ASCII):return []
        matches=[x for x in targets if x[1:].lower()==name[1:].lower()]
        if len(matches)!=1 or buttons.count(matches[0])!=1 or matches[0] in mapping.values():return []
        mapping[name]=matches[0]
    if submit not in mapping.values() or len(mapping)>2:return []
    if any(r["check"][1].startswith("@") or any(s[0] not in ("viewport","click","fill")
            or s[0]=="click" and s[1] not in buttons for s in r["steps"]) for r in direct):return []
    answers={tag([r["steps"],r["check"]]):(r.get("basis"),r["expect"]) for r in direct}
    def matches_output(steps,check):
        return answers.get(tag([steps,check]))
    # The original click-only status has no fill evidence. Never infer
    # default field values from it. Require both explicit zero observations.
    zero=[["fill",s[1],"0"] for s in number["steps"][:-1]]+[["click",submit]]
    if not all(matches_output(zero,r["check"]) for r in (number,state)):return []
    if matches_output(zero,number["check"])[1]!="0":return []
    resets=[]
    for row in named:
        steps=[["click",mapping[s[1]]] if s[0]=="click" else s[:] for s in row["steps"]]
        check=row["check"]
        if steps[0][0]=="viewport":
            if (check!=["fits","body"] or row["expect"] is not True or steps[-1]!=["click",submit]
                    or not all(matches_output(steps[1:],r["check"]) for r in (number,state))):return []
            continue
        if steps==[["click",submit]]:
            if check!=state["check"] or matches_output(zero,check)!=(row.get("basis"),row["expect"]):return []
        elif steps[-1]==["click",submit]:
            if check not in (number["check"],state["check"]) or matches_output(steps,check)!=(row.get("basis"),row["expect"]):return []
        else:
            resets.append(dict(row,steps=steps))
    direct_resets=[r for r in direct if any(s[0]=="click" and s[1]!=submit for s in r["steps"])]
    if resets or direct_resets:
        # Validate the existing clear predictions without transferring
        # any named-button case ID into the evidence for the direct path.
        reset=reset_plan(parts,files,{page:direct+resets},include_seen=True)
        if not reset or any(r.get("basis")!=parts[reset[0]] or r["steps"][-1]!=["click",reset[2]]
                            for r in resets+direct_resets):return []
    return plan


def precision_display(goal,parts,files,web,rules,original,supported):
    """Extend one corroborated ID-based submit with a frozen exact-integer example."""
    if len(web)!=1 or len(rules)!=2 or not all(r.get("precision_examples") for r in rules):return []
    calls=[c for c in original if c["kind"] in ("py","js","ts")]
    keys={(r["file"],r["call"]) for r in rules}
    if set(supported)!=keys or {(c["file"],c["call"]) for c in calls}!=keys:return []
    if any(c.get("derived") or "excludeText" in c for c in original if c["kind"] in ("web","js","py")):return []
    # A bound or formatting direction for the form need not name a function
    # parameter. Do not extend a small example to a capped or styled output.
    if any(not r.get("basis") or r["basis"] not in goal for r in rules):return []
    fields={"#"+p for p in rules[0]["parameters"]}
    if sum(bool(ids(t)&fields) for t in parts)!=1:return []
    if re.search(r"(?i)\b(?:digits?|separators?|group(?:ed|ing)|commas?|thousands?|notations?|scientific|exponential|"
                 r"localized?|localised?|locale\w*|padding|trailing|abbreviat\w*|compact numbers?|"
                 r"caps?|capped|bounded|restricted|maximum|minimum|max|min|maxlength|characters?|"
                 r"exceed\w*|below|above|reject\w*|validat\w*|out of bounds|too large|too big|"
                 r"more than|less than|under \d+|over \d+|(?:tiny|small|large) (?:numbers?|values?))\b|"
                 r"\d\s*(?:\.\.\.?|[-−–—]|to|through|thru|until)\s*[-+−]?\d",goal):return []
    # Recompute the exact pair on copies using only the original observations.
    # Require identical decimal strings and integer inputs, including their types.
    checked=[{k:v for k,v in r.items() if k!="precision_examples"} for r in rules]
    precision_plan(goal,files,calls,checked)
    if any(tag(r["precision_examples"])!=tag(c.get("precision_examples")) for r,c in zip(rules,checked)):return []
    point=checked[0]["precision_examples"][0]
    plan=precision_paths(parts,files,web,rules,supported,point)
    from . import trials
    try:
        for at,_,item in plan:
            raw={k:item[k] for k in ("file","steps","check","expect")}
            trials.validate(dict(raw,basis=parts[at]),goal,files,files)
    except trials.Refused:
        return []
    return plan


def button_rules(goal,parts,files,rules,original,supported):
    """Keep both original properties. Revalidate a common arithmetic quote only in scratch."""
    if not rules or any(r.get("kind")!="property" or "expression" not in r or r.get("basis") not in parts
                        or (r["file"],r["call"]) not in supported for r in rules):return []
    calls=[c for c in original if c["kind"] in ("py","js","ts")]
    if {(c["file"],c["call"]) for c in calls}!={(r["file"],r["call"]) for r in rules}:return []
    if len(rules)==1:return rules if rules[0]["language"]=="js" else []
    if len(rules)!=2 or {r["language"] for r in rules}!={"py","js"}:return []
    a,b=rules
    if any(tag(a[k])!=tag(b[k]) for k in ("call","parameters","expression","ranges")):return []
    if a["basis"]==b["basis"]:return rules
    # An independently quoted equivalence clause is not the arithmetic rule.
    # Require exactly the same validation as an explicit cross-language projection.
    source,peer=(a,b) if a["basis"].lower().startswith("return ") else (b,a)
    if ("expect" not in source or not source["basis"].lower().startswith("return ")
            or any(r.get("shared_from") for r in rules)):return []
    params=source["parameters"]
    formula=re.sub(r"\bx([0-3])\b",lambda m:params[int(m[1])],contracts.render(source["expression"]))
    recipe=dict(file=source["file"],call=source["call"],parameters=params,basis=source["basis"],rule=formula)
    checked=shared_property(goal,files,calls,[source],dict(properties=[recipe]))
    if not checked or checked["file"]!=peer["file"] or parts[checked["shared_clause"]]!=peer["basis"]:return []
    return [source,checked]


def button_plan(goal,parts,files,web,rules,original,supported):
    """Use name-based examples as witnesses for separate, explicitly requested ID tests.

    The scratch plan cannot supply evidence IDs. Both paths must actually run.
    """
    page=page_for("",files,web)
    if not page or len(web)!=1 or any(r.get("derived") for r in web[page]):return []
    names={a[1] for r in web[page] for a in r["steps"] if a[0]=="click"}
    if len(names)!=2 or any(not re.fullmatch(r"@[A-Za-z][\w-]{0,79}",n,re.ASCII) for n in names):return []
    buttons=[b for s in parts for b in re.findall(r"(?i)\bclicking (#[A-Za-z][\w-]{0,79}) ",s,re.ASCII)]
    if len(buttons)!=2:return []
    targets=set().union(*(ids(s) for s in parts))
    mapping={}
    for name in names:
        matches=[t for t in targets if t[1:].lower()==name[1:].lower()]
        if len(matches)!=1 or matches[0] not in buttons:return []
        mapping[name]=matches[0]
    if len(set(mapping.values()))!=2:return []
    scratch={page:[]}
    for row in web[page]:
        if ("excludeText" in row or row["check"][1].startswith("@") or
                any(a[0] not in ("fill","click","viewport") for a in row["steps"])):return []
        steps=[["click",mapping[a[1]]] if a[0]=="click" else a[:] for a in row["steps"]]
        scratch[page].append(dict(row,steps=steps))
    reset=reset_plan(parts,files,scratch,include_seen=True)
    if not reset:return []
    verified=button_rules(goal,parts,files,rules,original,supported)
    pairs=display_pairs(parts,files,scratch,verified,supported,include_seen=True)
    if not pairs:return []
    at,_,button,_,effects=reset
    plan=pairs+[(at,button,item) for item in effects]
    # Every click observation must have a matching owner clause, path and answer.
    # Never carry a name-based case ID into the new evidence links.
    answers={tag([c["steps"],c["check"]]):(parts[i],c["expect"]) for i,_,c in plan}
    for row in scratch[page]:
        if not any(a[0]=="click" for a in row["steps"]):continue
        if answers.get(tag([row["steps"],row["check"]]))!=(row.get("basis"),row["expect"]):return []
    # Use the same selector, quote, sensitivity and size checks as designer cases.
    from . import trials
    try:
        for i,_,c in plan:
            trial={k:c[k] for k in ("file","steps","check","expect")}
            trials.validate(dict(trial,basis=parts[i]),goal,files,files)
    except trials.Refused:
        return []
    return plan


def item_values(clause, parts, actions, web, rules, page, files):
    """Require an independent reason to treat each submitted value as one row.
    A phrase like 'newest entries' or a string of space-separated words is insufficient.
    """
    submissions=repeated_submissions(actions)
    if len(submissions)<3 or sum(len(s)+1 for s in submissions)!=len(actions):return []
    fields=[a[1] for a in submissions[0]]
    if len(set(fields))!=len(fields):return []
    if any(not re.fullmatch(r"0|-?[1-9]\d{0,8}",a[2],re.ASCII) for batch in submissions for a in batch):return []
    arguments=[[int(a[2]) for a in batch] for batch in submissions]
    if (len(fields)==1 and re.search(r"(?i)\bprepend each (?:entered )?(?:integer|number)\b",clause)
            and re.search(r"(?i)\bas a (?:separate |single )?li\b",clause)):
        return [a[0] for a in arguments]
    if not re.search(r"(?i)\b(?:one|a single) li containing (?:only |just )?(?:the )?(?:result|value|number)\b",clause):
        return []
    # A portable integer rule needs a binding between this particular public
    # button, its argument fields and a separate measured-output example.
    button=actions[-1][1]
    if not re.fullmatch(r"[@#][A-Za-z][\w-]*",button,re.ASCII):return []
    trigger=button if button.startswith("#") else "#"+button[1:].lower()
    bindings=[]
    calls=[]
    for q in parts:
        if page_for(q,files,{page})!=page:continue
        if (len(q)>200 or OPTIONAL.search(q) or not mentions(q,trigger) or
            not re.search(r"(?i)\bclick\w*\b",q) or not re.search(r"(?i)\bcall\w*\b",q) or
            not re.search(r"(?i)\b(?:number|numerical|numeric|integer)\b",q)
            or re.search(r"(?i)\b(?:not|never|no|if|unless|later|avoid|instead|without|or)\b",q)):continue
        remaining=ids(q)-{trigger}
        if len(remaining)!=1:return []
        called=re.search(r"(?i)\bcall(?:s|ing)?\s+(?:(?:the|that)\s+)?("+IDENT+r")\b",q,re.ASCII)
        if not called:return []
        name=called[1]
        if name.lower()=="function":
            explicit=re.match(r"\s+(?:(?:named|called)\s+)?("+IDENT+r")\s*\(",q[called.end():],re.ASCII)
            if explicit:name=explicit[1]
            elif not re.match(r"(?i)\s*(?:,|and\b|when\b|on\b|to\b)",q[called.end():]):return []
        if name.lower()!="function":calls.append((name,q))
        bindings.append(remaining.pop())
    if len(set(bindings))!=1:return []
    candidates=[q for q in rules if q.get("language")=="js" and "expression" in q and
                ["#"+p for p in q["parameters"]]==fields and
                any(mentions(t,q["file"]) and signature(t,q["call"])==q["parameters"] for t in parts)]
    if len(candidates)!=1:return []
    rule=candidates[0]
    for name,claim in calls:
        if name!=rule["call"]:return []
        if re.search(r"\b"+re.escape(name)+r"\s*\(",claim) and signature(claim,name)!=rule["parameters"]:return []
    if not all(contracts.applies(rule,args) for args in arguments):return []
    outputs=[contracts.expected(rule,args) for args in arguments]
    if not all(contracts.integer(y) for y in outputs):return []
    width=len(fields)+1
    joined=False
    for i,value in enumerate(outputs):
        group=actions[i*width:(i+1)*width]
        tied=[c.get("expect") for c in web if c.get("steps")==group and c["check"][0] in ("text","rawText")
              and c["check"][1]==bindings[0]]
        if any(str(value)!=t for t in tied):return []
        if tied:joined=True
    if not joined:return []
    return outputs


def undetected_orders(values):
    """Numeric and default string sorting can disagree for values such as 2 and 12."""
    strings=list(map(str,values))
    same={name for name,inputs in (("number",values),("text",strings)) if inputs==sorted(inputs)}
    same.update("reverse "+name for name,inputs in (("number",values),("text",strings))
                if inputs==sorted(inputs,reverse=True))
    if values==values[::-1]:same.add("reversal")
    return same


def varied_sequence(actions, values, size):
    """Pick a permutation that eliminates a remaining ordering ambiguity."""
    shown=values[-size:][::-1]
    ambiguous=undetected_orders(shown)
    if not ambiguous:return None
    n=len(values)
    span=len(actions)//n
    if span*n!=len(actions):return None
    best=None
    score=(len(ambiguous),0)
    for i in range(n):
        for j in range(i+1,n):
            order=list(range(n))
            order[i],order[j]=order[j],order[i]
            seq=[values[k] for k in order[-size:][::-1]]
            extra=undetected_orders(seq)
            rank=len(ambiguous.intersection(extra)),len(extra)
            if rank>=score:continue
            score=rank
            best=[step for k in order for step in actions[k*span:(k+1)*span]],seq
    return best


def compatible_row(item, target, vector):
    """Never overwrite a designer's individual value, formatting or count."""
    how,selector=item["check"]
    if how=="count" and list_selector(selector)==target:return item["expect"]==len(vector)
    if how not in ("text","rawText","contains"):return True
    if selector==target:
        expected=" ".join(map(str,vector))
        if how=="rawText":return False
    else:
        match=re.fullmatch(re.escape(target)+r"\s+(?:>\s+)?li:(?:(first|last)-(?:child|of-type)|nth-(?:child|of-type)\((\d+)\))",selector)
        if not match:return not re.match(re.escape(target)+r"(?![\w-])",selector)
        pos=(0 if match[1]=="first" else len(vector)-1 if match[1]=="last" else int(match[2])-1)
        if not 0<=pos<len(vector):return False
        expected=str(vector[pos])
    if not isinstance(item["expect"],str):return False
    return item["expect"] in expected if how=="contains" else item["expect"]==expected


def row_plans(parts,files,web,rules):
    """Check exact leaf values, multiplicity and order for explicit integer lists."""
    for at,clause in enumerate(parts):
        size=cap(clause)
        names=ids(clause)
        if (not size or size<3 or len(names)!=1 or not re.search(r"(?i)\bprepend\b",clause)
                or not re.search(r"(?i)\bli\b",clause)
                or re.search(r"(?i)\b(?:uniqu\w*|dedup\w*|sort\w*|distinct|round\w*|format\w*|skip)\b",clause)):
            continue
        target=next(iter(names))
        page=page_for(clause,files,web)
        if not page:continue
        scoped=[q for q in parts if ids(q)=={target} and page_for(q,files,web)==page]
        if {cap(q) for q in scoped if cap(q)}!={size}:continue
        restored=[i for i,q in enumerate(parts) if persists_list(q) and page_for(q,files,web)==page
                  and ordered_target(parts,q,page,files)==target]
        if any((mentions(q,target) or re.search(r"(?i)\b(?:entr(?:y|ies)|rows?|list|items?|values?|results?)\b",q))
               and re.search(r"(?i)\b(?:prefi\w*|suffi\w*|round\w*|format\w*|currency|dollars?|percent\w*|sort\w*|dedup\w*)\b|[$%€£]",q)
               for q in parts):continue
        journeys=web[page]
        for row in sorted(journeys,key=lambda r:-len(r["steps"])):
            how,sel=row["check"]
            if not ((how=="text" and target==sel) or (how=="count" and list_selector(sel)==target)):continue
            steps=row["steps"]
            if steps[-1:]==[["reload"]]:
                if not restored:continue
                steps=steps[:-1]
            if not steps or len(steps)>17:continue
            values=item_values(clause,parts,steps,journeys,rules,page,files)
            if len(values)<size:continue
            if len(set(values))!=len(values) and not re.search(r"(?i)\b(?:including|keep|allow) duplicates\b",clause):continue
            shown=values[-size:][::-1]
            expected=" ".join(map(str,shown)) if how=="text" else size
            if expected!=row["expect"]:continue
            # Do not derive a competing assertion when another observation of
            # this sequence already contradicts a predicted count or value.
            checks=[(steps,shown)]
            varied=varied_sequence(steps,values,size)
            if varied:checks.append(varied)
            def agrees(actions,vector):
                return all(compatible_row(item,target,vector) for item in journeys if item["steps"]==actions)
            choices=[]
            for actions,seq in checks:
                if not agrees(actions,seq) or (restored and not agrees(actions+[["reload"]],seq)):continue
                choices.append((actions,seq))
            if not choices or choices[0][0]!=steps:continue
            yield at,page,target+" li",restored,choices
            break


def literal_csv(text):
    """One unambiguous, explicitly counted list of simple quoted CSV records."""
    match=re.fullmatch(r'(?:use|write) (?:the )?header ("[^"]+"|“[^“”]+”),? then (?:exactly )?'
                       r'([1-9][0-9]?|[a-z]+) (?:data )?(rows?) (.+) in that order',text,re.I|re.ASCII)
    if not match:return
    header,count,word,body=match.groups()
    words="zero one two three four five six seven eight nine ten eleven twelve".split()
    n=int(count) if count.isdecimal() else words.index(count.lower()) if count.lower() in words else 0
    if not 1<=n<=12 or (n==1)!=(word.lower()=="row"):return
    left,right=header[0],header[-1]
    quoted=re.findall(left+r'[^“”"]+'+right,body)
    if len(quoted)!=n:return
    forms=[", ".join(quoted)]
    if n>1:forms.extend(", ".join(quoted[:-1])+join+quoted[-1] for join in (" and ",", and "))
    if body not in forms:return
    records=[literal[1:-1].split(",") for literal in [header,*quoted]]
    cols=records[0]
    if not 2<=len(cols)<=12 or len(set(col.casefold() for col in cols))!=len(cols):return
    if any(len(r)!=len(cols) for r in records):return
    if any(x.strip()!=x or not re.fullmatch(r"[A-Za-z0-9_][\w .+/-]{0,63}|-[1-9][0-9]{0,15}",x,re.ASCII)
           for r in records for x in r):return
    return records


def exact_documents(parts,files,original,gaps):
    """Cross-check complete literals against every earlier prediction for the same named file."""
    from . import source_probe, trials
    def precise(v):
        if type(v) is dict:return all("\0" not in k and precise(x) for k,x in v.items())
        if type(v) is list:return all(precise(x) for x in v)
        return type(v) is not float
    groups=defaultdict(list)
    for c in original:
        if c["kind"] in ("json","table") and c["file"] in files:
            groups[c["file"]].append(c)
    for name,cases in groups.items():
        if not any(not c.get("derived") for c in cases):continue
        hits=[(i,t) for i,t in enumerate(parts) if mentions(t,name)]
        if len(hits)!=1:
            if sum(bool(re.match(r"(?i:in) "+re.escape(name)+r",? (?i:store|write|use) ",t)) for _,t in hits)>1:
                gaps.append(name+" · more than one instruction names the data file. Review its intended contents.")
            continue
        at,text=hits[0]
        if len(text)>200 or OPTIONAL.search(text):continue
        match=re.fullmatch(r"(?i:in) "+re.escape(name)+r",? (.+)",text.removesuffix("."))
        if not match:continue
        # A literal qualified elsewhere as illustrative or open-ended is not
        # a closed-world contract. Leave the designer's predictions intact.
        if at and parts[at-1].endswith(":"):continue
        if any(OPTIONAL.search(t) or re.search(
                r"(?i)\b(?:for example|illustrat\w*|examples? only|ignore|override|instead|unless|"
                r"any order|reorder\w*|(?:more|additional|extra|other) (?:rows?|records?|columns?|keys?|fields?))\b",t)
               for i,t in enumerate(parts) if i!=at):continue
        phrase=match[1]
        kind=cases[0]["kind"]
        try:
            if kind=="json":
                if not name.lower().endswith(".json") or any(c["file"]=="@targets" for c in original):continue
                literal=re.fullmatch(r"(?:store|write|use) exactly (?:the )?JSON (object|array) (.+)",phrase,re.I|re.ASCII)
                if not literal:continue
                expected=source_probe.parse_json(literal[2])
                if type(expected) is not (dict if literal[1].lower()=="object" else list) or not precise(expected):
                    raise ValueError
                data=dict(file=name,kind=kind,pointer="",expect=expected)
                description="compare the entire parsed JSON value, including exact keys, types and array order"
            else:
                if not name.lower().endswith(".csv"):continue
                expected=literal_csv(phrase)
                if not expected:
                    if re.fullmatch(r"(?:use|write) (?:the )?header .+ in that order",phrase,re.I|re.ASCII):
                        raise ValueError
                    continue
                data=dict(file=name,kind=kind,op="records",expect=expected)
                description="compare the parsed CSV header, all cells and the exact row count in order"
            trials.validate_limits(dict(data,basis=text))
        except (ValueError,TypeError,OverflowError,RecursionError,trials.Refused):
            gaps.append(name+" · the literal was ambiguous or outside the supported data limits. Review the complete file.")
            continue
        known=[]
        try:
            for case in cases:
                if kind=="json":
                    value=source_probe.pointer_value(expected,case["pointer"])
                    if case["pointer"]=="":known.append(case["id"])
                elif case.get("op")=="records":
                    value=expected
                    known.append(case["id"])
                else:
                    value=expected[case["row"]+1][expected[0].index(case["column"])]
                if tag(value)!=tag(case["expect"]):raise ValueError
        except (KeyError,IndexError,ValueError):
            gaps.append(name+" · conflicting predictions for the stated contents. Review the designer's original cases.")
            continue
        yield at,name+" · "+description,known,data


def freeze(goal, files, rows, rules, *, permit_growth=True):
    """Add checkable observations with exact provenance, independently of model quotes."""
    if not rows or not any(c["kind"] in {"py", "web", "js", "ts"} or
               permit_growth and c["kind"] in {"json", "table"} for c in rows):
        return [], [], []
    parts = clauses(goal)
    links, notes, gaps = [], [], []
    original = list(rows)
    groups = defaultdict(list)
    web = defaultdict(list)
    for c in original:
        if c["kind"] in ("py", "js", "ts"):
            groups[c["file"], c["call"]].append(c)
        elif c["kind"] == "web":
            web[c["file"]].append(c)
    program = [f for f in files if f.lower().endswith((".py", ".js", ".mjs", ".cjs", ".ts", ".html", ".htm", ".css"))]
    py = [f for f in program if f.lower().endswith(".py")]
    supported = {k: v for k, v in groups.items() if len(v) >= 2}
    index = {(r["file"], r["call"]): r for r in rules if r.get("expression") is not None}
    allocated = {}
    checks = {}
    # Work on quote-sized clauses only. Longer descriptions stay available to the reviewer.
    # Use unused designer slots without increasing the total execution ceiling.
    budget=MAX_EXTRA+min(16,max(0,32-len(original)))
    def extra(data, at):
        if len(rows) - len(original) >= budget:
            gaps.append("The extra requirement checks reached their budget. Inspect the remaining clauses.")
            return None
        row = dict(data, id="case-"+str(len(rows)+1), basis=parts[at], derived=True)
        rows.append(row)
        return row
    def link(at, method, ids):
        ids = list(dict.fromkeys(x for x in ids if x))
        if ids:
            for item in links:
                if item["clause"]==at and item["method"]==method:
                    item["ids"]=list(dict.fromkeys([*item["ids"],*ids]))
                    return
            links.append(dict(clause=at, method=method, ids=ids))
    def source(at, path, op, **options):
        spec = dict(op=op, **options)
        key = (path, tag(spec))
        if key not in checks:
            checks[key] = extra(dict(kind="structure", file=path, inspect=spec, expect=True), at)
        item = checks[key]
        if item:
            link(at, path+" · "+source_rules.LABELS[op], [item["id"]])
    def new_call(key, args, value, at):
        if not permit_growth:
            return None
        path, call = key
        stamp = key, tag(args)
        if stamp not in allocated:
            prototype=groups[key][0]
            call_data=dict(kind=prototype["kind"], file=path, call=call, args=args, expect=value)
            if prototype.get("signature"):
                call_data["signature"]=prototype["signature"]
            allocated[stamp] = extra(call_data, at)
        return allocated[stamp]

    precision_gap=None
    if any(item.get("precision_examples") for item in rules):
        notes.append("Run both functions on individually safe integers whose exact answers exceed JavaScript Number precision. Keep the comparisons as decimal integers. An exact BigInt result can preserve those answers.")
        precision_gap="The large-integer checks cover only the listed function calls. Check input parsing and display separately. No JavaScript proof is established."
    for item in rules:
        if item.get("shared_from"):
            link(item["shared_clause"], "Apply the same integer rule in both files. Compare each implementation separately.",
                 [item["shared_from"],item["id"]])
            notes.append(item["file"]+" · reuse the integer rule from "+item["shared_from"]+
                         " because the request names identical results. Review the shared formula once for both implementations.")
            gaps.append("The two implementations share an expected formula. JavaScript checks sample finite values. They do not establish unlimited integer precision.")
    for at, text in enumerate(parts):
        if len(text) > 240 or OPTIONAL.search(text):
            continue
        named = [n for n in program if n in text and mentions(text,n)]
        py_paths = [p for p in py if p in named]
        # A citation to one constraint cannot close a distinct, unmeasured
        # constraint carried in the very same sentence.
        if re.search(r"(?i)\b(?:no|without|forbid|avoid)\b[^.!?]{0,100}\b(?:extra|other|additional|untracked) files?\b",text):
            gaps.append("The frozen inventory covers named files. Check the folder separately for additional files outside that inventory.")
        if re.search(r"(?i)\b(?:no|without|forbid|avoid)\b[^.!?]{0,100}\b(?:packages?|dependencies|libraries|frameworks?)\b",text):
            gaps.append("Offline observations do not identify the origin of bundled code. Inspect the dependency list separately.")
        # Never silently apply an unqualified prohibition to a different file
        # (notably test runners, which often need imports and I/O).
        if not named and len(program)==1 and py:
            py_paths = py
        if not named and len(py)==1 and re.search(r"(?i)\bpython\b", text):
            py_paths = py
        explicit = [(p, call) for p, call in supported if signature(text, call)
                    and (not named or p in named)]
        if not named and len(explicit)==1 and explicit[0][0] in py:
            py_paths = [explicit[0][0]]
        unambiguous = not re.search(r"(?i)\b(?:not|never|avoid|no)\s+(?:a |one |the )?(?:pure|sync(?:hronous)?|single)\b", text)
        for path in py_paths:
            calls = [key for key in supported if key[0]==path]
            if not calls:
                continue
            if unambiguous and not re.search(r"(?i)\basync(?:hronous)?\b",text) and (PURE.search(text) or SYNC.search(text) or SINGLE.search(text)):
                for key in calls:
                    params = signature(text, key[1])
                    if params and all(len(c["args"])==len(params) for c in groups[key]):
                        source(at, path, "interface", name=key[1], parameters=params, single=bool(SINGLE.search(text)))
                    elif params:
                        gaps.append(path+" · the declared parameter count conflicts with the proposed inputs.")
                if PURE.search(text):
                    source(at, path, "pure")
            if IMPORT.search(text):
                source(at, path, "imports")
            if NO_IO.search(text):
                source(at, path, "io")
        if (IMPORT.search(text) or NO_IO.search(text)) and not any(p in py_paths for p,_ in supported):
            gaps.append("The requested import or I/O restriction lacks a uniquely identified, exercised Python target. Review the file scope.")
        if OFFLINE.search(text) and not NOT_OFFLINE.search(text):
            for page, journeys in web.items():
                if named and page not in named:
                    continue
                actions = [c["id"] for c in journeys if c.get("steps")]
                if actions:
                    link(at, page+" · browser interactions with external traffic blocked", actions)
            for (path, call), examples in supported.items():
                if path in py_paths:
                    link(at, path+" · isolated calls without imports, file access or networking", [c["id"] for c in examples])
        # A network observation must name both the page and its explicitly required assets.
        if LINK.search(text) and not WEB_EXCLUSION.search(text):
            for page in web:
                if page not in named:
                    continue
                for asset in named:
                    if not asset.lower().endswith((".js",".mjs",".cjs",".css")):
                        continue
                    key = page, asset
                    if key not in checks:
                        checks[key] = extra(dict(kind="web", file=page, steps=[], check=["loaded",asset], expect=True), at)
                    c = checks[key]
                    if c:
                        link(at, page+" · observed the browser loading "+asset, [c["id"]])
        # Browser observations are tied to one page and to explicitly named
        # public targets. Never infer the script mode from a file extension.
        if not WEB_EXCLUSION.search(text) and not re.search(r"(?i)\bmodules?\b",text):
            page=page_for(text,files,web)
            targets = [n for n in named if n.lower().endswith((".js",".mjs",".cjs"))]
            if re.search(r"(?i)\bclassic (?:javascript )?(?:script|scripts)\b",text):
                if page and len(targets)==1:
                    asset=targets[0]
                    key = ("classic",page,asset)
                    if key not in checks:
                        checks[key] = extra(dict(kind="web",file=page,steps=[],check=["classic",asset],expect=True),at)
                    case=checks[key]
                    if case:
                        link(at,page+" · Chromium parsed "+asset+" as a classic script at load time",[case["id"]])
                    if re.search(r"(?i)\bstandalone (?:javascript )?function\b",text):
                        choices = [k for k in supported if k[0]==asset and groups[k][0]["kind"]=="js"]
                        requested=re.search(r"(?i)\bstandalone (?:javascript )?function(?: (?:named|called))?\s+"
                                            r"[`'\"]?("+IDENT+r")\b",text,re.ASCII)
                        if requested:
                            choices=[k for k in choices if k[1]==requested[1]]
                        if len(choices)==1:
                            key=choices[0]
                            link(at,asset+" · isolated calls to "+key[1]+" without the rest of the page",
                                 [r["id"] for r in supported[key]])
                        else:
                            gaps.append(asset+" · no unique exercised function matches the requested standalone interface.")
                else:
                    gaps.append("The classic script requirement needs one named script and one exercised page.")
            # Only simple, explicitly listed IDs that the journeys fill are
            # eligible. A generic reference to labels does not identify fields.
            m=re.search(r"(?i)\blabel(?:l)?ed (?:(?:integer|text|numeric|number|input) ){0,2}(?:inputs?|fields?)\s*:?\s+"
                        r"(?P<fields>#[A-Za-z][\w-]*(?:(?:\s*,\s*(?:and\s+)?|\s+and\s+)#[A-Za-z][\w-]*)*)\s*[.!?]?$",text,re.ASCII)
            if m:
                names=list(dict.fromkeys(re.findall(r"#[A-Za-z][\w-]*",m["fields"],re.ASCII)))
                prefixes={target:label_prefix(web.get(page,[]),target) for target in names}
                if not page or any(p is None for p in prefixes.values()):
                    gaps.append("An explicit label request needs one exercised page and matching field IDs in the journeys.")
                else:
                    for target in names:
                        key=("labeled",page,target)
                        if key not in checks:
                            checks[key]=extra(dict(kind="web",file=page,steps=prefixes[target],check=["labeled",target],expect=True),at)
                        case=checks[key]
                        if case:
                            link(at,page+" · visible field "+target+" has a nonempty associated label",[case["id"]])
        page=page_for(text,files,web)
        if page and permit_growth and persists_list(text):
            journey=order_journey(parts,page,web,text,files)
            if journey:
                actions,selector=journey
                key=("restoredOrder",page,selector)
                if key not in checks:
                    checks[key]=extra(dict(kind="web",file=page,steps=actions,check=["restoredOrder",selector],expect=True),at)
                case=checks[key]
                if case:
                    link(at,page+" · compare all visible "+selector+" values in order across a reload",[case["id"]])
        if page and permit_growth:
            for base,direct,_ in clear_journeys(text,parts,files,web[page]):
                selector=base["check"][1]
                key=("populated",page,selector,tag(direct[:-1]))
                if key not in checks:
                    checks[key]=extra(dict(kind="web",file=page,steps=direct[:-1],check=["populated",selector],expect=True),at)
                case=checks[key]
                if case:
                    link(at,page+" · a visible "+selector+" row exists before clearing",[case["id"]])
        # Integer is an input domain. Absent an explicit request to reject other
        # types, never manufacture expected exceptions or non-integer semantics.
        domain = DOMAIN.search(text)
        if domain and not re.search(r"(?i)\b(?:non[- ]?integers?|strings?|floats?|except|not|between|from|through|only if|excluding|bounded|range)\b|[<>\[\]]", text):
            chosen = [k for k in supported if k[0] in py_paths or k in explicit and k[0] in py]
            if len(chosen)==1:
                key = chosen[0]
                examples = groups[key]
                n = len(examples[0]["args"])
                numeric = [c for c in examples if len(c["args"])==n and all(contracts.integer(x) for x in c["args"])]
                if not n or n>4 or len(numeric)!=len(examples):
                    gaps.append(key[0]+" · expected integer arguments could not be confirmed for every example.")
                    continue
                ids = [c["id"] for c in numeric]
                rule = index.get(key)
                explicit_all=bool(re.search(r"(?i)\ball integers?\b",domain[0]))
                tail=text[domain.end():].strip(" .!?")
                if (rule and not any(rule["ranges"]) and len(rule["parameters"])==n and not tail
                        and not contracts.constrained_inputs(goal,rule["parameters"])
                        and (explicit_all or not re.search(r"(?i)\b(?:positive|nonnegative|non-negative|natural|unsigned|negative|odd|even)\b",text))):
                    ids.append(rule["id"])
                    # Bound additional controls to integer arguments inside the
                    # reviewed domain. Compute answers only from the frozen rule.
                    for value in (-1,0,1):
                        args = [value]*n
                        if any(c["args"]==args for c in numeric):
                            continue
                        expected = contracts.expected(rule,args)
                        if contracts.integer(expected):
                            c = new_call(key,args,expected,at)
                            if c:
                                ids.append(c["id"])
                    link(at,key[0]+" · integer calls and the reviewed integer model",ids)
                else:
                    link(at,key[0]+" · finite integer inputs only",ids)
                    gaps.append(key[0]+" · integer examples do not cover the whole domain. No unrestricted integer rule was confirmed.")
    # For explicitly equivalent functions in two files, replay the union of
    # already independent integer inputs. Do not invent a cross-file relationship.
    paired_interface=False
    peers=[]
    for at, text in enumerate(parts):
        if not permit_growth or len(text)>240 or OPTIONAL.search(text) or not SAME.search(text):
            continue
        if re.search(r"(?i)\b(?:not|never|different|unless|except|approximately|almost|only)\b",text):
            continue
        pair = [k for k in supported if mentions(text,k[0]) and signature(text,k[1])]
        equivalence = re.search(r"(?i)\b(?:same|identical|matching) (?:integer |numeric |pure |standalone )?(?:function|results?|outputs?|answers?|behavior|behaviour)\b|\bmust agree\b", text)
        if not equivalence or len(pair)!=2 or pair[0][1]!=pair[1][1] or pair[0][0]==pair[1][0]:
            continue
        values = {}
        conflict = False
        n = len(signature(text,pair[0][1]))
        for c in rows:
            key = c["file"],c.get("call")
            if key not in pair:
                continue
            if len(c["args"])!=n or not all(contracts.integer(x) for x in [*c["args"], c["expect"]]):
                conflict = True
                break
            args = tuple(c["args"])
            other = values.setdefault(args,{})
            if any(tag(c["expect"])!=tag(q["expect"]) for q in other.values()):
                conflict = True
                break
            other[key] = c
        if conflict:
            gaps.append("The proposed cross-file examples disagree or lack a common integer interface. Compare both implementations separately.")
            continue
        ids = []
        for args, by_key in values.items():
            value = next(iter(by_key.values()))["expect"]
            for key in pair:
                if key not in by_key:
                    rule = index.get(key)
                    if rule and (not contracts.applies(rule,list(args)) or contracts.expected(rule,list(args))!=value):
                        gaps.append("An additional paired input conflicts with a property. Inspect the two interfaces.")
                        continue
                    row = new_call(key,list(args),value,at)
                    if row:
                        by_key[key]=row
            if len(by_key)==2:
                ids.extend(by_key[k]["id"] for k in pair)
        if ids:
            paired_interface=True
            peers.append((at,pair))
            link(at,"Same expected result on "+str(len(ids)//2)+" input pairs across "+pair[0][0]+" and "+pair[1][0],ids)
    if permit_growth:
        # The original examples stay first. Never invent coverage for the
        # neighboring sentences of a shared arithmetic quotation.
        for at,text in enumerate(parts):
            for key,rule in index.items():
                if key not in supported or rule.get("basis","") not in goal:continue
                proposal=amount_examples(text,rule)
                if not proposal:continue
                sign,value,examples=proposal
                existing={tag(c["args"]):c for c in rows if (c["file"],c.get("call"))==key}
                if any(tag(args) in existing and tag(existing[tag(args)]["expect"])!=tag(expected)
                       for args,expected in examples):
                    gaps.append(key[0]+" · a fixed amount conflicts with a proposed answer.")
                    continue
                if sum(tag(args) not in existing for args,_ in examples)>budget-(len(rows)-len(original)):
                    gaps.append("No room for both fixed-amount examples. Review the arithmetic separately.")
                    continue
                paired=[existing.get(tag(args)) or new_call(key,args,answer,at) for args,answer in examples]
                if all(paired):
                    term="deduction" if sign<0 else "addition"
                    link(at,key[0]+" · two inputs for a fixed "+term+" of "+str(value)+
                         " with unnamed arguments at zero",[c["id"] for c in paired]+[rule["id"]])
        for at,page,selector,restored,choices in row_plans(parts,files,web,rules):
            observed=[]
            for steps,seq in choices:
                for again in ([False,True] if restored else [False]):
                    path=steps+[["reload"]] if again else steps
                    marker=("rowTexts",page,selector,tag(path))
                    if marker not in checks:
                        checks[marker]=extra(dict(kind="web",file=page,steps=path,
                            check=["rowTexts",selector],expect=list(map(str,seq))),at)
                    item=checks[marker]
                    if not item:continue
                    observed.append(seq)
                    link(at,page+" · compare each visible "+selector+" value, including count and position",[item["id"]])
                    if again:
                        for clause in restored:
                            link(clause,page+" · exact visible rows after reload",[item["id"]])
            if observed and set.intersection(*(undetected_orders(seq) for seq in observed)):
                gaps.append(page+" · these retained values cannot rule out every tested sort order and reversal.")
        reset=reset_plan(parts,files,web)
        if reset:
            at,page,button,known,missing=reset
            if len(missing)>budget-(len(rows)-len(original)):
                gaps.append(page+" · no room for the complete set of reset checks. Review the remaining effects.")
            else:
                added=[extra(data,at)["id"] for data in missing]
                link(at,page+" · check for zero field values and empty visible output text after clicking "+button,known+added)
        pairs=display_pairs(parts,files,web,rules,supported)
        if len(pairs)>budget-(len(rows)-len(original)):
            gaps.append("Too little space to check all paired numbers and status words. Inspect both outputs separately.")
        else:
            for at,button,data in pairs:
                case=extra(data,at)
                link(at,data["file"]+" · check visible "+data["check"][1]+" text after "+button+" on the same inputs as its companion output",[case["id"]])
        # Price contrasts must fit in full across all named implementations.
        contrast,issue=pricing.propose(parts,goal,rows,supported,index,signature,mentions,paired_interface)
        if issue:gaps.append(issue)
        if contrast:
            bundles,answers,observed=contrast
            for priority,bundle in enumerate(bundles):
                anchors={}
                for at,_,points in bundle:
                    for point in points:anchors.setdefault(point,at)
                needed=sum(point not in available for point in anchors for available in observed.values())
                if needed>budget-(len(rows)-len(original)):
                    gaps.append("The remaining space cannot hold the entire pricing comparison. Inspect any untested boundaries.")
                    if priority==0:break
                    continue
                for key,available in observed.items():
                    for point,at in anchors.items():
                        if point not in available:
                            available[point]=new_call(key,list(point),answers[point],at)
                    for at,method,points in bundle:
                        link(at,key[0]+" · "+method,[available[p]["id"] for p in points])
                if priority==0:
                    notes.append("Calculate finite examples from the written setup and unit prices. Compare them with every original prediction and the integer rule before adding calls.")
        for at,method,known,data in exact_documents(parts,files,original,gaps):
            if not known:
                item=extra(data,at)
                if not item:continue
                known=[item["id"]]
            link(at,method,known)
        direct=button_plan(goal,parts,files,web,rules,original,supported)
        if len(direct)>budget-(len(rows)-len(original)):
            gaps.append("Too little space for all requested button ID checks. Accessible names alone cannot verify IDs.")
        elif direct:
            for at,button,data in direct:
                case=extra(data,at)
                prior=data["steps"][-2]
                method=("check for zero field values and empty output text after clicking "+prior[1]+" then "+button
                        if prior[0]=="click" else "read "+data["check"][1]+" after clicking "+button)
                link(at,data["file"]+" · "+method+" by ID",[case["id"]])
            notes.append("Exercise the requested button IDs separately. The accessible names may select different controls.")
        cancellation=opposite_pair(parts,peers,rows,rules)
        if cancellation:
            at,seen,answers=cancellation
            needed=sum(p not in available for available in seen.values() for p in answers)
            if needed>budget-(len(rows)-len(original)):
                gaps.append("No room for both signed comparisons across the two implementations.")
            else:
                cases=[]
                for point,value in answers.items():
                    for key,available in seen.items():
                        cases.append(available.get(point) or new_call(key,list(point),value,at)["id"])
                link(at,"Compare both functions on equal and opposite inputs in each order",cases)
                notes.append("Check for accidental cancellation by reversing two opposing signs and recomputing each answer from both integer rules.")
        large=precision_display(goal,parts,files,web,rules,original,supported)
        if len(large)>budget-(len(rows)-len(original)):
            gaps.append("No room for both the exact integer display and its status on a large input.")
        elif large:
            for at,button,data in large:
                case=extra(data,at)
                link(at,data["file"]+" · check "+data["check"][1]+" after "+button+" on the exact integer example",[case["id"]])
            notes.append("Submit one large input combination from both integer rules. Compare the exact visible digits and the status on that path.")
            precision_gap="The large-integer display check covers one input combination. Other magnitudes and input formats remain open. No JavaScript proof is established."
    if precision_gap:gaps.insert(0,precision_gap)
    if re.search(r"(?i)\b(?:beautiful|polished|tiny|intuitive|delightful|user-friendly)\b",goal):
        gaps.append("A judgment about appearance, ease of use or size requires your review. The linked technical observations cannot establish it.")
    n = len(rows)-len(original)
    if n:
        notes.append("Repeat "+str(n)+" additional checks derived from explicit requirements. Keep them fixed through repairs.")
    if any(c.get("derived") and c["kind"]=="json" and c["pointer"]=="" for c in rows):
        notes.append("Read the complete JSON value. Object key order and insignificant whitespace may vary.")
    if any(c["kind"]=="table" and c.get("op")=="records" for c in rows):
        notes.append("Read the complete CSV, including header and row order. Equivalent quoting and line endings may vary.")
    if any(c["kind"]=="structure" for c in rows):
        notes.append("Parse the entire Python module without importing it. Check the named source constraints against positive and faulty controls. Unknown effects stay open.")
    if any(c.get("check",[""])[0]=="loaded" for c in rows):
        notes.append("Require the browser to request each named asset at page load. Loading a file does not prove that its code was used.")
    if any(c.get("check",[""])[0]=="classic" for c in rows):
        notes.append("Observe how Chromium classifies the named script during parsing. Mixed script modes or missing classification stay open.")
    if any(c.get("check",[""])[0]=="labeled" for c in rows):
        notes.append("Check each named field for a visible control and a programmatic label. Label meaning and visual quality still need review.")
    if any(c.get("check",[""])[0]=="rowTexts" for c in rows):
        notes.append("Read each visible list item separately. Check its exact position, including duplicate entries, on the frozen journeys.")
    if any(c.get("check",[""])[0]=="populated" for c in rows):
        notes.append("Confirm a visible row before clearing. Empty results alone cannot show that a list was cleared.")
    if any(c.get("check",[""])[0]=="restoredOrder" for c in rows):
        notes.append("Compare the entire displayed list across a reload after at least three different submissions. Rows that read the same in reverse cannot establish their order.")
    return links, notes, list(dict.fromkeys(gaps))
