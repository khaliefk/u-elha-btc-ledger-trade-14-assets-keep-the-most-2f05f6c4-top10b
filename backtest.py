"""Offline replica of the BTC Ledger harness for local scoring.

Loads the kit's practice dataset, converts the recorded USD
candles to BTC-quoted ratio candles the way the rules describe
(open and close are the asset's USD open/close over BTC's USD
open/close for the same 15 minutes), then replays a bot program
over stdin/stdout with the harness ledger: percent-of-holdings
orders, fills at the next candle's open, 0.3% fee floored per
fill, positions closed at the latest close at the end, score =
final BTC times one minus the worst drawdown of the equity
curve, computed in exact integers and floored once.

Usage: python3 backtest.py [kit-dir]
The kit dir defaults to the sibling *-kit directory of this repo.
Prints this bot next to the kit's momentum baseline on the full
window, cold-start segments, and mirrored, reversed, reordered
and block-bootstrap windows.
"""

import gzip
import itertools
import json
import os
import random
import statistics
import subprocess
import sys

ASSETS = ("ETH", "SOL", "RAY")
PBTC = 10 ** 12
STEP_MS = 900_000
HERE = os.path.dirname(os.path.abspath(__file__))


def find_kit():
    if len(sys.argv) > 1:
        return sys.argv[1]
    parent = os.path.dirname(HERE)
    name = os.path.basename(HERE)
    bases = [name]
    if "-" in name:
        bases.append(name.rsplit("-", 1)[0])
    for base in bases:
        for cand in (os.path.join(parent, base + "-kit", base + "-kit"),
                     os.path.join(parent, base + "-kit")):
            if os.path.exists(os.path.join(cand, "dataset", "manifest.json")):
                return cand
    raise SystemExit("kit dir not found; pass it as an argument")


def load_series(kit, name):
    path = os.path.join(kit, "dataset", "candles", name + ".ndjson.gz")
    out = {}
    with gzip.open(path, "rt") as f:
        for line in f:
            d = json.loads(line)
            out[d["t"]] = (int(d["o"]), int(d["h"]), int(d["l"]), int(d["c"]))
    return out


def build_steps(kit):
    with open(os.path.join(kit, "dataset", "manifest.json")) as f:
        man = json.load(f)
    start = man["window"]["start_ms"]
    n = man["window"]["steps"]
    btc = load_series(kit, "BTC")
    assets = {a: load_series(kit, a) for a in ASSETS}
    steps = []
    for k in range(n):
        t = start + (k + 1) * STEP_MS
        step = []
        b = btc.get(t)
        if b is not None:
            bo, bh, bl, bc = b
            for a in ASSETS:
                q = assets[a].get(t)
                if q is None:
                    continue
                ao, ah, al, ac = q
                o = ao * PBTC // bo
                c = ac * PBTC // bc
                step.append({"asset": a, "t": t, "o": o,
                             "h": max(o, c, ah * PBTC // bl),
                             "l": min(o, c, al * PBTC // bh), "c": c})
        steps.append(step)
    return steps


def value(qty, price):
    return qty * price // PBTC


def after_fee(amount):
    return amount * 9970 // 10000


def parse_decision(text):
    try:
        obj = json.loads(text)
    except (ValueError, TypeError):
        return None
    if not isinstance(obj, dict):
        return None
    action = obj.get("action")
    if action == "hold" and set(obj) == {"action"}:
        return ("hold",)
    if action in ("buy", "sell") and set(obj) == {"action", "pct"}:
        pct = obj["pct"]
        if isinstance(pct, bool) or not isinstance(pct, (int, float)):
            return None
        if float(pct) != int(pct) or not (20 <= int(pct) <= 100):
            return None
        return (action, int(pct))
    return None


class Engine:
    """The harness ledger and scorer, in exact integers."""

    def __init__(self, steps):
        self.steps = steps
        self.btc = PBTC
        self.qty = {a: 0 for a in ASSETS}
        self.latest = {}
        self.curve = [PBTC]
        self.trades = 0
        self.rejected = 0
        self.fees = 0
        self.pending = []
        self.log = []

    def equity(self):
        total = self.btc
        for a, q in self.qty.items():
            if q > 0:
                total += value(q, self.latest[a])
        return total

    def fill(self, k, step):
        opens = {cd["asset"]: cd["o"] for cd in step}
        for asset, side, amount in self.pending:
            if asset not in opens:
                self.rejected += 1
                continue
            op = opens[asset]
            if side == "buy":
                bought = after_fee(amount) * PBTC // op
                if bought == 0:
                    self.rejected += 1
                    continue
                self.btc -= amount
                self.qty[asset] += bought
                self.fees += amount - after_fee(amount)
                self.log.append((k, asset, "buy", amount))
            else:
                gross = value(amount, op)
                self.btc += after_fee(gross)
                self.qty[asset] -= amount
                self.fees += gross - after_fee(gross)
                self.log.append((k, asset, "sell", amount))
            self.trades += 1
        self.pending = []

    def decide_one(self, cd, dec, is_last):
        if dec is None:
            self.rejected += 1
            return
        if dec[0] == "hold":
            return
        if is_last:
            self.rejected += 1
            return
        want = self.equity() * dec[1] // 100
        if dec[0] == "buy":
            waiting = sum(p[2] for p in self.pending if p[1] == "buy")
            if want > self.btc - waiting:
                self.rejected += 1
                return
            self.pending.append((cd["asset"], "buy", want))
            return
        selling = sum(p[2] for p in self.pending
                      if p[1] == "sell" and p[0] == cd["asset"])
        left = self.qty[cd["asset"]] - selling
        if left <= 0:
            self.rejected += 1
            return
        qty = want * PBTC // cd["c"]
        if qty == 0:
            self.rejected += 1
            return
        self.pending.append((cd["asset"], "sell", left if qty >= left else qty))

    def run(self, decide):
        last = len(self.steps) - 1
        for k, step in enumerate(self.steps):
            self.fill(k, step)
            for cd in step:
                self.latest[cd["asset"]] = cd["c"]
                self.decide_one(cd, decide(k, cd), k == last)
            self.curve.append(self.equity())
        self.rejected += len(self.pending)
        self.pending = []
        for a in ASSETS:
            q = self.qty[a]
            if q == 0:
                continue
            gross = value(q, self.latest[a])
            self.btc += after_fee(gross)
            self.fees += gross - after_fee(gross)
            self.qty[a] = 0
        self.curve.append(self.btc)
        return self

    def score(self):
        peak = self.curve[0]
        num, den = 1, 1
        for e in self.curve:
            if e > peak:
                peak = e
            if e * den < num * peak:
                num, den = e, peak
        final = self.curve[-1]
        return {
            "score_pbtc": final * num // den,
            "final_pbtc": final,
            "drawdown_ppm": (den - num) * 10 ** 6 // den,
            "trades": self.trades,
            "rejected": self.rejected,
            "fees_pbtc": self.fees,
        }


def line_of(cd):
    return json.dumps({
        "asset": cd["asset"], "t": cd["t"],
        "open": str(cd["o"]), "high": str(cd["h"]),
        "low": str(cd["l"]), "close": str(cd["c"]), "volume": "0",
    }, separators=(",", ":"))


def run_program(steps, argv):
    """Replay a bot program over the steps, lockstep line by line."""
    proc = subprocess.Popen(argv, stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, text=True)
    answers = {}
    try:
        for k, step in enumerate(steps):
            for cd in step:
                proc.stdin.write(line_of(cd) + "\n")
                proc.stdin.flush()
                answers[(k, cd["asset"])] = parse_decision(
                    proc.stdout.readline().strip())
    finally:
        proc.stdin.close()
        proc.wait(timeout=30)
    eng = Engine(steps)
    eng.run(lambda k, cd: answers.get((k, cd["asset"])))
    return eng


def rebuild(steps, index_list):
    """Chain the returns of the picked steps into a fresh window."""
    series = {a: [] for a in ASSETS}
    for st in steps:
        m = {cd["asset"]: cd for cd in st}
        for a in ASSETS:
            series[a].append((m[a]["o"], m[a]["c"]))
    t0 = steps[0][0]["t"]
    out = []
    prev = {}
    for k, j in enumerate(index_list):
        st = []
        for a in ASSETS:
            o_j, c_j = series[a][j]
            if k == 0:
                o_n, c_n = float(o_j), float(c_j)
            else:
                pc = series[a][j - 1][1] if j > 0 else series[a][0][0]
                o_n = prev[a] * o_j / pc
                c_n = prev[a] * c_j / pc
            o_i, c_i = max(1, round(o_n)), max(1, round(c_n))
            prev[a] = float(c_i)
            st.append({"asset": a, "t": t0 + k * STEP_MS,
                       "o": o_i, "h": max(o_i, c_i), "l": min(o_i, c_i),
                       "c": c_i})
        out.append(st)
    return out


def mirror(steps):
    base = {}
    out = []
    for st in steps:
        nst = []
        for cd in st:
            a = cd["asset"]
            base.setdefault(a, cd["o"])
            b = base[a]
            nst.append({"asset": a, "t": cd["t"], "o": b * b // cd["o"],
                        "h": b * b // cd["l"], "l": b * b // cd["h"],
                        "c": b * b // cd["c"]})
        out.append(nst)
    return out


def fmt(sc):
    return (f"score={sc['score_pbtc'] / PBTC:.6f} "
            f"final={sc['final_pbtc'] / PBTC:.6f} "
            f"dd={sc['drawdown_ppm'] / 10000:.4f}% trades={sc['trades']} "
            f"rejected={sc['rejected']} fees={sc['fees_pbtc'] / PBTC:.6f}")


def main():
    kit = find_kit()
    steps = build_steps(kit)
    bot = [sys.executable, "-P", "-s", os.path.join(HERE, "main.py")]
    print(f"kit: {kit}")
    print(f"steps: {len(steps)}")

    eng = run_program(steps, bot)
    sc = eng.score()
    print(f"this bot FULL: {fmt(sc)}")
    print(f"  score_pbtc={sc['score_pbtc']} final_pbtc={sc['final_pbtc']}")
    for entry in eng.log:
        print(f"  fill step {entry[0]} {entry[1]} {entry[2]} "
              f"amount={entry[3]}")

    mom = os.path.join(kit, "baselines", "momentum-python", "main.py")
    if os.path.exists(mom):
        eng = run_program(steps, [sys.executable, "-P", "-s", mom])
        print(f"momentum baseline FULL: {fmt(eng.score())}")

    for nseg in (3, 6):
        size = len(steps) // nseg
        scores = []
        for i in range(nseg):
            eng = run_program(steps[i * size:(i + 1) * size], bot)
            scores.append(round(eng.score()["score_pbtc"] / PBTC, 6))
        print(f"cold-start segments x{nseg}: {scores}")

    eng = run_program(mirror(steps), bot)
    print(f"mirror: {fmt(eng.score())}")
    eng = run_program(rebuild(steps, list(range(len(steps) - 1, -1, -1))), bot)
    print(f"reversed: {fmt(eng.score())}")

    perms = []
    for perm in itertools.permutations(range(3)):
        if perm == (0, 1, 2):
            continue
        idx = []
        for s in perm:
            idx += list(range(s * 96, (s + 1) * 96))
        eng = run_program(rebuild(steps, idx), bot)
        perms.append(round(eng.score()["score_pbtc"] / PBTC, 4))
    print(f"segment reorderings: {perms}")

    boots = []
    for block, seeds in ((12, 20), (24, 20), (48, 15), (96, 15)):
        for s in range(seeds):
            rng = random.Random(7000 * block + s)
            idx = []
            while len(idx) < len(steps):
                start = rng.randrange(0, len(steps) - block + 1)
                idx += list(range(start, start + block))
            eng = run_program(rebuild(steps, idx[:len(steps)]), bot)
            boots.append(eng.score()["score_pbtc"] / PBTC)
    boots.sort()
    print(f"block-bootstrap x70: median={statistics.median(boots):.4f} "
          f"p10={boots[len(boots) // 10]:.4f} min={boots[0]:.4f} "
          f"max={boots[-1]:.4f} "
          f"above1={sum(1 for b in boots if b > 1)}/70")


if __name__ == "__main__":
    main()
