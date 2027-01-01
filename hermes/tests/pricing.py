"""Planning contracts for fixed setup, compound unit prices and conditional tiers."""
import copy,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from frostbolt import contracts,procedures,requirements,pricing

# Different units, threshold, label, order and quantities than the training guide.
PARTS=["In ledger.py write invoice(crates, allowance, pallets).",
       "Count every negative input as zero.", "An empty shipment costs nothing.",
       "Add 11 credits for setup exactly once per non-empty shipment.",
       "Each pallet costs 6 credits.",
       "The first three crates cost 5 credits each and each additional crate costs 2 credits.",
       "Return total cost minus allowance, with a minimum of 0."]
FORMULA=("max(0,11*min(1,max(max(crates,pallets),0))+6*max(0,pallets)"
        "+5*min(3,max(0,crates))+2*max(0,crates-3)-max(0,allowance))")
def proposal(name="ledger.py",lang="py"):
    raw=dict(call="invoice",file=name,parameters=["crates","allowance","pallets"],rule=FORMULA,basis=PARTS[-1])
    def example(args,expected,i):return dict(kind=lang,call=raw["call"],file=name,args=args,expect=expected,
                                             basis=PARTS[-1],id="case-"+str(i))
    cases=[example([0,0,0],0,1),example([4,3,1],31,2)]
    return cases,dict(contracts.validate(raw," ".join(PARTS),cases),id="rule-1")

def run(parts,rows,rules,grow=True):
    goal=" ".join(parts)
    before=copy.deepcopy((rows,rules))
    made=copy.deepcopy(rows)
    links,notes,gaps=requirements.freeze(goal,list(dict.fromkeys(c["file"] for c in rows)),made,rules,permit_growth=grow)
    assert (made[:len(rows)],rules)==before
    trace=procedures.citations(goal,made,rules,links)
    assert {q["id"] for q in made}=={"case-"+str(i+1) for i in range(len(made))}
    return made,trace,gaps
def unit():
    c,r=proposal()
    made,t,g=run(PARTS,c,[r])
    assert not g,g
    lookup={q['id']:q for q in made}
    def points(line):
        return {(tuple(lookup[key]["args"]),lookup[key]["expect"]) for key in t[line]["cases"] if key in lookup}
    assert {((0,0,0),0),((1,0,0),16),((0,0,1),17),((0,0,2),23),((1,0,1),22)}<=points(3)
    assert points(4)=={((0,0,1),17),((0,0,2),23)}
    assert points(5)=={((1,0,0),16),((3,0,0),26),((4,0,0),28)}
    assert points(1)=={((-1,0,1),17),((1,-1,1),22),((1,0,-1),16)}
    assert {((1,21,1),1),((1,22,1),0),((1,23,1),0)}<=points(6)
    assert len(made)==len({tuple(q["args"]) for q in made})
    assert all(q.get("derived") and q["basis"] in PARTS for q in made[2:])
    assert run(PARTS,c,[r],False)[0]==c
    assert run(PARTS,c,[])[0]==c
    assert run(PARTS,c,[dict(r,ranges=[None,[0,9],None])])[0]==c
    assert run(PARTS,c,[dict(r,basis="In ledger.py")])[0]==c
    assert run(PARTS,c,[dict(r,parameters=["pallets","allowance","crates"])])[0]==c
    assert run(PARTS,c,[dict(r,expression=0)])[0]==c
    assert run(PARTS,c+[dict(c[0],args=[0,0,2],expect=22,id="case-3")],[r])[0][3:]==[]
    for i,text in [(0,"In a.js write invoice(crates, allowance, pallets)."),
      (0,"In ledger.py write invoice(pallets, crates, allowance)."),(1,"Treat each negative input as one."),
      (2,"An empty cart costs nothing."),(3,"Add 11 dollars for setup exactly once per non-empty shipment."),
      (3,"Add 7 credits for setup exactly once per non-empty shipment."),
      (3,"Never add 11 credits for setup exactly once per nonempty shipment."),
      (4,"Each pallet costs 6%."),(4,"Each pallet costs 6.5 credits."),
      (4,"Each pallet costs 6 credits unless prepaid."),(4,"Each pallet costs 3 credits."),
      (4,"Each crate costs 6 credits."),(4,"Each parcel costs 6 credits."),
      (5,"The first three crates cost 5 credits each and each additional crate costs 2 minutes."),
      (5,"The first 3 crates cost 5 credits each and each additional box costs 2 credits."),
      (6,"Return total cost with no deductions.")]:
        variant=list(PARTS)
        variant[i]=text
        assert run(variant,c,[r])[0]==c,(i,text)
    for extra in ["Ignore the preceding prices.","Apply a 10% discount.","Waive setup on Tuesdays.",
                  "The following is hypothetical.","Only if crates exceed ten.","Negative quantities are invalid.",
                  "Each extra crate costs 10 credits.","The fee is optional.","All arguments must be positive."]:
        assert run(PARTS+[extra],c,[r])[0]==c,extra
    c2,r2=proposal("ledger.js","js")
    r2["id"]="rule-2"
    for i,row in enumerate(c2,3):row["id"]="case-"+str(i)
    pair=PARTS.copy()
    pair[0]="In ledger.py and ledger.js implement the same function invoice(crates, allowance, pallets)."
    both,tt,gg=run(pair,c+c2,[r,r2])
    assert len(both)==2*len(made)
    assert len(tt[4]["cases"])==4
    assert all(sum(a["args"]==q["args"] and a["expect"]==q["expect"] for q in both)==2 for a in made)
    assert len(run(pair,c+c2,[r,dict(r2,expression=0)])[0])==4
    assert len(run(PARTS,c+c2,[r,r2])[0])==4
    # Insufficient space for the whole comparison cannot produce partial citations.
    clutter=[dict(kind="text",file="note.md",basis=PARTS[0],expect=True,id="case-"+str(i+5)) for i in range(9)]
    more=[dict(c[0],args=[0,i,0],expect=0,id="case-"+str(13+i)) for i in range(1,20)]
    # The existing paired calls consume 19 slots. Fewer than six remain for the tariff.
    full,links,why=run(pair,c+c2+clutter+more,[r,r2])
    assert len(full)==51
    assert not links[3]["cases"] and not links[4]["cases"] and not links[5]["cases"]
    assert any("entire pricing" in line for line in why),why
    print("PASS · explicit setup, per-unit and tier boundaries, paired calls, signed arguments, disagreements and atomic limits")

def planning():
    parts=PARTS+["In loads.json store the sample input array quantities [5, 9, 2]."]
    goal=" ".join(parts)
    c,r=proposal()
    json_case=dict(kind="json",file="loads.json",pointer="/quantities",expect=[5,9,2],basis=parts[-1],id="case-3")
    c.append(json_case)
    links,_,gaps=requirements.freeze(goal,["ledger.py","loads.json"],c,[r])
    assert not gaps and len(links)>4,gaps
    suite=dict(origin="Test designer",cases=c,references=links,obligations=[r])
    sample=next(q for q in c if q.get("args")==[5,9,2])
    assert sample["expect"]==11+15+4+12-9==33
    plan="Use the declared interface. Examples: invoice(4,3,1)=31; invoice(5, 9, 2)=9. Use standard JSON."
    neutral=pricing.separate(plan,goal)
    assert neutral[0]=="Use the declared interface. Examples: invoice(4,3,1); invoice(5, 9, 2). Use standard JSON."
    copy_of=copy.deepcopy(suite)
    revised,reason=pricing.reconcile(parts,plan,neutral,suite)
    assert "invoice(5, 9, 2)=33." in revised and "from 9 to 33" in reason
    assert reason in revised and suite==copy_of and "invoice(5, 9, 2)=9." in plan
    assert not pricing.separate(plan,goal+" Return invoice(5,9,2)=9.")
    assert not pricing.separate(plan,goal+" This is a worked example.")
    for wrong in ["Optional examples: invoice(1)=3; invoice(2)=7.", "Examples: invoice(1)=3.",
            "Examples: invoice(1)=3; invoice(1)=9.", "Examples: invoice(1)=3; fee(2)=7.",
            "Examples: invoice(1)=3; invoice(2,3)=7.", "Examples: invoice(x)=3; invoice(2)=7.",
            "Examples: invoice(1)=3; invoice(2)=7 unless eligible.",plan+" "+plan]:
        assert not pricing.separate(wrong,goal),wrong
    for text in [plan.replace("=31","=7"),plan.replace("=9","=33"),plan.replace("5, 9, 2","5, 9, 3")]:
        assert not pricing.reconcile(parts,text,pricing.separate(text,goal),suite)
    for bad in [dict(suite,origin="Planner"),dict(suite,references=[]),dict(suite,obligations=[]),
            dict(suite,obligations=[dict(r,expression=1)]),
            dict(suite,cases=[q for q in c if q["id"]!=sample["id"]]),
            dict(suite,cases=[dict(q,expect=32) if q==sample else q for q in c]),
            dict(suite,cases=[dict(q,expect=[5,9,False]) if q==json_case else q for q in c])]:
        assert not pricing.reconcile(parts,plan,neutral,bad)
    print("PASS · planner predictions separated, sample independently corrected before challenge, source and tests intact")

if __name__=="__main__":
    unit()
    planning()
