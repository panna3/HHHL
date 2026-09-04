import numpy as np
import pandas as pd

from hh_filter import is_fresh_higher_high, is_second_higher_high, just_crossed_first_peak, zigzag  # noqa


def mk(highs, lows=None, closes=None):
    highs = np.asarray(highs, dtype=float)
    lows = np.asarray(lows, dtype=float) if lows is not None else highs - 1.0
    closes = np.asarray(closes, dtype=float) if closes is not None else highs - 0.3
    idx = pd.date_range("2024-01-01", periods=len(highs), freq="D")
    return pd.DataFrame({"Open": closes, "High": highs, "Low": lows, "Close": closes}, index=idx)


def seg(a, b, k):
    return list(np.linspace(a, b, k))


# 下落 → 安値 → 1個目の山H1 → 押し目L2 → いま2個目の山がH1を越えたばかり
def jc_just_crossed():
    h = seg(150, 100, 50) + seg(100, 122, 25) + seg(122, 110, 18) + seg(110, 125, 6)
    return mk(h)


# まだH1に届いていない
def jc_not_yet():
    h = seg(150, 100, 50) + seg(100, 122, 25) + seg(122, 110, 18) + seg(110, 118, 6)
    return mk(h)


# H1を大きく越えて走ってしまった（上がりきり）
def jc_ran_away():
    h = seg(150, 100, 50) + seg(100, 122, 25) + seg(122, 110, 18) + seg(110, 150, 10)
    return mk(h)


# 何段も上げている（山が何個も）→ 直近ZigZagが[H1,L2]で終わらない or 押し目が浅い
def jc_many_peaks():
    h = seg(50, 45, 15)
    h += seg(45, 60, 10) + seg(60, 55, 6)
    h += seg(55, 75, 10) + seg(75, 70, 6)
    h += seg(70, 92, 10) + seg(92, 88, 6)
    h += seg(88, 110, 8)
    return mk(h)


# 押し目が浅すぎ（横ばいから抜けただけ、下げてない）
def jc_shallow():
    h = seg(150, 100, 50) + seg(100, 122, 25) + seg(122, 120, 12) + seg(120, 125, 6)
    return mk(h)


CASES = [
    ("jc:just_crossed", just_crossed_first_peak, jc_just_crossed(), True),
    ("jc:not_yet", just_crossed_first_peak, jc_not_yet(), False),
    ("jc:ran_away", just_crossed_first_peak, jc_ran_away(), False),
    ("jc:many_peaks", just_crossed_first_peak, jc_many_peaks(), False),
    ("jc:shallow", just_crossed_first_peak, jc_shallow(), False),
]

fails = 0
for name, fn, df, expect in CASES:
    got = bool(fn(df, zz_pct=0.05, verbose=True, label=name))
    ok = got == expect
    fails += not ok
    print(f"{name:20s} expect={expect!s:5s} got={got!s:5s} {'OK' if ok else 'FAIL'}\n")

print("ALL OK" if not fails else f"{fails} FAILED")
