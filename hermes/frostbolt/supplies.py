"""Dependency data only. No package manager, shell, setup.py, build backend or install hooks."""
from __future__ import annotations
import base64
import csv
import email.parser
import hashlib
import http.client
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import ssl
import tarfile
import time
import tomllib
from urllib.parse import urlsplit
import zipfile
from . import proof_tools
from .kit import sha
from .store import Refused, require, encode, directory, checkfile

BUILTINS={"pytest":"9.1.1","packaging":"26.4","pluggy":"1.7.0","iniconfig":"2.3.1","pygments":"2.21.1",
          "hypothesis":"6.177.1","sortedcontainers":"2.4.0","z3-solver":"5.4.1"}
CACHE=proof_tools.ACCOUNT/".cache/uv"
NODE_CACHE=proof_tools.ACCOUNT/".npm/_cacache/content-v2/sha512"
MAX_BYTES=96*1024**2
ERROR="A dependency could not be verified. No install hooks or project tests were run."
NAME=r"[A-Za-z0-9][A-Za-z0-9_.-]{0,98}"
VERSION=r"[0-9][A-Za-z0-9_.+!-]{0,58}"

def plain(name):
    p=PurePosixPath(name)
    require(not p.is_absolute() and p.parts and str(p)==name and ".." not in p.parts and
        "\\" not in name and name.isprintable() and len(name)<980 and ":" not in name,ERROR)
    return p

def cached_wheel(row, dest=None):
    """Recheck every installed byte against RECORD. Only ordinary pure Python packages."""
    name,version,tag=row["name"],row["version"],row["tag"]
    require(re.fullmatch(NAME,name) and re.fullmatch(VERSION,version)
            and tag in ("py3-none-any","py2.py3-none-any"),ERROR)
    folder=CACHE/"wheels-v7/pypi"/name/(version+"-"+tag)
    root=folder.resolve(strict=True)
    require(root.parent==CACHE/"archive-v0" and root.stat().st_uid==os.getuid(),ERROR)
    meta=root/(name.replace("-","_")+"-"+version+".dist-info")
    record=meta/"RECORD"
    require(record.resolve()==record and record.stat().st_size<2_000_000,ERROR)
    raw=record.read_bytes()
    if dest:require(sha(raw)==row["sha256"],ERROR)
    total=0
    for n,h,size in csv.reader(raw.decode().splitlines()):
        if n==record.relative_to(root).as_posix():continue
        label=plain(n)
        file=root/label
        total+=int(size)
        require(file.resolve()==file and file.is_file() and file.stat().st_size==int(size)
                and total<=MAX_BYTES and not n.endswith((".pth",".so",".dylib",".pyc")),ERROR)
        body=file.read_bytes()
        require("sha256="+base64.urlsafe_b64encode(hashlib.sha256(body).digest()).decode().rstrip("=")==h,ERROR)
        if dest:put(dest,label,body)
    info=meta/"METADATA"
    require(info.resolve()==info and info.stat().st_size<=MAX_BYTES,ERROR)
    msg=email.parser.BytesParser().parsebytes(info.read_bytes(),headersonly=True)
    require(re.sub(r"[-_.]+","-",msg["Name"].lower())==name and msg["Version"]==version,ERROR)
    return sha(raw),msg.get_all("Requires-Dist") or []

def python_specs(inputs):
    """Only declared, active, public-style package names. No pip flags, URLs or editable roots."""
    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name
    from packaging.version import Version
    queue=[]
    for filename,txt in inputs.items():
        if filename=="pyproject.toml":
            obj=tomllib.loads(txt)
            project=obj.get("project",{})
            queue.extend(project.get("dependencies",[]))
            for k in ("test","tests","testing"):
                queue.extend(project.get("optional-dependencies",{}).get(k,[]))
                queue.extend(obj.get("dependency-groups",{}).get(k,[]))
        else:
            queue.extend(s.split("#",1)[0].strip() for s in txt.splitlines() if s.split("#",1)[0].strip())
    packages={}
    for spec in queue:
        require(len(queue)<=400 and type(spec) is str and len(spec)<=512 and spec.isascii(),ERROR)
        req=Requirement(spec)
        if req.marker and not req.marker.evaluate({"extra":""}):continue
        name=canonicalize_name(req.name)
        require(not req.url and re.fullmatch(NAME,name) and not req.extras,ERROR)
        fixed=BUILTINS.get(name)
        if name in packages:fixed=packages[name]["version"]
        if fixed:
            require(req.specifier.contains(fixed), "The project needs a different version of "+name+".")
            continue
        options=[]
        root=CACHE/"wheels-v7/pypi"/name
        if root.is_dir() and root.resolve()==root:
            for f in root.iterdir():
                version,_,tag=f.name.partition("-")
                if tag not in ("py3-none-any","py2.py3-none-any") or not re.fullmatch(VERSION,version):continue
                if req.specifier.contains(Version(version)):options.append((Version(version),version,tag))
        if options:
            _,version,tag=max(options)
            row=dict(name=name,version=version,tag=tag,source="local",type="python")
            row["sha256"],dependencies=cached_wheel(row)
            queue.extend(dependencies)
        else:
            # Public lookups are possible only for an exact package/version,
            # listed in a separate direct-owner network decision.
            fixed=re.fullmatch("==("+VERSION+")",str(req.specifier))
            require(fixed,"No compatible local wheel for "+name+". Unpinned downloads are off.")
            row=dict(name=name,version=fixed[1],source="PyPI",type="python")
        packages[name]=row
        require(len(packages)<=80,"Too many dependencies for the isolated wheel setup.")
    return list(packages.values())

def npm_specs(lock):
    data=json.loads(lock)
    require(data.get("lockfileVersion") in (2,3) and type(data.get("packages")) is dict,ERROR)
    rows=[]
    for key,package in data["packages"].items():
        if not key:continue
        require(len(rows)<1200 and type(package) is dict,ERROR)
        if package.get("optional") is True and ("os" in package and "darwin" not in package["os"]
              or "cpu" in package and "arm64" not in package["cpu"]):continue
        require(len(key)<500 and key.startswith("node_modules/") and not package.get("link")
                and not package.get("inBundle"),ERROR)
        segments=key[len("node_modules/"):].split("/node_modules/")
        require(all(re.fullmatch(r"(?:@[A-Za-z0-9_-]+/)?[a-zA-Z0-9][a-zA-Z0-9_.-]*",part) and
                    len(part)<=214 for part in segments),ERROR)
        name=segments[-1]
        version=package["version"]
        url="https://registry.npmjs.org/"+name+"/-/"+name.split("/")[-1]+"-"+version+".tgz"
        require(re.fullmatch(VERSION,version) and package["resolved"]==url and
                re.fullmatch(r"sha512-[A-Za-z0-9+/]{86}==",package["integrity"]),ERROR)
        value=base64.b64decode(package["integrity"][7:],validate=True).hex()
        cache=NODE_CACHE/value[:2]/value[2:4]/value[4:]
        rows.append(dict(name=name,version=version,key=key,sha512=value,type="npm",
                         source="local" if cache.resolve()==cache and cache.is_file() else "npm"))
    return rows

def put(root,name,data):
    place=root/plain(str(name))
    require(place.resolve()==place and place.is_relative_to(root),ERROR)
    place.parent.mkdir(parents=True,mode=0o700,exist_ok=True)
    with place.open("xb") as out:out.write(data)

def get(host,path,limit):
    require(host in ("registry.npmjs.org","pypi.org","files.pythonhosted.org") and
            re.fullmatch(r"/[a-zA-Z0-9+@._!/-]{1,1200}",path) and ".." not in path.split("/"),ERROR)
    conn=http.client.HTTPSConnection(host,context=ssl.create_default_context(),timeout=12)
    try:
        conn.request("GET",path,headers={"User-Agent":"Frostbolt-Hermes/1.4","Accept-Encoding":"identity"})
        r=conn.getresponse()
        require(r.status==200,ERROR)
        data=r.read(limit+1)
        require(0<len(data)<=limit,ERROR)
        return data
    finally:conn.close()

def fetch(row):
    name,version=row["name"],row["version"]
    if row["type"]=="npm":
        value=row["sha512"]
        if row["source"]=="local":
            file=NODE_CACHE/value[:2]/value[2:4]/value[4:]
            require(file.resolve()==file and file.is_file() and file.stat().st_size<=MAX_BYTES,ERROR)
            data=file.read_bytes()
        else:
            data=get("registry.npmjs.org","/"+name+"/-/"+name.split("/")[-1]+"-"+version+".tgz",MAX_BYTES)
        require(hashlib.sha512(data).hexdigest()==value,ERROR)
        return data
    records=json.loads(get("pypi.org","/pypi/"+name+"/"+version+"/json",4*1024**2))
    for r in records["urls"]:
        url=urlsplit(r["url"])
        if (r["packagetype"]!="bdist_wheel" or r.get("yanked") or r["size"]>MAX_BYTES or not
            r["filename"].endswith(("-py3-none-any.whl","-py2.py3-none-any.whl"))):continue
        require(url.netloc=="files.pythonhosted.org" and url.scheme=="https" and
                url.path.endswith("/"+r["filename"]) and not url.query and not url.fragment,ERROR)
        blob=get(url.hostname,url.path,MAX_BYTES)
        require(len(blob)==r["size"] and sha(blob)==r["digests"]["sha256"],ERROR)
        return blob
    raise Refused("This dependency has no compatible pure Python wheel.")

def collect(task,review,network,stop):
    """Download only after consent. Bind each result for subsequent replays in this round."""
    records=[]
    folder=directory(Path(review)/"packages")
    require(folder.resolve()==folder,ERROR)
    start=time.monotonic()
    total=0
    for item in task.get("packages",[]):
        if item["source"]=="local" and item["type"]=="python":
            records.append(item)
            continue
        require(item["source"]=="local" or network, "Package download was not approved.")
        require(time.monotonic()-start<=150 and not stop(),"Package preparation stopped.")
        blob=fetch(item)
        total+=len(blob)
        require(total<=300*1024**2,"The temporary dependency budget was exceeded.")
        digest=sha(blob)
        path=folder/digest
        if path.exists():require(checkfile(path).is_file() and proof_tools.filehash(path)==digest,ERROR)
        else:put(folder,digest,blob)
        records.append({**item,"path":str(path),"sha256":digest})
    return records

def validate_wheel(z,item,versions):
    """Refuse other package identities, native wheels and missing dependencies."""
    from packaging.utils import canonicalize_name
    from packaging.requirements import Requirement
    from packaging.specifiers import SpecifierSet
    import sys
    infos=[e for e in z.infolist() if e.filename.endswith(".dist-info/METADATA")]
    require(len(infos)==1 and infos[0].file_size<=2_000_000,ERROR)
    m=email.parser.BytesParser().parsebytes(z.read(infos[0]),headersonly=True)
    require(canonicalize_name(m["Name"])==item["name"] and m["Version"]==item["version"],ERROR)
    version=".".join(map(str,sys.version_info[:3]))
    require(SpecifierSet(m.get("Requires-Python","")).contains(version),ERROR)
    for spec in m.get_all("Requires-Dist",[]):
        require(len(spec)<=512,ERROR)
        req=Requirement(spec)
        if req.marker and not req.marker.evaluate({"extra":""}):continue
        target=versions.get(canonicalize_name(req.name))
        require(target and not req.url and not req.extras and req.specifier.contains(target),
                "The wheel needs additional or incompatible dependencies. No unlisted package was fetched.")

def stage(rows,base,cwd):
    budget=512*1024**2
    remaining=70000
    versions={**BUILTINS,**{r["name"]:r["version"] for r in rows if r["type"]=="python"}}
    for item in rows:
        if item["source"]=="local" and item["type"]=="python":
            cached_wheel(item,base/"deps")
            continue
        f=Path(item["path"])
        require(f.resolve()==f and checkfile(f).is_file() and f.stat().st_size<=MAX_BYTES,ERROR)
        blob=f.read_bytes()
        require(sha(blob)==item["sha256"],ERROR)
        if item["type"]=="python":
            with zipfile.ZipFile(io.BytesIO(blob)) as z:
                validate_wheel(z,item,versions)
                for entry in z.infolist():
                    remaining-=1
                    require(remaining>=0,ERROR)
                    if entry.is_dir():continue
                    budget-=entry.file_size
                    require(budget>0 and not entry.filename.endswith((".pth",".so",".pyc",".dylib")) and
                            ".data/" not in entry.filename,ERROR)
                    put(base/"deps",entry.filename,z.read(entry))
        else:
            package=cwd/plain(item["key"])
            require(package.is_relative_to(cwd),ERROR)
            with tarfile.open(fileobj=io.BytesIO(blob),mode="r|gz") as t:
                for entry in t:
                    remaining-=1
                    require(remaining>=0,ERROR)
                    if entry.isdir():continue
                    budget-=entry.size
                    require(budget>0 and entry.isreg() and entry.name.startswith("package/"),ERROR)
                    put(package,entry.name[8:],t.extractfile(entry).read())
            require((package/"package.json").stat().st_size<2_000_000,ERROR)
            info=json.loads((package/"package.json").read_bytes())
            require(info["name"]==item["name"] and info["version"]==item["version"],ERROR)
