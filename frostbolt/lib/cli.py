"""Public command surface. Credentials are read privately from standard input."""

import argparse

from incidents import KINDS


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse may include a legacy positional ticket in the raw error.
        raise ValueError("Invalid or legacy arguments. Use --help, recover and the 0.6 guide.")


def parser():
    p = Parser(
        prog="frostbolt",
        allow_abbrev=False,
        description="Private supervised handoffs. No services or model calls.",
    )
    p.add_argument("--version", action="version", version="Frostbolt 0.6.0")
    p.add_argument("--root", default=".", help="Git worktree or exact project directory.")
    actions = p.add_subparsers(dest="cmd", required=True)

    def command(verb, help_text, *, task=True):
        sub = actions.add_parser(verb, allow_abbrev=False, help=help_text)
        if task:
            sub.add_argument("id")
        return sub

    demo = command("demo", "Rehearse a CSV review in a disposable project.", task=False)
    demo.add_argument("--repair", action="store_true", help="Include one sample repair and retest.")
    command("project", "Control this checkout's opt-in.", task=False).add_argument(
        "action", choices=("on", "off", "status")
    )
    command("brief", "Read current factual references.", task=False).add_argument(
        "--note", help=argparse.SUPPRESS
    )
    command("recover", "List active, interrupted and pending work here.", task=False)
    b = command("begin", "Activate a task and issue a private writer key once.", task=False)
    b.add_argument("--goal", required=True)
    b.add_argument("--via", choices=["chat", "project"], required=True)
    b.add_argument("--scope", required=True, help="Absolute path to a 0.6 scope JSON file.")
    b.add_argument("--kind", choices=["plan", "change", "qa", "diagnose"], default="change")
    b.add_argument("--proposal", help="Approved existing subject and checks for direct QA.")
    b.add_argument("--unclear", action="store_true")
    b.add_argument("--refresh", action="store_true")
    status = command("status", "Read task and current generation.")
    command("history", "Read recent events.").add_argument(
        "--limit", type=int, choices=range(1, 21), default=3
    )
    command("claim", "Reserve one worker before launch.")
    launch = command("launch", "Bind the actual host worker to a reservation.")
    launch.add_argument(
        "--state", choices=("attached", "uncertain", "interrupted", "rejected"), required=True
    )
    launch.add_argument("--worker", help="Actual host ID when attached.")
    launch.add_argument("--note", help="Host evidence for every non-attachment transition.")
    launch.add_argument("--label", help="Display only. Never used as identity.")
    observe = command("observe", "Record one reviewed check on the actual pinned bytes.")
    observe.add_argument("--stage", choices=("baseline", "candidate"), required=True)
    observe.add_argument("--check", required=True)
    observe.add_argument("--record", help="Already captured external execution record.")
    observe.add_argument("--entry", help="Actual loaded file. Defaults to the reviewed subject.")
    observe.add_argument(
        "--dependency", action="append", help="Actual dependency in loading order."
    )
    for action in (status, launch, observe):
        action.add_argument(
            "--compact",
            action="store_true",
            help="Omit repeated details during routine work. Preserve decisions and holds.",
        )
    finish = command("finish", "Record the attached worker's completed assignment.")
    finish.add_argument("--worker", required=True)
    finish.add_argument("--note", required=True)
    finish.add_argument("--report", help="Assignment-bound build or review record in scratch.")
    finish.add_argument("--fact", action="append", help="Verified checkout-relative reference.")
    finish.add_argument(
        "--result", choices=("done", "blocked", "ask", "clarify", "revise"), default="done"
    )
    finish.add_argument("--proposal", help="Research proposal JSON for independent design review.")
    finish.add_argument(
        "--counterexample", help="A plausible wrong implementation the checks detect."
    )
    decision = command("decide", "Record one explicit decision against the current gate.")
    decision.add_argument("action")
    decision.add_argument("--note", required=True)
    decision.add_argument(
        "--reconcile", action="store_true", help="Authorize fresh QA after restoration."
    )
    decision.add_argument("--claim", help="Approved claim for one repair.")
    decision.add_argument("--case", help="Exact reviewed Iceblock witness ID.")
    decision.add_argument("--risks", help="Digest of the disclosed QA findings and gaps.")
    decision.add_argument(
        "--revision", help="Absolute path to a new objective and explicit replacements."
    )
    command("evidence", "Read the current observation index.").add_argument(
        "--check", help="Limit to one check ID."
    )
    handoff = command("handoff", "Inspect a boundary or prepare a manual continuation.")
    handoff.add_argument(
        "--prompt", action="store_true", help="Return only eligibility and a pasteable prompt."
    )
    handoff.add_argument("--used", type=int, help="Observed coordinator context tokens.")
    handoff.add_argument("--window", type=int, help="Reported available context window.")
    handoff.add_argument(
        "--forecast", type=int, help="Estimated coordinator tokens for the next phase."
    )
    handoff.add_argument(
        "--pressure", action="store_true", help="Signal context pressure without inventing counts."
    )
    transfer = command("transfer", "Request an explicit owner-authorized recovery transfer.")
    transfer.add_argument("--generation", type=int, required=True)
    transfer.add_argument("--via", choices=("chat", "project"), required=True)
    transfer.add_argument("--owner-handoff", action="store_true", required=True)
    transfer.add_argument("--note", required=True)
    transfer.add_argument(
        "--checkpoint", help="Exact boundary from the owner's manual continuation prompt."
    )
    command("usage", "Read reported role totals and coverage. Unknown counts remain absent.")
    measure = command("measure", "Record one optional observed usage delta, never a transcript.")
    measure.add_argument(
        "--sample", required=True, help="Unique lower-case sample identifier for this task."
    )
    measure.add_argument(
        "--assignment", help="Bound worker assignment. Omit for coordinator counts."
    )
    for key in ("input", "cached", "output", "status-output"):
        measure.add_argument("--" + key, type=int, help="Measured tokens only.")
    recover = command(
        "reconcile", "Preserve a partial result or confirm the original worker stopped."
    )
    recover.add_argument("--state", choices=("stopped", "partial", "rejected"), required=True)
    recover.add_argument("--assignment", required=True)
    recover.add_argument("--note", required=True)
    resume = command("resume", "Resume only under new owner direction after a transfer.")
    resume.add_argument("--mode", choices=("qa", "research", "diagnose"), required=True)
    resume.add_argument("--note", required=True)
    resume.add_argument("--reconcile", action="store_true")
    incident = command("incident", "Record a host outcome and return discretionary retry guidance.")
    incident.add_argument("--operation", required=True)
    incident.add_argument("--cause", required=True)
    incident.add_argument("--kind", choices=KINDS, required=True)
    incident.add_argument(
        "--event",
        choices=("failed", "recovered", "changed", "completed", "interrupted"),
        required=True,
    )
    incident.add_argument("--note", required=True)
    incident.add_argument("--duration-ms", type=int)
    submit = command("submit", "Submit an owner implementation without delegating edits.")
    submit.add_argument("--report", required=True)
    command("cancel", "Close an idle task.").add_argument("--note", required=True)
    return p
