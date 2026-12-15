"""Offline, assumption-driven estimates for Freefall. No keys or API calls."""

import argparse
from decimal import Decimal, InvalidOperation
from typing import NamedTuple


class Call(NamedTuple):
    ms: Decimal
    usd: Decimal = Decimal(0)


def number(value):
    try:
        n = Decimal(value)
    except InvalidOperation:
        raise argparse.ArgumentTypeError("Expected a number.") from None
    if not n.is_finite() or n < 0 or n > 10**12:
        raise argparse.ArgumentTypeError("Use a finite value between 0 and 1 trillion.")
    return n


def remote(values):
    ms, inputs, outputs, input_rate, output_rate = values
    if inputs % 1 or outputs % 1:
        raise ValueError("Token counts must be whole numbers.")
    return Call(ms, (inputs * input_rate + outputs * output_rate) / 1_000_000)


def routes(local_ms, local_planner_ms, planner, vision):
    if local_ms is not None:
        yield "Local", Call(local_ms + local_planner_ms)
        if planner:
            yield "Hybrid", Call(local_ms + planner.ms, planner.usd)
    if planner and vision:
        yield "Cloud", Call(planner.ms + vision.ms, planner.usd + vision.usd)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--example", action="store_true",
                   help="Fill missing inputs with fictional numbers from GUIDE.txt.")
    p.add_argument("--steps", type=int, default=1, help="Number of sequential predictions.")
    p.add_argument("--local-ms", type=number, help="Local screen prediction time.")
    p.add_argument("--local-planner-ms", type=number, default=Decimal(0),
                   help="Extra local plan time in Local only. Defaults to zero.")
    p.add_argument("--cold-ms", type=number, default=Decimal(0),
                   help="One-time local load overhead for the whole run.")
    for role in ("planner", "vision"):
        p.add_argument("--" + role, nargs=5, type=number,
                       metavar=("MS", "INPUT", "OUTPUT", "USD_IN", "USD_OUT"),
                       help="Cloud request time, tokens (include image), USD per million tokens.")
    a = p.parse_args(argv)
    if not 1 <= a.steps <= 1_000_000:
        p.error("Choose 1 to 1,000,000 steps.")
    if a.example:
        if a.local_ms is None:
            a.local_ms = Decimal(1100)
        a.planner = a.planner or list(map(Decimal, (500, 300, 40, 1, 4)))
        a.vision = a.vision or list(map(Decimal, (900, 1500, 30, 2, 8)))
    if a.local_ms is None and (a.local_planner_ms or a.cold_ms):
        p.error("Local timings require --local-ms.")
    if a.vision and not a.planner:
        p.error("Cloud requires --planner and --vision.")
    try:
        rows = list(routes(a.local_ms, a.local_planner_ms,
                           remote(a.planner) if a.planner else None,
                           remote(a.vision) if a.vision else None))
    except ValueError as e:
        p.error(str(e))
    if not rows:
        p.error("Supply --local-ms, both --planner and --vision, or --example.")
    if a.example:
        print("EXAMPLE. Missing inputs use fictional values. No live benchmarks or prices.")
    print(f"Estimate for {a.steps} sequential predictions. API charges only.")
    print("Mode        Warm seconds/step    Total seconds     Total USD")
    for name, call in rows:
        overhead = a.cold_ms if name != "Cloud" else 0
        seconds = (call.ms * a.steps + overhead) / 1000
        print(f"{name:<10}{call.ms / 1000:>19.3f}{seconds:>17.3f}{call.usd * a.steps:>14.6f}")


if __name__ == "__main__":
    main()
