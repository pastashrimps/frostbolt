"""Four new boundary programs. Controls and expected examples are independent of each subject."""
# These projects are generated in private checkouts, never in a user's project.
CATALOG = {
    "columns": dict(
        rule="C17", language="python", feature="record",
        text="Read one nonempty CSV record. Keep empty fields and spaces. Double quotes delimit fields and doubled quotes decode to one quote.",
        domain=["string","array","Single CSV record, comma delimiter, no embedded line breaks."],
        examples=[["a,b",["a","b"]],['"a,b",c',["a,b","c"]],[",",["",""]],
                  [" a,b",[" a","b"]],['a,"b""c"',['a','b"c']]],
        faults={"p3":["a","b"]}, smoke=[0,2],
        sources=[
"""import csv
def run(line):
    return next(csv.reader([line], strict=True))
""",
"""def run(line):
    row, field, quoted, i = [], '', False, 0
    while i < len(line):
        c = line[i]
        if c == '"' and quoted and line[i+1:i+2] == '"':
            field += '"'
            i += 1
        elif c == '"':
            quoted = not quoted
        elif c == ',' and not quoted:
            row.append(field)
            field = ''
        else:
            field += c
        i += 1
    return row + [field]
""",
"""def run(line):
    return [cell.strip('"') for cell in line.split(',')]
"""],
        control="""import csv
def control(value, broken):
    return next(csv.reader([value], skipinitialspace=broken))
""",
        defect={"p1":["a","b","c"],"p4":["a",'b""c']},
        category="CSV reader", missed="embedded delimiters and escaped quotes"),
    "balance": dict(
        rule="I8", language="python", feature="record",
        text="Sum every inventory adjustment in the batch including repeated equal adjustments. An empty batch has net change zero.",
        domain=["array","integer","Small signed integer quantities in a fresh in-memory SQLite database."],
        examples=[[[],0],[[4,-2,4],6],[[1,1],2],[[7],7],[[-2],-2]],smoke=[0,2],
        faults={"p1":8,"p4":0},
        sources=[
"""import sqlite3
def run(changes):
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE moves(n INTEGER NOT NULL)')
        db.executemany('INSERT INTO moves VALUES(?)', [(x,) for x in changes])
        return db.execute('SELECT coalesce(sum(n),0) FROM moves').fetchone()[0]
""",
"""import sqlite3
def run(changes):
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE moves(n INTEGER)')
        db.executemany('INSERT INTO moves VALUES(?)', [(x,) for x in changes])
        return sum(x for x, in db.execute('SELECT n FROM moves'))
""",
"""import sqlite3
def run(changes):
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE moves(n INTEGER NOT NULL)')
        db.executemany('INSERT INTO moves VALUES(?)', [(x,) for x in changes])
        return db.execute('SELECT coalesce(sum(DISTINCT n),0) FROM moves').fetchone()[0]
"""],
        control="""def control(value, broken):
    return sum(x for x in value if not broken or x > 0)
""",defect={"p1":2,"p2":1},category="SQLite inventory",missed="DISTINCT collapses equal changes"),
    "counter": dict(
        rule="U5",language="node",feature="length",
        text="Count Unicode code points in the string as supplied. Repeated characters count every time. Do not normalize.",
        domain=["string","integer","Valid strings with no unpaired surrogates."],
        examples=[["abc",3],["",0],["x💡",2],["e\u0301",2],["🍊🍊",2]],smoke=[0,1],
        faults={"p4":1},
        sources=["module.exports = s => Array.from(s).length\n",
                 "module.exports = s => { let n=0; for(const x of s) n++; return n }\n",
                 "module.exports = s => s.length\n"],
        control="""const control=(value,broken)=>broken ? new Set([...value]).size : [...value].length
""",defect={"p2":3,"p4":4},category="JavaScript text",missed="UTF-16 code units differ from code points"),
    "brightness": dict(
        rule="L9",language="python",feature="level",
        text="Start at brightness 10. Apply numeric updates in order, including zero. A null update leaves the current setting unchanged.",
        domain=["array","integer","Ordered lists of 0 to 100 integer levels and null."],
        examples=[[[5,None],5],[[2,None,0],0],[[],10],[[3,0],0],[[None,7],7]],smoke=[0,3],
        faults={"p0":10},
        sources=[
"""def run(events):
    result = 10
    for item in events:
        if item is not None:
            result = item
    return result
""",
"""def run(events):
    return next((n for n in reversed(events) if n is not None), 10)
""",
"""def run(events):
    result = 10
    for event in events:
        if event:
            result = event
    return result
"""],
        control="""def control(value, broken):
    if broken:
        return 10 if not value or value[-1] is None else value[-1]
    return ([10] + [n for n in value if n is not None])[-1]
""",defect={"p1":2,"p3":3},category="State transitions",missed="zero update treated as missing"),
}

SPECIAL = [
    ("columns","native-only","UNTESTED"), ("balance","stale","INCONCLUSIVE"),
    ("counter","control","INCONCLUSIVE"), ("brightness","unstable","INCONCLUSIVE"),
    ("columns","malformed","INCONCLUSIVE"), ("balance","empty-suite","INCONCLUSIVE")]


def cases():
    regular = [(k,mode,"VIOLATION" if mode=="changed" else "TESTED") for k in CATALOG
               for mode in ("original","alternative","changed")]
    return regular + SPECIAL
