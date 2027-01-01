"""Offline test of network consent. Registry replies are synthetic, with real extraction and pytest/Node runs."""
import sys,os,json,tempfile,io,tarfile,zipfile,hashlib,base64,http.client
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
from exercise import Flow,Fixture,Store,Refused
from frostbolt import routes,supplies,qa_lab,kit
from types import SimpleNamespace

def wheel(extra="",unsafe=None):
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,mode="w") as z:
        z.writestr("arithmetic_lab/__init__.py","def plus(x): return x+5\n")
        z.writestr("arithmetic_lab-1.2.dist-info/METADATA","Metadata-Version: 2.1\nName: arithmetic-lab\nVersion: 1.2\n"+extra+"\n")
        if unsafe:z.writestr(unsafe,"unused")
    return buffer.getvalue()

def node_blob(unsafe=None):
    buf=io.BytesIO()
    package={"name":"tiny-fb-qa","version":"1.0.2","scripts":{"postinstall":"exit 123"}}
    with tarfile.open(mode="w:gz",fileobj=buf) as f:
        for n,data in [("package/package.json",json.dumps(package)),(unsafe or "package/index.js","module.exports=(x)=>x+5")]:
            row=tarfile.TarInfo(n)
            row.size=len(data)
            f.addfile(row,io.BytesIO(data.encode()))
    return buf.getvalue()

def registry(data):
    key="node_modules/tiny-fb-qa"
    row=dict(version="1.0.2",resolved="https://registry.npmjs.org/tiny-fb-qa/-/tiny-fb-qa-1.0.2.tgz",
        integrity="sha512-"+base64.b64encode(hashlib.sha512(data).digest()).decode())
    return {"lockfileVersion":3,"packages":{"":{},key:row}}

def main():
    root=Path.home()
    home=root/".hermes"
    home.mkdir()
    db=Store(home)
    fake=Fixture()
    folder=root/"Documents"/"Numeric"
    folder.mkdir(parents=True)
    name="arithmetic_lab-1.2-py3-none-any.whl"
    data=[wheel()]
    npm=[node_blob()]
    trace=[]
    def mock(host,path,limit):
        trace.append((host,path))
        if host=="pypi.org":
            assert path=="/pypi/arithmetic-lab/1.2/json"
            return json.dumps(dict(urls=[dict(packagetype="bdist_wheel",filename=name,
                url="https://files.pythonhosted.org/packages/"+name,size=len(data[0]),
                digests={"sha256":kit.sha(data[0])})])).encode()
        if host=="files.pythonhosted.org":
            assert path=="/packages/"+name
            return data[0]
        assert host=="registry.npmjs.org" and path=="/tiny-fb-qa/-/tiny-fb-qa-1.0.2.tgz"
        return npm[0]
    (folder/"test_price.py").write_text("from arithmetic_lab import plus\ndef test_extra():\n    assert plus(7)==12\n")
    (folder/"requirements-test.txt").write_text("pytest>=8\narithmetic-lab==1.2\n")
    (folder/"add.test.js").write_text("const test=require('node:test');const assert=require('node:assert');test('offline',()=>assert.equal(2+2,4))")
    cmd="qa "+str(folder)
    def run(label,msg,phase):
        response=Flow(home,label,fake).command(msg)
        v,s=db.load(label)
        assert v and v["phase"]==phase,(label,response[:960])
        return v
    def end(label,v):run(label,"stop "+v["code"],"closed")
    def statuses(v):return {i["label"]:i["status"] for i in v["reports"][-1]["projectChecks"]}
    py=routes.NAMES["pytest"]
    node=routes.NAMES["node"]
    with patch.object(supplies,"CACHE",root/"private-wheels"),patch.object(supplies,"NODE_CACHE",root/"private-npm"),patch.object(supplies,"get",side_effect=mock):
        a=run("local",cmd,"setup")
        assert a["choices"]==["allow-packages","allow","skip","stop"] and not trace
        preview=Flow(home,"local",fake).command("setup")
        assert "PyPI · arithmetic-lab@1.2" in preview and "Download permission" in preview and not trace
        a=run("local","allow "+a["code"],"decision")
        assert statuses(a)=={py:"SKIPPED",node:"TESTED"} and not trace
        end("local",a)
        a=run("online",cmd,"setup")
        assert not trace
        a=run("online","allow-packages "+a["code"],"decision")
        assert len(trace)==2 and statuses(a)=={py:"TESTED",node:"TESTED"},a["reports"][-1]["projectChecks"]
        a=run("online","retest "+a["code"],"decision")
        assert len(trace)==2 and statuses(a)=={py:"TESTED",node:"TESTED"}
        mark=next(item for item in db.load("online")[1]["projectTests"].values() if item.get("materials"))
        Path(mark["materials"][0]["path"]).write_bytes(b"replacement")
        a=run("online","retest "+a["code"],"decision")
        assert len(trace)==2 and statuses(a)=={py:"INCONCLUSIVE",node:"TESTED"}
        end("online",a)
        print("PASS · named public package approval, offline-only alternative, temporary wheel, no second fetch and changed materials refused")
        for n,d in enumerate([wheel(unsafe="../outside.py"),wheel(unsafe="inject.pth"),wheel("Requires-Dist: hidden-package\n"),b"not a ZIP"]):
            data[0]=d
            key="bad"+str(n)
            a=run(key,cmd,"setup")
            a=run(key,"allow-packages "+a["code"],"decision")
            assert statuses(a)=={py:"INCONCLUSIVE",node:"TESTED"}
            end(key,a)
        with patch.object(supplies,"get",side_effect=http.client.BadStatusLine("no response")):
            a=run("lost",cmd,"setup")
            a=run("lost","allow-packages "+a["code"],"decision")
            assert statuses(a)=={py:"INCONCLUSIVE",node:"TESTED"}
            end("lost",a)
        print("PASS · corrupt archive, unlisted dependency, parent path, startup hook and broken service produce gaps")
        (folder/"requirements-test.txt").write_text("pytest\n")
        (folder/"test_price.py").write_text("def test_source(): assert 2+2==4\n")
        (folder/"package.json").write_text(json.dumps({"dependencies":{"tiny-fb-qa":"1.0.2"},"scripts":{"test":"node --test","pretest":"exit 124","posttest":"exit 125"}}))
        (folder/"package-lock.json").write_text(json.dumps(registry(npm[0])))
        (folder/"add.test.js").write_text("const test=require('node:test');const plus=require('tiny-fb-qa');test('add',()=>require('node:assert').strictEqual(plus(7),12));")
        trace.clear()
        a=run("locked",cmd,"setup")
        assert not trace and "npm · tiny-fb-qa@1.0.2" in Flow(home,"locked",fake).command("setup")
        a=run("locked","allow-packages "+a["code"],"decision")
        assert len(trace)==1 and statuses(a)=={py:"TESTED",node:"TESTED"},a["reports"][-1]["projectChecks"]
        end("locked",a)
        for i,blob in enumerate([node_blob("package/../walk.js"),b"incomplete data",npm[0]+b"changed"]):
            npm[0]=blob
            if i!=2:(folder/"package-lock.json").write_text(json.dumps(registry(blob)))
            label="node"+str(i)
            a=run(label,cmd,"setup")
            a=run(label,"allow-packages "+a["code"],"decision")
            assert statuses(a)=={py:"TESTED",node:"INCONCLUSIVE"}
            end(label,a)
        for key in ("node_modules/../a","node_modules/../../a","node_modules/"*36+";","node_modules/a/other/module"):
            lock=registry(npm[0])
            lock["packages"][key]=lock["packages"].pop("node_modules/tiny-fb-qa")
            try:supplies.npm_specs(json.dumps(lock))
            except Refused:continue
            raise AssertionError(key)
        lock=registry(npm[0])
        lock["packages"]["node_modules/tiny-fb-qa"]["resolved"]="https://other.invalid/file"
        try:supplies.npm_specs(json.dumps(lock))
        except Refused:pass
        else:raise AssertionError("unexpected registry")
        print("PASS · lockfile integrity, direct node:test, ignored npm hooks and unapproved destinations refused")
if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="fb-registries-") as d:
        os.environ["HOME"]=str(Path(d).resolve())
        main()
