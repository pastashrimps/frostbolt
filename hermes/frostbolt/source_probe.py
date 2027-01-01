"""Independent, read-only source probes using Frostbolt 0.6's finite Iceblock engine.

No command, driver, test or code from the selected checkout is executed. No
profile, approval, or registry receipt is created. The verdict applies only to
the named source properties. Keep runtime feature evidence separate.
"""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
from html import escape
from html.parser import HTMLParser
import importlib.machinery
import importlib.util
import json
import math
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import stat
import subprocess
import sys
import tomllib
from urllib.parse import unquote, urlsplit
import warnings

HERE = Path(__file__).resolve()
# Identical to the 0.6.0 SOURCE.sha256 entries. Only these trusted modules load.
PINS = {
    "__init__": "1bb178be02408bc0888bcc8f264d8d96e0e1fa18a4551efe4ef15a54f0ec89fc",
    "evidence": "5e33c08cf5a4d2a44283361ce84916794ea4753f3069146cdec29a917d14e154",
    "registry": "add97bec92c1a946e95bb742fadf9528420ecc962d1a6889e2cd73ee6b1f575a",
    "gate": "07aaf61a9356a9cd5bfaff50b523adda0990627b455fd0fe8f40ce5758c3d9c9",
}
CHANNEL = "source"
EXCLUSIONS = [
    "Only the listed source properties were inspected. No project code or application was run.",
    "No runtime, browser interaction, rendering, accessibility, or business behavior was verified.",
    "This source assessment cannot approve an Iceblock feature, authorize a repair, or release a project.",
]
MAX_EACH = 4 * 1024**2
HEX = re.compile("[0-9a-f]{64}")
ENV = {"PATH": "/usr/bin:/bin", "LANG": "en_US.UTF-8", "LC_ALL": "en_US.UTF-8"}

class Problem(Exception):
    pass

def need(ok, message):
    if not ok:
        raise Problem(message)

def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()

def digest(value):
    return sha256(encode(value)).hexdigest()

def short(text, n=130):
    return "".join(x if x.isprintable() else " " for x in str(text))[:n]

def fold(text):
    return " ".join(text.casefold().split())

def gap(reason, outcome="INCONCLUSIVE"):
    return {"channel":CHANNEL, "outcome":outcome, "complete":False, "controls":"UNTESTED",
            "coverage":{"required":0, "observed":0, "replays":0}, "probes":[], "witnesses":[],
            "exclusions":list(EXCLUSIONS), "claim_sha256":None, "artifacts":{}, "reason":short(reason, 280)}

def identity(st):
    return (st.st_dev,st.st_ino,st.st_size,st.st_ctime_ns,st.st_mtime_ns,st.st_mode)

def checked_bytes(path, expected, name, *, maximum=MAX_EACH):
    # Reject non-regular files, links, hard links and path replacement.
    prefix = "Cannot verify " + short(name)
    need(path.is_absolute() and path.resolve(strict=True)==path, prefix+" (linked path).")
    before = path.lstat()
    need(stat.S_ISREG(before.st_mode) and before.st_nlink==1 and before.st_uid==os.getuid()
         and before.st_size<=maximum, prefix+" (unsupported ownership, file type or size).")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        need(identity(before)==identity(os.fstat(f.fileno())), prefix+" (changed before reading).")
        data = f.read(maximum+1)
        need(identity(before)==identity(os.fstat(f.fileno())), prefix+" (changed while reading).")
    need(identity(before)==identity(path.lstat()) and len(data)==before.st_size, prefix+" (file changed).")
    actual = sha256(data).hexdigest()
    need(expected is None or expected==actual, prefix+" (bytes differ from the reviewed snapshot).")
    return data, identity(before), actual

def load_engine(kit):
    # In a separate interpreter, compile only verified release sources. Ignore
    # unrelated packages, cached bytecode, editable project paths and drivers.
    class Verified(importlib.machinery.SourceFileLoader):
        def get_code(self, fullname):
            return self.source_to_code(self.content, self.path)
    for part,pin in PINS.items():
        name = "engine" if part=="__init__" else "engine."+part
        path = kit/"iceblock/engine"/(part+".py")
        data,_,_ = checked_bytes(path,pin,"Iceblock "+part)
        loader = Verified(name, str(path))
        loader.content = data
        spec = importlib.util.spec_from_file_location(name,path,loader=loader)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        loader.exec_module(module)
    return sys.modules["engine.evidence"],sys.modules["engine.gate"]

def valid_name(name):
    need(isinstance(name,str) and name.isprintable() and 0<len(name)<=1600
         and "\\" not in name and all(c not in ("", ".", "..") and not c.startswith(".")
         for c in name.split("/")), "Use canonical, relative source paths without hidden files.")
    return name

TOOLS={
    "esbuild":"10b6243df618d374bb2d5c9cfbe7052e1405f6aa4e53a6164f11a91b9f2e1384",
    "swift":"0cecabe736faa93e71043e52204cdf1fe59e7f714c2a469ff1da373a251efc21",
}
LOADERS={"js":"js","mjs":"js","cjs":"js","jsx":"jsx","ts":"ts","mts":"ts","cts":"ts","tsx":"tsx","css":"css"}
def interpreter(data):
    """Recognize a source header as data. Never invoke a project-specified interpreter."""
    line=data[:512].partition(b"\n")[0].strip()
    match=re.fullmatch(rb"#![ \t]*(?:/[\w.+-]+)*/(?:env[ \t]+(?:-S[ \t]+)?)?(python(?:[0-9]+(?:\.[0-9]+)?)?|node|sh|bash|dash|zsh|fish|ruby|perl|php|lua|swift)(?:[ \t]+.*)?",line)
    if not match:return None
    language=match[1]
    if language.startswith(b"python"):return "py"
    return {b"node":"js",b"swift":"swift"}.get(language,"text")

def available(names,overrides=None):
    """Only the individually pinned compilers, in syntax-only modes with stdin."""
    import hashlib
    types={filetype(n) for n in names}|set((overrides or {}).values())
    paths={}
    if types & (set(LOADERS.values())|{"html"}):
        for parent in Path(sys.executable).parents:
            if parent.name==".hermes":
                paths["esbuild"]=parent/"hermes-agent/apps/desktop/node_modules/esbuild/bin/esbuild"
                break
    if "swift" in types:
        paths["swift"]=Path("/Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/bin/swift-frontend")
    out={}
    for key,path in paths.items():
        try:
            p=path.resolve(strict=True)
            if not p.is_file() or not os.access(p,os.X_OK):continue
            with p.open("rb") as f:
                if hashlib.file_digest(f,"sha256").hexdigest()==TOOLS[key]:
                    out[key]=[str(p),list(identity(p.stat()))]
        except OSError:pass
    return out

def syntax(req,kind,code):
    tool="swift" if kind=="swift" else "esbuild"
    location,stamp=req["parsers"][tool]
    p=Path(location)
    need(p.resolve(strict=True)==p and list(identity(p.stat()))==stamp,"The reviewed syntax parser changed.")
    if kind=="swift":args=["-parse","-"]
    else:
        need(kind in LOADERS.values(),"Unrecognized source parser.")
        args=["--loader="+kind,"--log-level=error","--log-limit=1","--log-override:css-syntax-error=error"]
    result=subprocess.run([location,*args],input=code.encode(),stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,
        cwd="/",env=ENV,timeout=12,check=False)
    need(list(identity(p.stat()))==stamp,"The syntax parser changed while checking.")
    if result.returncode:
        issue=re.search(rb"<stdin>:(\d+):(\d+)",result.stderr)
        need(result.returncode==1 and issue is not None,"The syntax parser did not produce a source finding.")
        return "syntax error at "+issue[1].decode()+":"+issue[2].decode()

def filetype(name):
    suffix=PurePosixPath(name).suffix[1:].casefold()
    if suffix in LOADERS:return LOADERS[suffix]
    return {"py":"py","pyw":"py","pyi":"py","json":"json","toml":"toml","swift":"swift",
            "html":"html","htm":"html","jsonl":"jsonl","ndjson":"jsonl","xml":"xml","plist":"plist",
            "xcscheme":"xml","xib":"xml","storyboard":"xml","svg":"xml"}.get(suffix,"text")

def checked_request(req):
    root,ref = Path(req["root"]),Path(req["reference"])
    need(root.is_absolute() and root.resolve(strict=True)==root and root.is_dir()
         and root!=Path("/") and root.stat().st_uid==os.getuid(), "Select the unlinked, owned project root.")
    need(not ref.is_relative_to(root), "Use an independent, frozen plan or procedure outside the checkout.")
    names = req["files"]
    need(names and len(set(names))==len(names)
         and set(names)==set(req["digests"]), "The reviewed file list and digest manifest disagree.")
    for name in names:
        valid_name(name)
        need(HEX.fullmatch(req["digests"][name]), "Missing reviewed file digest.")
    need(set(req.get("focus",[]))<=set(names),"Marker paths exceed the reviewed files.")
    need(len(req["markers"])<=32 and all(type(s) is str and 0<len(fold(s))<=120 and len(s)<=256
          for s in req["markers"]), "Expected a short list of reviewed source markers.")
    data,_,refhash = checked_bytes(ref, req.get("reference_sha256"), "review reference")
    need(data.strip(), "The independent review reference was empty.")
    req["reference_sha256"] = refhash
    return root,ref

def parse_json(text):
    def obj(pairs):
        result = dict(pairs)
        if len(result)!=len(pairs):
            raise ValueError("duplicate key")
        return result
    def number(v):
        x = float(v)
        if not math.isfinite(x):
            raise ValueError("nonfinite value")
        return x
    return json.loads(text,object_pairs_hook=obj,parse_float=number,parse_constant=number)

def pointer_value(value, pointer):
    """Use identical object-key and array-index semantics in planning and replay."""
    for part in pointer.split("/")[1:]:
        key = part.replace("~1", "/").replace("~0", "~")
        if type(value) is list and re.fullmatch("0|[1-9][0-9]{0,6}", key):
            value = value[int(key)]
        elif type(value) is dict:
            value = value[key]
        else:
            raise KeyError
    return value

class Page(HTMLParser):
    HIDDEN = {"head","script","style","template","noscript","title"}
    VOID = {"br","hr","img","input","link","meta","source","area","base","col","embed","param","track","wbr"}
    def __init__(self):
        super().__init__()
        self.closed = self.document = self.body = self.title = self.has_body = False
        self.stack, self.words, self.in_body, self.titles, self.links = [],[],[],[],[]
        self.css = self.js = self.has_base = False
        self.inline=[]
        self.language=None
    def handle_decl(self, decl):
        if decl.casefold().startswith("doctype html"):
            self.document = True
    def handle_starttag(self, tag, attrs):
        d = {k:(v or "").strip() for k,v in attrs}
        if tag=="html":
            self.document=True
        if tag=="title":
            self.title=True
        if tag=="body":
            self.body=self.has_body=True
            self.stack = [x for x in self.stack if x != "head"]
        if tag=="base" and "href" in d:
            self.has_base=True
        if tag=="style" and d.get("type","").lower() in ("","text/css"):
            self.language="css"
        if tag=="script":
            if not d.get("src") and d.get("type","").lower() in ("","text/javascript","application/javascript","module"):
                self.language="js"
            self.js |= d.get("src","").removeprefix("./")=="app.js"
        if tag=="link" and "stylesheet" in d.get("rel","").casefold().split():
            self.css |= d.get("href","").removeprefix("./")=="styles.css"
        for key in ("href","src"):
            if d.get(key) and tag in {"a","link","img","script","source","video","audio","iframe"}:
                self.links.append(d[key])
        hidden = tag in self.HIDDEN or "hidden" in d or d.get("aria-hidden","").lower()=="true" or (
            tag=="input" and d.get("type","").lower()=="hidden")
        if hidden and tag not in self.VOID:
            self.stack.append(tag)
        if not hidden and not self.stack:
            for key in ("aria-label","placeholder","alt"):
                if d.get(key):
                    self.add(d[key])
            if tag=="input" and d.get("type","").casefold() in {"button","submit","reset"} and d.get("value"):
                self.add(d["value"])
    def handle_endtag(self,tag):
        if tag in ("script","style"):self.language=None
        if tag=="html": self.closed=True
        if tag=="title": self.title=False
        if tag=="body": self.body=False
        if self.stack and self.stack[-1]==tag:
            self.stack.pop()
    def add(self,text):
        self.words.append(text)
        if self.body:
            self.in_body.append(text)
    def handle_data(self,text):
        if self.language and text.strip():
            self.inline.append((self.language,text))
        if self.title:
            self.titles.append(text)
        if not self.stack:
            self.add(text)
    def text(self):
        return " ".join(self.in_body if self.has_body else self.words)

def local_link(origin,url):
    # Interpret only static relative file references. Routes, templates and
    # external origins are excluded. This function never opens a link.
    if any(t in url for t in ("$","{","}","<",">","\\","[","]","%2f","%2F")):
        return None
    try:
        parts=urlsplit(url)
        name=unquote(parts.path,errors="strict")
    except (UnicodeError,ValueError):
        return None
    if (parts.scheme or parts.netloc or not name or name.startswith(("/","#"))
        or not PurePosixPath(name).suffix or not name.isprintable()):
        return None
    path = posixpath.normpath(posixpath.join(posixpath.dirname(origin),name))
    return None if path.startswith(("../","/")) or path==".." else path


def probes_for(req):
    types = Counter(req.get("scripts",{}).get(n,filetype(n)) for n in req["files"])
    probes = []
    for kind,title in (
            ("py","Python files compile in memory, including empty modules"),
            ("json","JSON parses with unique keys and finite numbers"),
            ("toml","TOML parses"),
            ("jsonl","Each nonblank line contains strict JSON"),
            ("xml","XML documents are well formed"),
            ("plist","Property lists parse as data"),
            ("html","HTML parses and standalone documents have a title and body text")):
        if types[kind]:
            probes.append((kind,title))
    for kind,label in (("swift","Swift"),("js","JavaScript"),("jsx","JSX"),("ts","TypeScript"),("tsx","TSX"),("css","CSS")):
        if types[kind] and ("swift" if kind=="swift" else "esbuild") in req["parsers"]:
            probes.append((kind,label+" syntax parses without executing code"))
    if types["html"] and "esbuild" in req["parsers"]:
        probes.append(("inline","Inline HTML scripts and styles parse when present"))
    if req["site"]:
        probes.append(("site","index.html links the supplied stylesheet and script"))
    if types["html"] and req["closed_world"]:
        probes.append(("links","Static relative HTML file targets are present in the complete inventory"))
    for i,marker in enumerate(req["markers"]):
        probes.append(("text-"+str(i+1),("Each target contains · " if req.get("each") else "Required text · ")+short(marker)))
    return probes

def fixture(kind, faulty, req):
    if kind.startswith("text-"):
        word = req["markers"][int(kind.split("-")[1])-1]
        escaped = escape(word)
        return {"label.html": (
            "<html><head><title>Page</title></head><body><script>"+escaped+"</script></body></html>"
            if faulty else '<button aria-label="'+escaped+'"></button>')}
    if kind=="inline":
        return {"page.html":"<script>let a = "+(";" if faulty else "1;")+"</script>"}
    if kind in ("js","ts","jsx","tsx","swift"):
        return {"sample."+kind:"var x = (" if faulty else "var x = 4"}
    if kind=="css":return {"style.css":"a {" if faulty else "a {color:red}"}
    if kind=="xml":return {"page.xml":"<g>" if faulty else "<g/>"}
    if kind=="plist":return {"file.plist":"<bad>" if faulty else '<?xml version="1.0"?><plist version="1.0"><true/></plist>'}
    if kind=="jsonl":return {"list.jsonl":'{"ok":true}\n'+("{" if faulty else "{}")}
    if kind=="py":
        return {"module.py":"def x(" if faulty else "def x():\n    return 3\n"}
    if kind=="json":
        return {"data.json":'{"a":1,"a":2}' if faulty else '{"a":true,"b":[1]}'}
    if kind=="toml":
        return {"project.toml":"enabled = [" if faulty else "enabled = true"}
    if kind=="html":
        return {"page.html":"<html><title>Title</title><body>"+('<span hidden>Only hidden</span>' if faulty else "Summary")+"</body></html>"}
    if kind=="site":
        return {"index.html":'<link rel="stylesheet" href="styles.css">'+("" if faulty else '<script src="app.js"></script>'),
                "styles.css":"body{}","app.js":"// example"}
    if kind=="links":
        return {"index.html":'<a href="absent.html">Read</a>' if faulty else '<a href="./page.html?a=1#title">Read</a>',
                "page.html":"<p>Sample</p>"}
    raise Problem("Unknown control.")

def parsed_parts(req,queries,names,parts):
    """Keep file reads, version checks and reporting in order. Only parsing may overlap."""
    scripts=req.get("scripts",{})
    external=set(queries)&(set(LOADERS.values())|{"swift"})
    def parse(pair):
        path,text=pair
        kind=scripts.get(path,filetype(path))
        issue=syntax(req,kind,text) if kind in external else None
        return path,text,kind,issue
    if (not external or len(names)<16 or sys.version_info[:2]<(3,14)
            or sum(scripts.get(n,filetype(n)) in external for n in names)<16):
        yield from map(parse,parts)
        return
    # The managed Hermes Python supports a bounded map. A large tree must not
    # turn into a queue of all the file contents or all the parser processes.
    from concurrent.futures import ThreadPoolExecutor
    width=2 if "swift" in external else 4
    with ThreadPoolExecutor(max_workers=width) as pool:
        yield from pool.map(parse,parts,buffersize=width)

def inspect_parts(req,queries,names,parts):
    errors = {k:[] for k in queries}
    counts = Counter()
    shapes = Counter()
    total_errors = Counter()
    pending = {k:fold(req["markers"][int(k[5:])-1]) for k in queries if k.startswith("text-")}
    focus=set(req.get("focus") or names)
    site_seen = False
    out_of_scope = []
    def fail(key,detail):
        if key in errors:
            total_errors[key]+=1
            if len(errors[key])<4:
                errors[key].append(short(detail,190))
    for path,text,kind,issue in parsed_parts(req,queries,names,parts):
        visible = text
        counts[kind]+=1
        try:
            if kind in ("py","toml","json","jsonl"):text=text.removeprefix("\ufeff")
            if kind in ("swift","js","ts","jsx","tsx","css"):
                if issue:fail(kind,path+" · "+issue)
                elif kind not in queries:counts["unparsed"]+=1
            elif kind=="xml":
                from xml.etree import ElementTree
                try:ElementTree.fromstring(text)
                except ElementTree.ParseError as exc:fail(kind,path+" · XML error on line "+str(exc.position[0]))
            elif kind=="plist":
                import plistlib
                from xml.parsers.expat import ExpatError
                try:plistlib.loads(text.encode())
                except (ValueError,TypeError,ExpatError,plistlib.InvalidFileException):fail(kind,path+" · invalid plist")
            elif kind=="jsonl":
                for line in text.splitlines():
                    if line.strip():parse_json(line)
            elif kind=="py":
                compile(text,path,"exec",dont_inherit=True,optimize=0)
                if pending:
                    import ast
                    visible=ast.unparse(ast.parse(text))
            elif kind=="json":
                obj=parse_json(text)
                shapes[{dict:"object",list:"array",str:"string",bool:"boolean",
                        type(None):"null",int:"number",float:"number"}[type(obj)]]+=1
                if pending:
                    visible = json.dumps(obj,ensure_ascii=False,allow_nan=False)
            elif kind=="toml":
                tomllib.loads(text)
            elif kind=="html":
                doc=Page()
                doc.feed(text)
                doc.close()
                visible=doc.text()
                if "inline" in queries:
                    for loader,body in doc.inline:
                        counts["inline_"+loader]+=1
                        error=syntax(req,loader,body)
                        if error:fail("inline",path+" · inline "+loader+" · "+error)
                standalone = doc.document and (doc.closed or doc.has_body and req["site"])
                counts["documents" if standalone else "fragments"]+=1
                if standalone and (not doc.has_body or not fold(visible) or not fold(" ".join(doc.titles))):
                    fail("html",path+" requires explicit title and body text for this source check")
                if path=="index.html":
                    site_seen=True
                    if not (doc.css and doc.js and {"app.js","styles.css"} <= names):
                        fail("site","index.html requires a stylesheet link to styles.css and script src app.js")
                for url in doc.links:
                    target=None if doc.has_base else local_link(path,url)
                    if target is None:
                        counts["excluded_links"]+=1
                    elif target in names:
                        counts["resolved_links"]+=1
                    elif "links" in queries:
                        fail("links",path+" is missing selected target "+target)
                    else:
                        counts["unresolved_links"]+=1
                        if len(out_of_scope)<3:
                            out_of_scope.append(short(path+" → "+target))
        except (ValueError,TypeError,SyntaxError,OverflowError) as ex:
            line=getattr(ex,"lineno",None)
            fail(kind,path+(" line "+str(line) if line else "")+" · "+type(ex).__name__)
            visible=""
        if pending and path in focus and (req.get("each") or not req["site"] or kind=="html"):
            normalized = fold(visible)
            if req.get("each"):
                for k,v in pending.items():
                    if v not in normalized:fail(k,path+" · missing approved text "+v)
            else:pending={k:v for k,v in pending.items() if v not in normalized}
    if not site_seen:
        fail("site","No index.html in the site manifest")
    for key in ([] if req.get("each") else pending):
        fail(key,"Required text absent · "+short(req["markers"][int(key[5:])-1]))
    return {"ok":{k: not errors[k] for k in queries}, "errors":errors, "error_counts":dict(total_errors),
            "seen":dict(counts), "json_roots":dict(shapes), "outside":out_of_scope}

def subject_parts(req,snapshots):
    root=Path(req["root"])
    for name in req["files"]:
        path=root/name
        data,stamp,_=checked_bytes(path,req["digests"][name],name)
        need(b"\x00" not in data, "Unsupported binary content in "+short(name))
        snapshots.append(stamp)
        yield name,data.decode("utf-8")

def evaluate(payload):
    req,which,request=payload["config"],payload["specimen"],payload["request"]
    need(req.get("parsers")==available(req["files"],req.get("scripts")),"A selected parser changed during verification.")
    queries=[q["id"] for q in request["probes"]]
    if which=="subject":
        stamps=[]
        row=inspect_parts(req,queries,set(req["files"]),subject_parts(req,stamps))
        row["stamp"]=digest(stamps)
    else:
        need(which in ("good","faulty"), "Unexpected source control.")
        row={"ok":{}}
        for kind in queries:
            files=fixture(kind,which=="faulty",req)
            result=inspect_parts(req,[kind],set(files),files.items())
            row["ok"][kind]=result["ok"][kind]
    reply={"run":request["run"], "observations":[{"id":k,"value":row["ok"][k]} for k in queries]}
    return {"reply":reply,"summary":row}

def child(mode,req,timeout):
    result=subprocess.run([sys.executable,"-IBS",str(HERE),mode],input=encode(req),
        cwd="/",env=ENV,capture_output=True,timeout=timeout)
    need(result.returncode==0, "The isolated source check stopped unexpectedly.")
    data=json.loads(result.stdout)
    if data.get("error"):
        raise Problem(data["error"])
    return data

def assess(req):
    root,reference=checked_request(req)
    ev,gate=load_engine(Path(req["kit"]))
    req["scripts"]={}
    for n in req["files"]:
        if not PurePosixPath(n).suffix:
            data,_,_=checked_bytes(root/n,req["digests"][n],n)
            lang=interpreter(data)
            if lang:req["scripts"][n]=lang
    req["parsers"]=available(req["files"],req["scripts"])
    probes = probes_for(req)
    if not probes:
        return gap("No supported structural checks or approved markers for these file types.","UNTESTED")
    plan_sha=req["reference_sha256"]
    manifest=digest(req["digests"])
    # The logical source is the complete digest-addressed manifest. This keeps
    # each finite probe meaningful even above 100 files. The reader verifies
    # every selected file on both subject runs, with no sampling.
    claim=ev.Claim(dict(format="riptide-claim/1", feature="reviewed-source", version=1,
        behavior="Check only the explicitly listed source properties of this snapshot.",
        requirement=dict(id="source-contract",text="Every listed property must be satisfied.",
            authority="Frozen source-check reference",references=["reference-"+plan_sha]),
        domain=dict(input="object",output="boolean",limits="Static checks on the selected files only."),
        examples=[dict(id=k,input={"property":k,"rule":label},expected=True) for k,label in probes],
        faults={k:False for k,_ in probes}, sources=["manifest-"+manifest],
        exclusions=EXCLUSIONS, standards=[]))
    from types import SimpleNamespace
    snap=SimpleNamespace(claim=claim)
    attempts={}
    subjects=[]
    def runner(_snap,which,request,_folder):
        params = req if which=="subject" else {k:req[k] for k in ("markers","site","closed_world","parsers","each")}
        if which!="subject":
            params["files"]=["sample."+("js" if key=="esbuild" else "swift") for key in req["parsers"]]
        result=child("evaluate",{"config":params,"specimen":which,"request":request},req["timeout"])
        if which=="subject":
            subjects.append(result["summary"])
        return result["reply"],{"exit":0}
    def replay(which):
        attempts[which]={}
        return gate.replay(snap,which,runner,attempts[which])
    controls=gate.calibrate(claim,replay("good"),replay("faulty"))
    test=replay("subject")
    need(len(subjects)==2 and subjects[0]==subjects[1], "Source identity or observations changed between replays.")
    checked_bytes(reference,plan_sha,"review reference")
    subject=subjects[0]
    # Recheck identities after the second extraction before reporting.
    stamps=[identity((root/name).lstat()) for name in req["files"]]
    need(digest(stamps)==subject["stamp"],"A reviewed file changed before the source result was sealed.")
    witnesses=[]
    for item in test["witnesses"]:
        key=item["id"]
        witnesses.append(dict(item,details=subject["errors"][key],count=subject["error_counts"][key]))
    exclusions=EXCLUSIONS.copy()
    if subject["seen"].get("html"):
        exclusions.append("HTML checks use static document text and labels. CSS visibility and dynamic content are outside scope.")
    if subject["seen"].get("unresolved_links"):
        exclusions.append("Some static targets were outside the manifest. No judgment about those links was made.")
    if subject["seen"].get("fragments"):
        exclusions.append("HTML fragments are parsed for labels without imposing a full-document structure.")
    if subject["seen"].get("unparsed"):
        exclusions.append("A pinned syntax parser was unavailable. Some sources received text checks only.")
    if req["parsers"]:
        exclusions.append("Syntax parsing does not exercise imports, types, compilation, tests or application logic.")
    if subject["seen"].get("text"):
        exclusions.append("No syntax checks on other file types. Multi-file site text markers are checked against HTML only.")
    return dict(channel=CHANNEL,outcome=test["outcome"],complete=True,controls=controls["outcome"],
        coverage=dict(observed=test["observed"],required=test["obligations"],replays=2,files=len(req["files"]),
                      types=subject["seen"],json_roots=subject["json_roots"],outside=subject["outside"]),
        probes=[dict(id=k,label=label,expected=True,observed=subject["ok"][k],
                     result="pass" if subject["ok"][k] else "fail") for k,label in probes],
        witnesses=witnesses, exclusions=exclusions,claim_sha256=ev.digest(claim.data),
        artifacts=dict(count=len(req["files"]),sha256=manifest,reference_sha256=plan_sha,parsers={k:TOOLS[k] for k in req["parsers"]}),
        attempts={k:[dict(id=x["id"],probe_sha256=x["input_sha256"],result_sha256=digest(x["values"]))
                         for x in v["attempts"]] for k,v in attempts.items()},
        reason=("All listed source probes agreed on both independent reads." if not witnesses
                else "The same source discrepancy appeared on both reads."))

def run(kit,root,files,markers,digests,reference,*,site=False,timeout=35,reference_sha256=None,closed_world=False,focus=None,each=False):
    """Review the provided snapshot. The caller keeps the returned record with the current job.

    kit contains iceblock/. reference is the frozen external plan or procedure.
    Provide reference_sha256 when the upstream verifier has a reviewed digest.
    Enable closed_world only when all referenced assets are in the inventory.
    """
    try:
        req=dict(kit=str(kit),root=str(root),files=list(files),markers=list(markers),digests=dict(digests),
            reference=str(reference),site=bool(site),reference_sha256=reference_sha256,focus=list(focus or []),each=bool(each),
            closed_world=bool(closed_world),timeout=float(timeout))
        return child("assess",req,timeout)
    except Problem as exc:
        return gap(exc)
    except (OSError,ValueError,TypeError,subprocess.SubprocessError) as exc:
        return gap("Source checks unavailable ("+type(exc).__name__+").")

if __name__=="__main__":
    warnings.simplefilter("ignore")
    try:
        obj=json.loads(sys.stdin.buffer.read())
        answer=(evaluate if sys.argv[1]=="evaluate" else assess)(obj)
        raw=encode(answer)
    except Problem as exc:
        raw=encode({"error":short(exc,280)})
    except Exception as exc:
        raw=encode({"error":"Could not verify the source evidence ("+type(exc).__name__+")."})
    sys.stdout.buffer.write(raw)
