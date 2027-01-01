"""Use the approved paired integer contract on small direct JS calls as well as property batches."""
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from precision_cases import planned,GOAL,FILES,ROWS
from frostbolt import trials,requirements,procedures,procedure_runtime as runtime,trial_runner as runner


def plan():
    rules=planned()
    rows=deepcopy(ROWS)
    requirements.freeze(GOAL,FILES,rows,rules)
    before,properties=deepcopy(rows),deepcopy(rules)
    trials.integer_returns(GOAL,FILES,rows,rules)
    assert rules==properties
    for old,new in zip(before,rows,strict=True):
        assert new==(dict(old,integer_return=True) if old["kind"]=="js" else old)
    for other in (dict(call="another"),dict(file="other.js"),dict(kind="ts",file="cost.ts"),
                  dict(expect="12"),dict(expect=True),dict(expect=13),dict(args=[True,11])):
        extra=dict(ROWS[2],id="case-99",derived=True,**other)
        trials.integer_returns(GOAL,FILES,[*deepcopy(ROWS),extra],rules)
        assert "integer_return" not in extra
    for changed in ([],rules[:1],[dict(r,precision_examples=[]) for r in rules],
                    [dict(r,precision_examples=[dict(args=[5,7],exact="12")]) for r in rules],
                    [rules[0],dict(rules[1],ranges=[[0,30],None])]):
        data=deepcopy(ROWS)
        trials.integer_returns(GOAL,FILES,data,changed)
        assert data==ROWS
    data=deepcopy(ROWS)
    trials.integer_returns(GOAL+" Inputs are 0 to 99.",FILES,data,rules)
    assert data==ROWS
    malicious={k:v for k,v in rows[2].items() if k not in ("id","kind")}
    try:trials.validate(malicious,GOAL,FILES,FILES)
    except trials.Refused:pass
    else:raise AssertionError("Designer was able to enable an adapter flag")
    print("PASS · host-only integer mode, exact paired rules, original calls and values preserved")
    return [c for c in rows if c["kind"]=="js"]


def cells(rows):
    env=dict(HOME="/",PATH="/usr/bin:/bin",LANG="en_US.UTF-8")
    file=FILES[1]
    source="function total(a,b){return BigInt(a)+BigInt(b)}"
    healthy={file:source}
    expected={c["id"]:{"value":c["expect"]} for c in rows}
    direct,files=trials.gather(dict(cases=rows),healthy,FILES)
    def collect(code):
        return runner.collect("js",direct,{file:code},None,env)
    assert collect(source)==dict(expected,valid={"value":14},fault={"value":21})
    cases,examples,faults,samples=procedures.compile_cases(rows)
    assert all(c["integer_return"] is True and "expect" not in c for c in cases)
    recipe=dict(cases=cases,webTargets=[])
    with patch.object(runtime,"files_for",return_value=files):
        assert runtime.exercise(recipe,"subject",env)==expected
        assert all(runtime.exercise(recipe,"native",env).values())
    wrong=source.replace("BigInt(b)","BigInt(b)+1n")
    with patch.object(runtime,"files_for",return_value={file:wrong}):
        observed=runtime.exercise(recipe,"subject",env)
        assert all(observed[k]["value"]==v["value"]+1 for k,v in expected.items())
    targets={"number":"a+b","big":"BigInt(a)+BigInt(b)","string":"String(a+b)","bool":"true",
             "fraction":"12.5","boxed":"new Number(a+b)","object":"({toJSON(){return 12}})",
             "rounded":"9007199254740991+2","json":"({sum:a+b})","ordinary":"12n"}
    tasks=[(k,"js","function total(a,b){return "+expr+"}","total",[5,7]) for k,expr in targets.items()]
    found=runner.functions(tasks,env,integer_ids=set(targets)-{"ordinary","json"})
    assert found["number"]==found["big"]=={"value":12}
    assert found["rounded"]=={"value":9007199254740992}
    assert all("defect" in found[k] for k in ("string","bool","fraction","boxed","object"))
    assert found["json"]=={"value":{"sum":12}} and "gap" in found["ordinary"]
    # Even if a caller accidentally marks a TS ID, the JS transform is
    # still an ordinary JSON function. No compiler invocation is needed.
    with patch.object(runner,"typescript",return_value=source):
        ts=runner.functions([("typed","ts","typed source","total",[5,7])],env,integer_ids={"typed"})
        assert "gap" in ts["typed"]
    with patch.object(runner,"functions",return_value={"integer-valid":{"value":14},"integer-fault":{"value":14}}):
        try:collect(source)
        except runner.sp.Problem:pass
        else:raise AssertionError("Broken exact integer control accepted")
    print("PASS · isolated direct calls, procedure subject/native, actual rounding, wrong types and failed calibration")


if __name__=="__main__":
    rows=plan()
    if "--plan" not in sys.argv:cells(rows)
