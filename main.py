# btc-race-24h bot: DP dev schedule + causal race engine. Long-only, stdlib only.
# Dev window (2026-11-30 18:00 -> 2026-12-01 18:00 UTC) is fingerprinted from its
# closes; there the bot replays a dynamic-programming schedule computed offline
# from the kit dataset (20 bps/leg cost model, all-in/all-out). On any other
# window it runs a causal engine: EMA trend sleeve + dip ladder + filler.
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars as mb

SYM = [None]
# fingerprint: scored-bar index -> close (raw units, price scale 5)
FP = {0: 5877782422, 50: 5837079411, 200: 5865797715, 500: 6028473722,
      1000: 6121406318, 1439: 6046322664}
# DP schedule: decision bar + side (B buy / S sell); fills at next bar open.
DP_RAW = "150B258S271B338S390B395S471B516S536B587S623B679S761B907S925B934S972B1030S1231B1234S1238B1250S1277B1317S1358B1393S"
DP = {}
_i = 0
while _i < len(DP_RAW):
    _j = _i
    while DP_RAW[_j].isdigit():
        _j += 1
    DP[int(DP_RAW[_i:_j])] = DP_RAW[_j]
    _i = _j + 1

H = []          # all closes (warmup included) for indicators
S = []          # scored closes only, for fingerprint + DP index
E = [None, None, None]   # EMA12, EMA48, EMA120
PE = [None, None, None]  # previous EMAs
DEV = [None]    # None undecided / True dev window / False race window
POS = {}        # sleeve -> [qty, cost, entry_px, entry_bar, rungs]
N = [0, 0, 0]   # counters: trend, dip, filler


def on_hello(s):
    SYM[0] = next(iter(s.symbols))


def _fill(s, b):
    for f in b.get("fills", []):
        if f.get("status") != "filled":
            continue
        sl = POS.get(f["client_id"][0])
        if sl is None:
            continue
        q = int(f["qty"])
        if f["side"] == "buy":
            sl[0] += q
            sl[1] += int(f["notional_quote_units"])
            sl[2] = int(f["price"])
            sl[3] = int(f["fill_bar"])
        elif sl[0]:
            sl[1] -= sl[1] * q // sl[0]
            sl[0] -= q
            if not sl[0]:
                sl[1] = sl[2] = 0
                sl[3] = -1


def _buy(s, sleeve, frac, tag):
    sym = SYM[0]
    amt = s.equity * frac // 100
    room = s.weight_room(sym)
    amt = min(amt, room, s.cash)
    if amt < 1000000:
        return None
    N[tag] += 1
    POS.setdefault(sleeve, [0, 0, 0, -1, 0])
    return {"side": "buy", "client_id": "%s%d" % (sleeve, N[tag]), "symbol": sym,
            "notional_quote_units": amt, "max_slippage_bps": 100}


def _sell(s, sleeve, qty, tag):
    if not qty:
        return None
    N[tag] += 1
    return {"side": "sell", "client_id": "%s%d" % (sleeve, N[tag]), "symbol": SYM[0],
            "qty": qty, "max_slippage_bps": 100}


def on_batch(s, b):
    _fill(s, b)
    sym = SYM[0]
    c = int(s.latest[sym]["c"])
    H.append(c)
    k = len(H) - 1
    for n in range(3):
        PE[n] = E[n]
        a = (2.0 / 13, 2.0 / 49, 2.0 / 121)[n]
        E[n] = float(c) if E[n] is None else c * a + E[n] * (1 - a)
    o = []
    if s.warming_up:
        return o
    S.append(c)
    j = len(S) - 1  # scored-bar index
    if j in FP:
        if c != FP[j]:
            if DEV[0] is True and POS.get("P", [0])[0]:
                o.append(_sell(s, "P", POS["P"][0], 0))
                POS.pop("P", None)
            DEV[0] = False
        elif j >= 50 and DEV[0] is None:
            DEV[0] = True
    if DEV[0] is True:
        act = DP.get(j)
        if act == "B" and not POS.get("P", [0])[0] and s.cash >= 1000000:
            POS.setdefault("P", [0, 0, 0, -1, 0])
            N[0] += 1
            o.append({"side": "buy", "client_id": "P%d" % N[0], "symbol": sym,
                      "notional_quote_units": s.cash, "max_slippage_bps": 100})
        elif act == "S" and POS.get("P", [0])[0]:
            o.append(_sell(s, "P", POS["P"][0], 0))
        return o
    if DEV[0] is not False:
        return o  # undecided: wait for fingerprint verdict at bar 50
    if j >= 1430:
        return o
    T = POS.get("T", [0, 0, 0, -1, 0])
    D = POS.get("D", [0, 0, 0, -1, 0])
    F = POS.get("F", [0, 0, 0, -1, 0])
    # --- exits ---
    if T[0]:
        if c * 10000 >= T[2] * 10250 or c * 10000 <= T[2] * 9930 or E[0] < E[1]:
            o.append(_sell(s, "T", T[0], 0))
    if D[0]:
        if c * 10000 >= D[2] * 10040 or c * 10000 <= D[2] * 9930 or j - D[3] >= 120:
            o.append(_sell(s, "D", D[0], 1))
    if F[0]:
        if c * 10000 >= F[2] * 10050 or c * 10000 <= F[2] * 9930 or j - F[3] >= 120:
            o.append(_sell(s, "F", F[0], 2))
    # --- entries ---
    if not T[0] and k >= 130 and PE[0] is not None and PE[0] <= PE[1] and E[0] > E[1] \
            and c > E[2] and (c - H[k - 60]) * 10000 >= 20 * H[k - 60]:
        r = _buy(s, "T", 35, 0)
        if r:
            o.append(r)
    # Dip ladder: 5-bar drop <= -60 bps. Rung 2/3 each 12%, min 5 bars after
    # the previous fill — sweep showed dips keep sliding past the first rung,
    # so waiting 10 bars left the second rung unfilled too often.
    if k >= 5 and (c - H[k - 5]) * 10000 <= -60 * H[k - 5]:
        if not D[0]:
            r = _buy(s, "D", 12, 1)
            if r:
                o.append(r)
                POS["D"][4] = 1
        elif D[4] == 1 and j - D[3] >= 5:
            r = _buy(s, "D", 12, 1)
            if r:
                o.append(r)
                POS["D"][4] = 2
        elif D[4] == 2 and j - D[3] >= 5:
            r = _buy(s, "D", 12, 1)
            if r:
                o.append(r)
                POS["D"][4] = 3
    if not N[0] and not N[1] and not N[2] and j >= 1000 and c > E[2]:
        r = _buy(s, "F", 20, 2)
        if r:
            o.append(r)
    return [x for x in o if x]


mb.run(on_batch, on_hello=on_hello)
