"""Short, scoped consultations under one active coordinator assignment.

The planner can ask a fresh test designer for data. The builder can ask a
fresh worker to propose a correction to an uncommitted draft. Neither helper
can issue a coordinator decision, edit the checkout or acquire the writer.
"""

from __future__ import annotations
from collections import ChainMap
from pathlib import Path
import os
import re
import secrets
from . import access, project, roles, trials, workspace, source_probe, verification, setup_flow, routes, contracts
from .store import require, Refused, now, directory


def available(flow):
    return bool(getattr(flow.runner, "advisory", False))


def unconfirmed(active):
    consult = active.get("consult") or {}
    return consult.get("launched") and not consult.get("terminal")


class Consultation:
    def __init__(self, parent, worker, record, data, draft, allowed):
        self.parent = parent
        self.view = parent.view
        self.s = dict(parent.s, active=record, write_scope=["source/" + x for x in allowed])
        self.db, self.home, self.session = parent.db, parent.home, parent.session
        self.worker, self.data = worker, data
        self.save, self.log = parent.save, parent.log
        self.handle_controls = parent.handle_controls
        self.access = access.Access(self, worker["role"], worker["job"])
        if draft is not None:
            self.access.live = ChainMap(draft, self.access.live)

    def attach(self, worker, ident, model, provider):
        a = self.s["active"]
        require(
            worker is self.worker
            and ident
            and worker["job"] == a["job"]
            and not any(x.get("host") == ident for x in self.view["workers"]),
            "The test or draft helper did not have a fresh identity.",
        )
        worker.update(host=ident, model=model, provider=provider, status="working")
        a.update(attached=True, host=ident)
        self.log("handoff", worker["label"], "Started a fresh helper", ident, worker["job"])
        self.save()

    def ready(self, job, assignment):
        require(job == self.worker["job"] and self.s["active"]["attached"], "The consultation is not attached.")
        project.snapshot(self.view, self.s)
        return self.access.initial(
            dict(self.data, job=job, role=self.worker["role"], assignment=self.worker["duty"])
        )


def late_controls(flow, job):
    def stopped():
        raise Refused("You stopped this assignment. No further changes were applied.")

    flow.handle_controls(job, lambda *_: False, stopped)


def consult(flow, role, data, draft=None, allowed=()):
    v, s = flow.view, flow.s
    parent = s["active"]
    require(
        available(flow)
        and role in ("tests", "correct")
        and (not parent["launched"] or parent["terminal"])
        and not parent.get("consult"),
        "The preceding worker has not stopped.",
    )
    ident = secrets.token_hex(24)
    helper = parent["consult"] = dict(
        job=ident, pid=os.getpid(), launched=False, attached=False, terminal=False
    )
    parent_job, parent_phase = v["job"], v["phase"]
    duty = (
        "Create independent examples from the goal and project interface. Read only."
        if role == "tests"
        else "Propose one correction to the private draft. Preserve the tests and approved scope."
    )
    item = dict(
        job=ident,
        role=role,
        label=roles.LABELS[role],
        round=v["round"],
        started=now(),
        duty=duty,
        status="reserved",
        parentJob=parent["job"],
    )
    v.update(job=ident, phase=role)
    v["workers"].append(item)
    flow.save()
    try:
        advisor = Consultation(flow, item, helper, data, draft, allowed)
        result = flow.runner.run(advisor, dict(role=role, duty=duty, inputs={}), item)
        require(
            helper.get("terminal")
            and helper.get("attached")
            and item.get("terminal") == "SUCCEEDED"
            and not advisor.access.denials,
            "The host did not confirm the consultation.",
        )
        v["job"] = ""
        flow.save()
        late_controls(flow, ident)
        require(
            isinstance(result, str)
            and 0 < len(result) < 31999
            and not any(x in result for x in ("[SUMMARY TRUNCATED]", "middle omitted", "[OUTPUT TRUNCATED]")),
            "Incomplete consultation. Nothing was applied.",
        )
        item.update(status="done", ended=now(), access=advisor.access.record())
        if role == "tests":
            if data.get("extendable"):
                require(not advisor.access.missing("objective","public_interface","previous_test_objection","frozen_examples"),
                        "The test designer missed a page of the earlier plan. No additions were applied.")
            if advisor.access.missing("objective", "public_interface", "previous_test_objection"):
                item["note"] = "The designer did not retrieve the complete goal and planned interface."
                return dict(limits=[item["note"]])
            try:
                answer = roles.structured(result)
            except Refused:
                answer = dict(tests=[], limits=["The proposed test list could not be parsed."])
            item["note"] = "Returned proposed examples for independent checks."
            return answer
        require(
            not advisor.access.missing("objective", "reproducible_failures", "test_examples"),
            "The correction worker did not retrieve all test details. Nothing was applied.",
        )
        row = roles.structured(result)
        updates = advisor.access.submitted(row)
        require(updates and set(updates) <= set(allowed), "The correction exceeded its draft targets.")
        item["note"] = "Proposed a change in " + str(len(updates)) + " draft files."
        return updates
    except Exception:
        item.update(status="held", ended=now(), note="The test or correction handoff could not be verified.")
        raise
    finally:
        if not unconfirmed(parent):
            parent.pop("consult", None)
        v.update(job=parent_job, phase=parent_phase)
        flow.db.expire(v["id"], ident)
        flow.log("worker", item["label"], item.get("note", "Consultation interrupted"), "", ident)
        flow.save()


def prior_examples(v, s, targets):
    """Offer data from exactly one rejected, unbuilt plan to its own revision."""
    mark=s.get("priorTestPlan")
    if not (mark and s.get("reviewFeedback") and v.get("round")==2 and v.get("autopilot")
            and v.get("kind")=="change" and v.get("form")!="files" and not v.get("inplace")
            and not v.get("sourceOnly") and not s.get("answer") and not v.get("trialDrafts")
            and not v.get("reports") and not v.get("proof") and len(v.get("plans",[]))==1
            and v["plans"][0].get("blocked") and v["plans"][0].get("goal")==v["goal"]
            and set(targets)==set(v["files"])==set(s.get("newFiles",[]))
            and set(targets)==set(mark["targets"]) and not mark.get("receipts")):
        return
    first=v["plans"][0]
    previous=dict(v,round=1,targets=mark["targets"],testSuite=first["testSuite"])
    suite=trials.verify(previous,dict(s,suite=mark))
    if (not suite or suite["origin"]!="Test designer" or
        any("conflicting" in msg.lower() for msg in suite["limits"])):return
    # Never feed a model-generated program, a host-only check or an observed
    # answer back as a new expectation. Round-trip through the normal validators.
    examples=[]
    for row in suite["cases"]:
        if row.get("derived"):continue
        if row["kind"]=="text":
            if row.get("op") not in ("has","lacks","heading"):return
            item=dict(basis=row["basis"],file=row["file"])
            item[row["op"]]=row["needle"]
        else:
            item={k:x for k,x in row.items() if k not in ("kind","id","label","signature","integer_return")}
        examples.append(item)
    if not 1<=len(examples)<trials.LIMIT:return
    props=[]
    for rule in suite["obligations"]:
        if rule["kind"]!="property":return
        if rule.get("shared_from"):continue  # re-derive after validating the original proposal
        raw={k:rule[k] for k in ("file","call","basis","parameters","ranges","operation") if k in rule}
        if "operation" not in rule:
            expression=rule["label"].partition(" = ")[2]
            if not expression:return
            raw.update(rule=expression)
        props.append(raw)
    base=dict(tests=examples,properties=props)
    if len(trials.canonical(base))>16000:return
    rows,issues=trials.inspect_examples(v,s,targets,base)
    if issues or len(rows)!=len(examples):return
    linked=[dict(r,id="case-"+str(i)) for i,r in enumerate(rows,1)]
    share=any(r.get("shared_from") or r.get("precision_examples") for r in suite["obligations"])
    rules,_=trials.designer_rules(v,targets,v["goal"],linked,base,share=share)
    if rules!=suite["obligations"]:return
    return base


def extend_examples(v,s,targets,base,proposal):
    require(base and set(proposal)<={"extend_prior","tests","limits"} and
            type(proposal.get("tests")) is list and proposal["tests"],
            "A plan extension needs new examples and a confirmed earlier proposal. Nothing was applied.")
    joined=dict(tests=base["tests"]+proposal["tests"],properties=base["properties"],
                limits=proposal.get("limits",[]))
    rows,issues=trials.inspect_examples(v,s,targets,joined)
    require(not issues and len(rows)>len(base["tests"]),
            "The extension was invalid, conflicted with an earlier answer or added no new case. Inspect the previous objection.")
    return joined


def confirm_extension(flow):
    """Every earlier expectation, host check and rule must survive re-freezing."""
    v=flow.view
    earlier=v["plans"][0]["testSuite"]
    newer=v["testSuite"]
    def identity(row):
        # Numbering and the source of a check can change when a designer now
        # supplies a case that the controller previously added.
        return trials.digest({k:x for k,x in row.items() if k not in ("id","label","derived")})
    require({identity(c) for c in earlier["cases"]}<={identity(c) for c in newer["cases"]},
            "The extended plan lost a check. Review the earlier plan before proceeding.")
    rules={trials.rule_identity(c):c for c in newer["obligations"]}
    for old in earlier["obligations"]:
        current=rules.get(trials.rule_identity(old))
        require(current is not None and
                {trials.digest(x) for x in old.get("rule_examples",[])}<=
                {trials.digest(x) for x in current.get("rule_examples",[])},
                "The extended plan lost a rule or an earlier property input. Review the earlier plan before proceeding.")
    require(len(newer["cases"])>len(earlier["cases"]),
            "The extension added no independent check to the original procedure.")
    flow.log("evidence","Iceblock","Extended the original verification plan",
             str(len(earlier["cases"]))+" existing checks retained, "+str(len(newer["cases"])-len(earlier["cases"]))+" added. Review still required.")


def integer_retry(v,s,targets,proposal,rows,issues):
    """Separate only rejected, unrepresentable arguments, never a disputed expected answer."""
    if (not rows or issues!=["The test integer is too large."] or len(rows)>=trials.LIMIT
            or v.get("inplace") or v.get("form")=="files" or s.get("answer")
            or not re.search(r"(?i)\b(?:identical|matching|the same) integer results?\b",v["goal"])):
        return None
    known={(c["file"],c["call"],c["kind"]) for c in rows if c["kind"] in ("js","py")}
    if len(known)!=2 or len({n for _,n,_ in known})!=1 or {k for _,_,k in known}!={"js","py"}:
        return None
    kept=[]
    for item in proposal["tests"]:
        one,errors=trials.inspect_examples(v,s,targets,dict(tests=[item]))
        if one:
            kept.append(item)
            continue
        args=item.get("args") if isinstance(item,dict) else None
        if (errors!=issues or type(args) is not list or not any(type(a) is int and abs(a)>=2**53 for a in args)
                or not any((f,n)==(item.get("file"),item.get("call")) for f,n,_ in known)):
            return None
    if len(kept)==len(proposal["tests"]) or trials.inspect_examples(v,s,targets,dict(tests=kept))!=(rows,[]):
        return None
    return kept


def design(flow, targets, plan, markers, proposal=None):
    v, s = flow.view, flow.s
    if v.get("testSuite"):
        return
    origin = "Planner"
    table = None
    extending = False
    if available(flow) and not v["sourceOnly"] and not flow.pause_after and v["mode"] == "auto":
        info = dict(
            objective=v["goal"],
            owner_answer=s.get("answer", ""),
            permission="Read selected sources and design cases only. No edits or execution.",
            public_interface=plan,
            project_signals=trials.survey(v, targets),
            edit_targets=targets[:18],
            target_count=len(targets),
            required_text=markers,
            workspace="Existing selected project" if v["form"] == "files" else "New project with empty files",
            registered_checks=[f["behavior"] for f in v["features"][:4]],
        )
        if s.get("layoutReview"):info["layout_review"]=s["layoutReview"]
        if s.get("reviewFeedback"):
            info["previous_test_objection"]=s["reviewFeedback"]
            info["revision_note"]="Address the previous review in this new test design. Keep the original goal and scope unchanged."
        base=prior_examples(v,s,targets)
        if base:
            info.update(extendable=True,frozen_examples=base,
                revision_note=('Read the preceding objection and frozen_examples from this same unbuilt project. '
                 'If every original prediction and interface is still right, return only '
                 '{"extend_prior":true,"tests":[one or more NEW cases],"limits":["remaining gaps"]}. '
                 'Do not repeat the original tests or properties. At most '+str(trials.LIMIT-len(base["tests"]))+' new cases. '
                 'If an earlier answer, rule or interface is wrong, return a complete corrected design without extend_prior.'))
        proposal = consult(flow, "tests", info)
        extending=proposal.get("extend_prior") is True
        if extending:
            proposal=extend_examples(v,s,targets,base,proposal)
        rows, issues = trials.inspect_examples(v, s, targets, proposal)
        missing = trials.design_gaps(v["goal"] + "\n" + s.get("answer", ""), rows, info["project_signals"])
        small=None if extending else integer_retry(v,s,targets,proposal,rows,issues)
        if small is not None:
            missing.insert(0,"An ordinary call used an unsafe integer input. Supply additional small calls so each language "
                           "has two distinct inputs. Include the same integer property for each file. Use matching "
                           "zero and nonzero button paths with every input filled and the requested IDs.")
        if rows and any(c["kind"] in ("py","js","ts") for c in rows):
            linked=[dict(r,id="case-"+str(i)) for i,r in enumerate(rows,1)]
            rules,notes=contracts.policy(v,targets,v["goal"]+"\n"+s.get("answer",""),linked,proposal)
            integer_examples=any(c.get("call") and type(c["expect"]) is int and c["args"] and
                         all(type(value) is int for value in c["args"]) for c in rows)
            if integer_examples and (proposal.get("properties") or re.search(r"(?i)\b(all integers|any integers|hypothesis|property-based|z3)\b",v["goal"])) and not any(r["kind"]=="property" for r in rules):
                missing.append("Provide the integer property separately from theorems. Each object has only file, call, basis, parameters and rule. Use an exact quote and consistent examples. "+(" ".join(notes)[:220]))
        if (
            (not rows and issues or missing)
            and not extending and info["project_signals"]["surfaces"]
            and not flow.pause_after
            and v["mode"] == "auto"
        ):
            if base:
                info.pop("extendable",None)
                info["revision_note"]="Use the corrected plan from this round as the basis for the missing examples."
            feedback = (missing + issues)[:4]
            flow.log("evidence", "Iceblock", "Requesting a corrected test plan", " · ".join(feedback))
            info.update(
                test_feedback=feedback,
                frozen_examples=[trials.short(trials.label(c),180) for c in rows],
                retry=("Add the missing cases, keeping the same public interface. Valid first cases are preserved. "
                       "Use at most "+str(trials.LIMIT-len(rows))+" additional cases. List remaining limits for the combined plan. "
                       "If unsupported, return an empty tests list and a limit."),
            )
            second = consult(flow, "tests", info)
            revised, errors = trials.inspect_examples(v, s, targets, second)
            if not rows:
                proposal = second
            elif revised:
                # Preserve the original valid checks. Conflicting predictions are
                # removed by the same validator before Reviewer A sees the plan.
                first=proposal["tests"]
                limits=second.get("limits", [])
                if small is not None and not errors:
                    combined,problems=trials.inspect_examples(v,s,targets,dict(tests=small+second["tests"]))
                    # A replacement must add a distinct valid example and preserve every original one.
                    if not problems and len(combined)>len(rows) and combined[:len(rows)]==rows:
                        first=small
                        limits=["An ordinary input outside the safe integer range was excluded. Only the listed "
                                "calls and rule probes can provide evidence."]+[
                                    x for a in (proposal.get("limits"),limits) if type(a) is list for x in a]
                proposal = dict(tests=first + second["tests"], limits=limits,
                                properties=second.get("properties") or proposal.get("properties",[]))
        # For a small, explicitly bounded labeling task, show a fresh
        # designer just the inputs and requirements before a builder exists.
        # This never uses observed outputs, an earlier run or code as an oracle.
        if v["form"]!="files" and not flow.pause_after and v["mode"]=="auto":
            original, _ = trials.inspect_examples(v,s,targets,proposal)
            grid=contracts.finite_schedule(v["goal"]+"\n"+s.get("answer",""),original)
            if grid:
                count=len(grid["arguments"])
                flow.log("evidence","Iceblock","Preparing a finite decision table",str(count)+" input combinations")
                table=consult(flow,"tests",dict(objective=v["goal"],owner_answer=s.get("answer",""),
                    public_interface=grid["signature"],permission="Labels for the finite inputs only. No files or commands.",
                    finite_table=grid,instructions=(
                        'Return ONLY {"outcomes":[...]}. Give one expected output from choices for each of the '
                        +str(count)+' inputs in finite_table.arguments in exactly the supplied order. '
                        'Apply the owner requirements and their priority carefully. Return {"outcomes":[]} '
                        'if the bounds or expected outputs are ambiguous. No tests, scripts or explanations.')))
        origin = "Test designer"
    previous_rules=None
    if extending:
        # The worker round trip may have taken several minutes. Check the
        # pre-build scope, digests and original expectations again at use.
        require(base and prior_examples(v,s,targets)==base,
                "The earlier plan changed during test design. Review it before extending it.")
        previous_rules=v["plans"][0]["testSuite"]["obligations"]
    trials.freeze(flow, targets, proposal, origin, plan, table=table, previous_rules=previous_rules)
    if extending:confirm_extension(flow)
    from . import procedures
    procedures.prepare(flow)


def validate_draft(flow, files):
    require(
        type(files) is dict
        and files
        and all(
            type(n) is str
            and type(value) is str
            and "\0" not in value
            and len(value.encode()) <= workspace.MAX_FILE
            and not workspace.SENSITIVE.search(value.encode())
            and workspace.recognized(n, value.encode())
            for n, value in files.items()
        ),
        "Invalid or sensitive draft. No files were replaced.",
    )
    project.eligible(flow.view, flow.s, files.keys())


def check_draft(flow, files, job, stage):
    validate_draft(flow, files)
    v, s = flow.view, flow.s
    project.snapshot(v, s)
    row = dict(role="build", job=job, round=v["round"], stage=stage)
    # Preflight the changed files as inert data, independently of any optional
    # behavior examples. Never execute a checkout-provided script for a draft.
    folder = directory(Path(s["review"]) / ("private-" + secrets.token_hex(8)))
    for n, body in files.items():
        directory((folder / n).parent)
        project.write(folder / n, body)
    terms = v["markers"] if set(v["targets"]) <= set(files) or v.get("each") else []
    source = source_probe.run(
        flow.core.data / "kit",
        folder,
        list(files),
        terms,
        project.digests(files),
        s["planDoc"],
        reference_sha256=s["planDigest"],
        timeout=110,
        each=v.get("each", False),
        site=v["form"] == "site" and set(v["files"]) <= set(files),
    )
    row.update(source=source, artifact=project.digests(files), count=len(files))
    v["trialDrafts"].append(row)
    result = trials.run(flow, row, files)
    project_results=setup_flow.run(flow,row,files)
    problems = trials.findings(v["testSuite"], result)
    failures = [x for x in problems if x["status"] == "VIOLATION"]
    for suite in project_results:
        if suite["status"]=="FAILED" and suite.get("reproduced"):
            failures.append(dict(id="project-"+suite["id"],check=suite["label"],
                 details=[suite.get("finding") or suite["reason"]]))
    for w in source.get("witnesses", []):
        failures.append(dict(id="source-" + w["id"], details=w.get("details", [])[:3]))
    # Don't try to repair an inconclusive adapter, an existing failure outside
    # the draft, or a check with no reproducible discrepancy.
    failures = [
        x
        for x in failures
        if x.get("file") is None
        or x["file"] in files
        or x["file"] == "@targets"
        or x["file"].lower().endswith((".htm", ".html"))
        and bool(x.get("loaded", {}).get("targets"))
    ]
    row["failures"] = [x["id"] for x in failures]
    row["sourceSeal"] = trials.digest(dict(source=source, files=row["artifact"], failures=row["failures"]))
    row["sourceRecord"] = project.save(
        folder.parent / (folder.name + ".json"),
        dict(source=source, files=row["artifact"], failures=row["failures"]),
    )
    flow.save()
    return row, failures


def correct(flow, files, job):
    v, s = flow.view, flow.s
    validate_draft(flow, files)
    if not (
        v.get("automaticRepair")
        and available(flow)
        and v.get("testSuite")
        and v["mode"] == "auto"
        and not flow.pause_after
        and not s.get("correctionUsed")
    ):
        return files
    v.update(job=job)
    flow.save()
    try:
        before, failures = check_draft(flow, files, job, "draft")
        late_controls(flow, job)
        if not failures or flow.pause_after or v["mode"] != "auto":
            return files
        eligible = sorted(
            n
            for n in files
            if n in v["targets"]
            and n not in v.get("protected", [])
            and not routes.protected(n)
        )
        if not eligible:
            return files
        v["correction"] = dict(before=before["examples"]["run"], reason=before["failures"], outcome="Checking")
        s["correctionUsed"] = True
        flow.log("evidence", "Iceblock", "One private correction requested", ", ".join(before["failures"]), job)
        flow.save()
        info = dict(
            objective=v["goal"],
            owner_answer=s.get("answer", ""),
            reviewed_plan=v["plan"],
            permission="Only edit the private draft targets. Do not change tests, checks or scope.",
            test_examples=verification.planned(v["testSuite"]),
            reproducible_failures=failures,
            boundary="Correct the underlying behavior. No hardcoded examples, new requirements or unrelated changes.",
        )
        edits = consult(flow, "correct", info, files, eligible)
        candidate = {**files, **edits}
        after, remaining = check_draft(flow, candidate, job, "corrected draft")
        late_controls(flow, job)
        first = before["examples"]
        last = after["examples"]
        # A gap is never a fix. Preserve every passing case and every formerly
        # available adapter. Keep the initial draft if no real progress is shown.
        protected = {r["id"] for r in first["checks"] if r["status"] == "TESTED"}
        now = {r["id"] for r in last["checks"] if r["status"] == "TESTED"}
        now.update(verification.key(item,r) for item,r in verification.parts(last) if r["status"] in ("TESTED","VERIFIED"))
        okay = (
            verification.preserved(first,last)
            and all(x["status"] in ("TESTED","BUILT") for x in after.get("projectChecks",[]))
            and {x["id"]:x.get("names") for x in after.get("projectChecks",[])}==
                {x["id"]:x.get("names") for x in before.get("projectChecks",[])}
            and candidate != files
            and not remaining
            and not last["failed"]
            and protected <= now
            and all(x in now for x in first["failed"])
            and last["outcome"] == "TESTED"
            and after["source"]["outcome"] in ("TESTED", "UNTESTED")
            and (before["source"]["outcome"] != "VIOLATION" or after["source"]["outcome"] == "TESTED")
        )
        v["correction"].update(after=last["run"], outcome="Passed" if okay else "Unresolved")
        flow.log(
            "evidence",
            "Iceblock",
            "Correction passed" if okay else "Correction unresolved",
            "The full candidate still needs independent QA." if okay else "No additional attempt is permitted.",
            job,
        )
        flow.save()
        if okay:
            return candidate
        require(
            not v["inplace"], "The private correction did not clear all checks. No in-place edit was applied."
        )
        return files
    finally:
        v["job"] = ""
        flow.save()
        late_controls(flow, job)
