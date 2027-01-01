"""Fixed, non-executing source checks. Standard output is a frozen external observation."""
import ast
import json
from html.parser import HTMLParser
from pathlib import Path
import sys

class Markup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags=[]
        self.labels=[]
        self.page_css=False
        self.page_js=False
        self.body=False
        self.title=False
        self.title_text=[]
        self.hidden=0
    def handle_starttag(self,tag,attrs):
        self.tags.append(tag)
        if tag in ("script","style","noscript"):
            self.hidden+=1
        fields=dict(attrs)
        if tag=="body":self.body=True
        if tag=="title":self.title=True
        if self.body and not self.hidden and not self.title:
            self.labels.extend(fields.get(key) or "" for key in ("aria-label","placeholder","alt","value"))
        if tag=="link" and "stylesheet" in (fields.get("rel") or "").lower().split():
            self.page_css|=(fields.get("href") or "").removeprefix("./")=="styles.css"
        if tag=="script":
            self.page_js|=(fields.get("src") or "").removeprefix("./")=="app.js"
    def handle_endtag(self,tag):
        if tag=="body":self.body=False
        if tag=="title":self.title=False
        if tag in ("script","style","noscript"):
            self.hidden=max(0,self.hidden-1)
    def handle_data(self,data):
        if self.title and not self.hidden:
            self.title_text.append(data)
        elif self.body and not self.hidden:
            self.labels.append(data)

def unique(pairs):
    data=dict(pairs)
    if len(pairs)!=len(data):
        raise ValueError("Duplicate keys")
    return data

def check(spec,parts):
    outstanding=dict.fromkeys(spec["markers"])
    focus=set(spec.get("focus",spec["files"]))
    for name,code in zip(spec["files"],parts,strict=True):
        suffix=Path(name).suffix.lower()
        if not code.strip() and (not spec.get("existing") or name in spec.get("new",()) or
                suffix in (".json",".html",".htm")):
            return "Empty file · "+name
        if suffix in (".htm",".html"):
            doc=Markup()
            doc.feed(code)
            doc.close()
            partial=spec.get("fragments") and not {"html","body","head"}.intersection(doc.tags)
            if partial:
                # No fabricated requirement for a full <html> container around a template.
                doc=Markup()
                doc.feed("<body>"+code+"</body>")
                doc.close()
            elif not {"html","title","body"}.issubset(doc.tags) or not " ".join(doc.title_text).strip() or not " ".join(doc.labels).strip():
                return "Expected an HTML document with title, body and text · "+name
            if spec.get("site") and not (doc.page_css and doc.page_js):
                return "The page must link app.js and styles.css"
            value=" ".join(doc.labels)
        elif suffix in (".py",".pyw",".pyi"):
            tree=ast.parse(code.removeprefix("\ufeff"))
            if not tree.body and not spec.get("existing"):
                return "Expected Python statements · "+name
            compile(tree,"<candidate>","exec",dont_inherit=True)
            value=ast.unparse(tree)
        elif suffix==".json":
            obj=json.loads(code.removeprefix("\ufeff"),object_pairs_hook=unique)
            value=json.dumps(obj,ensure_ascii=False,sort_keys=True,allow_nan=False)
        elif suffix==".toml":
            import tomllib
            tomllib.loads(code.removeprefix("\ufeff"))
            value=code
        else:
            value=code
        if outstanding and name in focus:
            normalized=" ".join(value.casefold().split())
            for phrase in list(outstanding):
                if " ".join(phrase.casefold().split()) in normalized:
                    if not spec.get("each"):del outstanding[phrase]
                elif spec.get("each"):
                    return "Missing reviewed text in "+name+" · "+phrase
    return ("Missing reviewed text · "+next(iter(outstanding))) if outstanding and not spec.get("each") else "PASS"

def result(spec,parts):
    try:
        return check(spec,parts)
    except (ValueError,SyntaxError,TypeError,RecursionError,OverflowError,UnicodeError) as e:
        return "Invalid "+type(e).__name__+(" on line "+str(e.lineno) if getattr(e,"lineno",None) else "")

if __name__=="__main__":
    if sys.argv[1]=="--manifest":
        # Every entry is listed in the coordinator's loaded array and checked against
        # source. Pass one path to avoid the OS argument-size ceiling on large trees.
        import hashlib
        manifest=Path(sys.argv[2]).read_bytes()
        if hashlib.sha256(manifest).hexdigest()!=sys.argv[3]:sys.exit(2)
        spec=json.loads(manifest)
        entry=Path(sys.argv[4])
        def captures():
            for i in range(len(spec["files"])):
                path=entry if i==0 else entry.parent/("dependency-"+str(i-1))
                yield path.read_bytes().decode("utf-8")
        print(result(spec,captures()))
    else:
        print(result(json.loads(sys.argv[1]),[Path(arg).read_text(encoding="utf-8") for arg in sys.argv[2:]]))
