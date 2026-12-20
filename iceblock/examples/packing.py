"""Independent example. Run with verify-kit python examples/packing.py."""

from iceblock_bounded import Inconclusive, Items, Path, Scope, check


def quote(parcels, rate):
    subtotal = sum(rate for _ in parcels)
    return dict(cents=subtotal + 5)


def run():
    # Example contract P1. Charge five cents once, then 2–9 cents per parcel.
    scope = Scope("packing", "invoice", "Example contract P1", 0, 40)

    def build(n, v):
        rate = v["rate"]
        return Path(
            dict(parcels=Items(n), rate=rate),
            (rate >= 2, rate <= 9),
            dict(cents=5 + n * rate),
            dict(cents=365),
        )

    return check(scope, quote, ["rate"], build, lambda n, v: quote(list(range(n)), v["rate"]))


if __name__ == "__main__":
    try:
        result = run()
    except Inconclusive as exc:
        print("INCONCLUSIVE ", exc)
        raise SystemExit(2)
    if result.candidate:
        print("INCONCLUSIVE  Candidate needs independent replay.", result.candidate)
        raise SystemExit(2)
    print(f"VERIFIED  packing invoice arithmetic for {result.paths} parcel counts (0–40), rates 2–9.")
