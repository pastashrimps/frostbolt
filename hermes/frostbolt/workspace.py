"""Project discovery and lazy, checked sources. No hooks, build tools or project imports."""
from __future__ import annotations
from collections import Counter
from collections.abc import Mapping
import codecs
import os
from pathlib import Path
import re
import stat
import subprocess
import unicodedata
from .kit import sha
from .source_probe import interpreter
from .store import require, Refused

# A per-object guard, never an aggregate project or worker response budget.
MAX_FILE=4*1024*1024
ASSET_LIMIT=64*1024*1024
TEXT=set("""txt md markdown mdx rst adoc csv tsv html htm xhtml svg xml css scss sass less styl
js jsx ts tsx mjs cjs mts cts vue svelte astro php py pyi pyw swift m mm go mod sum java cpp cxx cc hpp hh
rs rb json jsonc jsonl ndjson toml yaml yml ini cfg properties kt kts c h cs sql graphql gql sh zsh bash fish
lua dart scala pl pm r jl ex exs erl hrl fs fsx clj cljc cljs gradle cmake proto lock logspec qml wgsl
metal glsl frag vert hlsl shader manifest webmanifest pbxproj xcconfig xcscheme xcworkspacedata storyboard
xib plist entitlements strings xcstrings xcprivacy swiftinterface csproj sln fsproj resx config godot gd
tscn tres tex bib typ sol v hd thrift prisma ejs hbs jinja jinja2 mustache liquid handlebars feature
tf tfvars-example nim zig env-example ipynb dockerfile editorconfig diff patch asm s elm hx pas
lean coffee hx erl hs cabal elm erl gohtml erb haml pug text bat ps1 gradle xaml wxml mmd mermaid sha256 sha512 wxss""".split())
SPECIAL=set("lean-toolchain makefile dockerfile gemfile procfile license readme changelog notice authors rakefile justfile cmakelists.txt podfile".split())
ASSET=set("png jpg jpeg gif webp ico avif bmp tif tiff woff woff2 otf ttf mp3 wav ogg aac mp4 webm mov glb usdz".split())
DENY=set("""node_modules library applications system bin build builds dist vendor vendors credentials secrets keychain
private profiles tmp venv env target out cache coverage caches deriveddata pods carthage bower_components __pycache__
__macosx __pypackages__ intermediates logs packages-cache""".split())
SECRET=re.compile(r"(?i)(^|[/._ -])(secrets?|private|credentials?|tokens?|id_rsa|id_ed25519|id_ecdsa|passwd|passwords?|auth[_-]?keys?|api[_-]?keys?|access[_-]?keys?|keychain|keyfile|keystore|kubeconfig|local\.properties|service[_-]?account|google-services|googleservice-info|firebase-adminsdk|environment|\.?env)([/._ -]|$)")
SENSITIVE=re.compile(rb'-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:^|[ \t"\'=:])(?:sk-(?:proj-)?[a-zA-Z0-9_-]{24,}|gh[pousr]_[A-Za-z0-9]{32,}|AKIA[A-Z0-9]{16})')
def key(name):
    return unicodedata.normalize("NFC",name).casefold()

def clean_part(name):
    return (name and name[0] not in ".~-" and name.strip()==name and (name.casefold()=="bin" or name.casefold() not in DENY)
            and not any(c in name for c in "\\:\r\n\0") and name.isprintable()
            and not SECRET.search(name))

def recognized(name,data):
    p=Path(name)
    return bool(p.suffix or p.name.casefold() in SPECIAL or interpreter(data))

def legal(name,asset=False,*,existing=False):
    require(type(name) is str,"Supply an exact relative project filename.")
    p=Path(name)
    require(not p.is_absolute() and bool(p.parts) and str(p)==name and len(name)<=1600
            and all(clean_part(x) for x in p.parts) and not SECRET.search(name)
            and ((p.suffix[1:].casefold() in ASSET) if asset else
                 (p.suffix[1:].casefold() in TEXT or p.name.casefold() in SPECIAL or existing and not p.suffix)),
            "Use a relative project file. Hidden files, credentials, build products and unsupported types stay outside worker access.")
    return name

def unique(names):
    keys={key(n) for n in names}
    require(len(keys)==len(names),"Choose distinct paths. Case and Unicode aliases are ambiguous.")
    prefixes={}
    for n in names:
        for parent in Path(n).parents:
            label=str(parent)
            ident=key(label)
            require(ident not in keys,"A file and folder have conflicting names.")
            require(prefixes.setdefault(ident,label)==label,"Choose one spelling for each folder. Case and Unicode aliases are ambiguous.")

def identity(root):
    meta=root.stat()
    born=getattr(meta,"st_birthtime_ns",None)
    if born is None:born=round(getattr(meta,"st_birthtime",0)*1_000_000_000)
    return sha(("checkout-v1 "+str(meta.st_dev)+" "+str(meta.st_ino)+" "+str(born)).encode())

def exact_names(root,names):
    listings={}
    for name in names:
        folder=root
        for part in Path(name).parts:
            if folder not in listings:listings[folder]=set(os.listdir(folder))
            require(part in listings[folder],"A selected name does not match the actual file or folder spelling.")
            folder=folder/part
            require(not folder.is_symlink(),"A selected path is linked.")

def raw(root,name,*,asset=False,ignore=False):
    if not ignore:legal(name,asset,existing=True)
    path=root/name
    limit=1_048_576 if ignore else ASSET_LIMIT if asset else MAX_FILE
    require(path.resolve()==path and path.is_relative_to(root),"A project path is linked or outside the folder.")
    def stamp(st):
        return (st.st_dev,st.st_ino,st.st_mode,st.st_uid,st.st_nlink,st.st_size,st.st_mtime_ns,st.st_ctime_ns)
    try:
        st=path.lstat()
        require(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_uid==os.getuid(),
                "A project file is linked, special or has another owner.")
        require(st.st_size<=limit,"A source file exceeds 4 MiB or a media asset exceeds 64 MiB.")
        with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),"rb") as f:
            require(stamp(os.fstat(f.fileno()))==stamp(st),"An input changed before opening.")
            data=f.read(limit+1)
            require(len(data)==st.st_size and stamp(os.fstat(f.fileno()))==stamp(st)==stamp(path.lstat())
                    and path.resolve()==path,"An input changed while reading.")
        return data
    except OSError:
        raise Refused("A project file could not be read. Confirm the folder is accessible and unchanged.") from None

def text(root,name,digest=None):
    data=raw(root,name)
    require(recognized(name,data),"Unknown extensionless file. Choose a supported text file or an existing script with an interpreter header.")
    require(not digest or digest==sha(data),"A project file changed outside this handoff. Review the change and revise.")
    require(b"\0" not in data and not SENSITIVE.search(data),"A file appears binary or contains sensitive key material.")
    try:
        return data.decode("utf-8")
    except UnicodeError:
        raise Refused("A project file is not UTF-8.") from None

class Sources(Mapping):
    """Each access is verified against the frozen index. Never carry the whole tree in a prompt or DB row."""
    def __init__(self,root,stamps):
        self.root=Path(root)
        self.stamps=stamps
    def __len__(self):return len(self.stamps)
    def __iter__(self):return iter(self.stamps)
    def __getitem__(self,name):
        return text(self.root,name,self.stamps[name])

def fingerprint(root,names):
    return {n:sha(text(root,n).encode()) for n in names}

def assets(root,known):
    for name,digest in known.items():
        require(sha(raw(root,name,asset=True))==digest,"A media asset changed. Review the source folder again.")

def git_staged(root):
    if not os.path.lexists(root/".git"):return set()
    try:
        p=subprocess.run(["/usr/bin/git","-c","core.fsmonitor=false","-c","core.untrackedCache=false",
            "-C",str(root),"diff","--cached","--no-ext-diff","--no-textconv","--no-renames","--name-only","-z","--"],
            stdin=subprocess.DEVNULL,env={"PATH":"/usr/bin:/bin","GIT_CONFIG_NOSYSTEM":"1",
            "GIT_CONFIG_GLOBAL":"/dev/null","GIT_OPTIONAL_LOCKS":"0","GIT_TERMINAL_PROMPT":"0"},
            timeout=30,capture_output=True)
    except (OSError,subprocess.SubprocessError):
        raise Refused("Git staging could not be checked. Use a private copy.") from None
    require(p.returncode==0,"Cannot verify staged files. Use a private copy.")
    return {os.fsdecode(f) for f in p.stdout.split(b"\0") if f}

def git_ignored(root,candidates):
    if not candidates or not any(os.path.lexists(p/".git") for p in (root,*root.parents)):return set()
    # Query Git before reading file contents. Also covers .git/info/exclude, global
    # excludes and parent ignore rules when copying just a subfolder of a checkout.
    try:
        proc=subprocess.run(["/usr/bin/git","-c","core.fsmonitor=false","-c","core.untrackedCache=false",
                "-C",str(root),"check-ignore","--no-index","-z","--stdin"],
                input=b"".join(os.fsencode(n)+b"\0" for n in candidates),capture_output=True,timeout=30,
                env={"PATH":"/usr/bin:/bin","HOME":str(Path.home()),"GIT_CONFIG_NOSYSTEM":"1",
                     "GIT_OPTIONAL_LOCKS":"0","GIT_TERMINAL_PROMPT":"0"})
    except (OSError,subprocess.SubprocessError):
        raise Refused("Git ignore rules could not be checked. Review the folder or select exact files.") from None
    ignored={os.fsdecode(f) for f in proc.stdout.split(b"\0") if f}
    # Apple's git shim can fall back to /tmp in a restricted process before starting Git.
    errors=[line for line in proc.stderr.splitlines() if not (line.startswith(b"git: warning: confstr() failed") and
        line.endswith(b"couldn't get path of DARWIN_USER_TEMP_DIR; using /tmp instead"))]
    require(proc.returncode in (0,1) and not errors and ignored<=set(candidates),
            "Git ignore rules could not be verified. Review the folder or select exact files.")
    return ignored

def discover(root):
    names,media=[],{}
    excluded=Counter()
    candidates={}
    def walk(folder,rules):
        ignore=folder/".gitignore"
        if os.path.lexists(ignore):
            try:
                from pathspec import GitIgnoreSpec
                spec=GitIgnoreSpec.from_lines(raw(root,str(ignore.relative_to(root)),ignore=True).decode("utf-8-sig").splitlines())
                rules=rules+[(folder,spec)]
            except Exception:
                raise Refused("The project ignore rules cannot be read safely. Fix .gitignore or select exact files.") from None
        try:
            entries=sorted(folder.iterdir(),key=lambda p:key(p.name))
        except OSError:
            raise Refused("A project directory is unreadable. Check its access or select exact files.") from None
        for p in entries:
            if not clean_part(p.name):
                excluded["hidden, private or generated"]+=1
                continue
            meta=p.lstat()
            isdir=stat.S_ISDIR(meta.st_mode)
            if (meta.st_uid!=os.getuid() or p.resolve()!=p or (not isdir and
                    (not stat.S_ISREG(meta.st_mode) or meta.st_nlink!=1))):
                excluded["linked, special or different owner"]+=1
                continue
            ignored=False
            for base,spec in rules:
                match=spec.check_file(p.relative_to(base).as_posix()+("/" if isdir else "")).include
                if match is not None:ignored=match
            if ignored:
                excluded["ignored"]+=1
                continue
            if isdir:
                if os.path.lexists(p/".git"):
                    excluded["nested checkout"]+=1
                else:
                    walk(p,rules)
                continue
            name=p.relative_to(root).as_posix()
            asset=p.suffix[1:].casefold() in ASSET
            try:legal(name,asset,existing=True)
            except Refused:
                excluded["unsupported or protected"]+=1
                continue
            if meta.st_size>(ASSET_LIMIT if asset else MAX_FILE):
                excluded["oversized"]+=1
                continue
            candidates[name]=asset
    walk(root,[])
    ignored=git_ignored(root,candidates)
    for name,asset in candidates.items():
        if name in ignored:
            excluded["ignored"]+=1
            continue
        if asset:
            media[name]=sha(raw(root,name,asset=True))
        else:
            data=raw(root,name)
            if not recognized(name,data):
                excluded["unsupported or protected"]+=1
                continue
            if b"\0" in data or SENSITIVE.search(data):
                excluded["binary or sensitive"]+=1
                continue
            try:data.decode("utf-8")
            except UnicodeError:
                excluded["not UTF-8"]+=1
                continue
            names.append(name)
    unique([*names,*media])
    return names,media,dict(excluded)
