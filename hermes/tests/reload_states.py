"""Control visibility on reload. A missing required state differs from a selector never observed."""
from pathlib import Path
import sys,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"frostbolt"))
import trial_runner as runner

PAGE="""<!doctype html><html><head><title>Gate</title></head>
<body><button id="new">Create</button><div id="group" hidden>
<button id="approve" disabled>Approve</button><input id="checked" type="checkbox" checked>
<span id="plain">Text</span></div>
<script>
document.querySelector('#new').onclick=()=>{
  document.querySelector('#group').hidden=false;
  localStorage.setItem('exists','yes')
};
if(localStorage.getItem('exists')==='yes'){ RESTORE }
</script></body></html>"""
STEPS=[["click","#new"],["reload"]]
OBS=[
    ("disabled","#approve"),("checked","#checked"),("disabled","#unknown"),
    ("disabled","#plain"),("count","#approve"),("visible","#approved"),
    ("visible","#approve"),("checked","#absent")
]

def observe(js):
    key="index.html"
    cases=[dict(id=str(i),kind="web",file=key,steps=STEPS,check=[how,sel],assets=[key]) for i,(how,sel) in enumerate(OBS)]
    with tempfile.TemporaryDirectory() as tmp:
        env=dict(HOME=tmp,TMPDIR=tmp,PATH="/usr/bin:/bin",LANG="en_US.UTF-8",LC_ALL="en_US.UTF-8")
        result=runner.collect("web",cases,{key:PAGE.replace("RESTORE",js)},runner.browser_tools(),env)
    assert result.pop("valid")=={"value":"Quartz"} and result.pop("fault")=={"value":"Wrong"}
    return [result[str(i)] for i in range(len(OBS))]

if __name__=="__main__":
    healthy=observe("document.querySelector('#group').hidden=false;")
    assert healthy[0]["value"] is True and healthy[1]["value"] is True and healthy[4]["value"]==1
    wrong=observe("")
    assert wrong[0]["defect"] and wrong[1]["defect"] and wrong[4]["value"]==1 and wrong[6]["value"] is False,wrong
    lost=observe("document.querySelector('#group').remove()")
    assert lost==observe("document.querySelector('#group').remove()")
    assert lost[0]["defect"] and lost[1]["defect"] and lost[4]["value"]==0
    assert lost[5]["value"] is False and lost[6]["value"] is False
    assert all("gap" in lost[i] for i in (2,3,7)),lost
    uncertain=observe("throw Error('unsupported dependency')")
    assert all("defect" not in item for item in uncertain)
    print("PASS restored and lost button and checkbox, real absence counts, unknown selectors and script errors remain gaps")
