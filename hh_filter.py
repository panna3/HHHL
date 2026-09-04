"""higher high（HH）ベースのスクリーニング判定。

`fetchall_no_price_limit.py` から使う。ネットワークアクセスは一切しないので
単体テスト（`_test_hh.py`）から安全に import できる。

- is_fresh_higher_high : 期間高値をちょうど上抜けた銘柄（ゆるめ）
- is_second_higher_high: 上昇トレンドが「始まったばかり」の銘柄だけ。
    下落／横ばい → 安値L1 → 最初の戻り高値H1 → 押し目の高い安値L2(>L1)
    → いま H1 を初めて上抜け（＝2つ目の higher high）という形。
    すでに何段も上げている銘柄は拾わない。
"""

import numpy as np


def _clean(df):
    cols = [c for c in ('High', 'Low', 'Close') if c in df.columns]
    return df.dropna(subset=cols)


def _swing_high_indices(highs, left, right):
    """前後 left/right 本すべての高値より高い足の位置（＝山）。直近 right 本は未確定。"""
    out = []
    for i in range(left, len(highs) - right):
        w = highs[i - left:i + right + 1]
        if highs[i] == w.max() and (w == highs[i]).sum() == 1:
            out.append(i)
    return out


def _swing_low_indices(lows, left, right):
    """前後 left/right 本すべての安値より低い足の位置（＝谷）。直近 right 本は未確定。"""
    out = []
    for i in range(left, len(lows) - right):
        w = lows[i - left:i + right + 1]
        if lows[i] == w.min() and (w == lows[i]).sum() == 1:
            out.append(i)
    return out


def is_fresh_higher_high(df, breakout_within=3, min_base_bars=2, lookback=120,
                         max_extension=0.20, left=5, right=5,
                         min_breakout=0.005, min_range=0.15, verbose=True):
    """期間高値を「直近数日で初めて・意味のある幅で」上抜けた銘柄なら True（ゆるめ）。"""
    df = _clean(df)
    need = max(breakout_within + min_base_bars + 10, left + right + 5)
    if df.empty or len(df) < need:
        if verbose:
            print("Insufficient data for higher-high analysis")
        return False

    highs = df['High'].to_numpy()
    lows = df['Low'].to_numpy()
    closes = df['Close'].to_numpy()

    prior = highs[:-breakout_within]
    prior_win = prior[-lookback:] if lookback else prior
    prev_high = prior_win.max()
    age = int(prior_win[::-1].argmax())

    recent_high = highs[-breakout_within:].max()
    close_before_window = closes[-(breakout_within + 1)]
    last_close = closes[-1]

    broke_out = (recent_high > prev_high * (1 + min_breakout)
                 and close_before_window <= prev_high)
    from_base = age >= min_base_bars
    not_extended = last_close <= prev_high * (1 + max_extension)

    sl = _swing_low_indices(lows, left, right)
    higher_low = (len(sl) < 2) or (lows[sl[-1]] >= lows[sl[-2]] * 0.98)

    lo_win = lows[:-breakout_within]
    lo_win = lo_win[-lookback:] if lookback else lo_win
    base_low = lo_win.min()
    has_range = base_low > 0 and (prev_high - base_low) / base_low >= min_range

    if verbose:
        print(f"prev_high={prev_high:.2f} (age={age}), recent_high={recent_high:.2f}, "
              f"close_before={close_before_window:.2f}, last_close={last_close:.2f} | "
              f"broke_out={broke_out}, from_base={from_base}, not_extended={not_extended}, "
              f"higher_low={higher_low}, has_range={has_range}")

    return bool(broke_out and from_base and not_extended and higher_low and has_range)


def _collapse(piv):
    """連続する同種ピボットを、より極端な方に1つへまとめる。"""
    out = []
    for e in piv:
        if out and out[-1][2] == e[2]:
            if (e[2] == 'H' and e[1] >= out[-1][1]) or (e[2] == 'L' and e[1] <= out[-1][1]):
                out[-1] = e
        else:
            out.append(e)
    return out


def zigzag(highs, lows, pct=0.06, w=4):
    """山谷検出。前後 w 本より高い/低い足をスイングとし、山と谷を交互に並べ、
    隣り合うレッグの値幅が pct 未満のスイングは取り除く（＝ノイズを削る）。

    返り値: [(index, price, 'H' or 'L'), ...] を時系列順（山と谷が交互）。
    """
    n = len(highs)
    if n < 2 * w + 5:
        return []
    sh = [i for i in range(w, n - w) if highs[i] == max(highs[i - w:i + w + 1])]
    sl = [i for i in range(w, n - w) if lows[i] == min(lows[i - w:i + w + 1])]
    piv = _collapse(sorted([(i, highs[i], 'H') for i in sh]
                           + [(i, lows[i], 'L') for i in sl]))

    changed = True
    while changed and len(piv) > 3:
        changed = False
        for k in range(1, len(piv)):
            base = piv[k - 1][1]
            if base > 0 and abs(piv[k][1] - base) / base < pct:
                del piv[k]
                piv = _collapse(piv)
                changed = True
                break
    return [p for p in piv if 0 < p[0] < n - 1]


def just_crossed_first_peak(df, zz_pct, breakout_within=8, max_ext=0.07,
                            min_pullback=0.03, min_range=0.08, base_zone=0.45,
                            min_leg_bars=6, min_pull_bars=4, min_leg_pct=0.07,
                            hl_tol=0.97, verbose=False, label=''):
    """「下落 → 底 L1 → 1個目の山 H1 → 押し目 L2 → いま2個目の山が H1 を越えたばかり」。

    - ZigZag が [ …, L1, H1, L2 ] で終わる
    - L1 はその期間の最安値圏（base_near_low 以内）＝ 底からの反転初動
    - 1段目 L1→H1 は実体のある動き（8%以上・8本以上）、押し目 L2 も本物（3%以上・5本以上）
    - L1 以降の山は H1 ただ1つ（＝いま作っているのが「2個目」）
    - いま H1 を上抜けたばかり（+max_ext 以内、少し前は下）
    - ZigZag がノイズだらけ（平均スイング8本未満）でない
    """
    df = _clean(df)
    if df is None or len(df) < 40:
        if verbose:
            print(f"  {label}: too short")
        return False
    highs = df['High'].to_numpy()
    lows = df['Low'].to_numpy()
    closes = df['Close'].to_numpy()
    n = len(highs)

    piv = zigzag(highs, lows, zz_pct)
    r = []
    H1 = None
    if len(piv) > n / 8:
        r.append(f"too noisy ({len(piv)} pivots / {n} bars)")
    elif len(piv) < 3 or piv[-1][2] != 'L' or piv[-2][2] != 'H' or piv[-3][2] != 'L':
        r.append("pattern != [L1, H1, L2]")
    else:
        L1_i, L1, _ = piv[-3]
        H1_i, H1, _ = piv[-2]
        L2_i, L2, _ = piv[-1]
        recent_high = highs[-breakout_within:].max()
        close_before = closes[-(breakout_within + 1)]
        last_close = closes[-1]
        win_low, win_high = lows.min(), highs.max()

        peaks_since_L1 = [p for p in piv if p[0] >= L1_i and p[2] == 'H']

        # L1 はその期間レンジの下側 base_zone に入っている（ベース／反転初動）
        if not (win_high > win_low and
                L1 <= win_low + base_zone * (win_high - win_low)):
            r.append(f"L1 not in lower zone (L1={L1:.2f})")
        if not (L2 >= L1 * hl_tol):
            r.append("lower low")
        if len(peaks_since_L1) != 1:
            r.append(f"{len(peaks_since_L1)} peaks since L1")
        if not (H1_i - L1_i >= min_leg_bars and (H1 - L1) / L1 >= min_leg_pct):
            r.append("1st leg too small/short")
        if not (L2_i - H1_i >= min_pull_bars and L2 <= H1 * (1 - min_pullback)):
            r.append("pullback too small/short")
        if not (last_close >= H1 and recent_high > H1):
            r.append("2nd peak not above H1 yet")
        elif close_before > H1 * 1.03:
            r.append("crossed H1 a while ago")
        if last_close > H1 * (1 + max_ext):
            r.append(f"+{last_close / H1 - 1:.0%} past H1 (too far)")
        pre = highs[L2_i + 1:n - breakout_within]
        if pre.size and pre.max() > H1:
            r.append("crossed H1 earlier")
        if not (win_low > 0 and (highs.max() - win_low) / win_low >= min_range):
            r.append("range small")

    ok = not r
    if verbose:
        h = f"{H1:.2f}" if H1 is not None else "-"
        print(f"  {label}: H1={h} last={closes[-1]:.2f} piv={len(piv)} "
              f"| {'OK' if ok else '; '.join(r)}")
    return ok


def _resample_w(df):
    """日足を週足に再サンプリング（本数が多ければ月足）。"""
    if df is None or df.empty:
        return None
    rule = 'ME' if len(df) > 8 * 250 else 'W'
    agg = {'Open': 'first', 'High': 'max', 'Low': 'min', 'Close': 'last'}
    out = df[['Open', 'High', 'Low', 'Close']].resample(rule).agg(agg).dropna()
    return out if len(out) >= 20 else None


def is_second_higher_high(df, df_full=None, require_all=True, verbose=True):
    """1年の日足チャートで「底（横ばい/W底OK）→ 山H1 → 押し目 → いま H1 を上抜け」
    の形なら True。higher low は必須でない（下が同じラインでも可）。

    require_all=True かつ df_full があれば、全期間チャートでも天井圏でない
    （＝大局でも上がり始め〜途中）ことを要求する。
    """
    df = _clean(df)
    if df is None or len(df) < 90:
        if verbose:
            print("Insufficient data")
        return False

    # メイン: 1年の日足チャート全体で判定
    ok = just_crossed_first_peak(df, zz_pct=0.06, breakout_within=10,
                                 min_leg_bars=8, min_pull_bars=4, min_leg_pct=0.10,
                                 min_pullback=0.04, min_range=0.10,
                                 base_zone=0.85, hl_tol=0.90, max_ext=0.08,
                                 verbose=verbose, label='1Y ')

    # 全期間チャートで「もう天井圏まで上がりきっていない」ことを確認
    if ok and df_full is not None:
        import numpy as np
        w = _resample_w(_clean(df_full))
        if w is None:
            if verbose:
                print("  ALL: not enough history")
            ok = not require_all
        else:
            wc = w['Close'].to_numpy()
            lo = float(np.percentile(w['Low'].to_numpy(), 2))
            hi = float(np.percentile(w['High'].to_numpy(), 98))
            pos = (wc[-1] - lo) / (hi - lo) if hi > lo else 1.0
            if require_all and pos > 0.85:
                if verbose:
                    print(f"  ALL: near all-time high (pos={pos:.0%})")
                ok = False
            elif not require_all and pos < 0.05:
                if verbose:
                    print(f"  ALL: deep long-term downtrend (pos={pos:.0%})")
                ok = False
            elif verbose:
                print(f"  ALL: pos={pos:.0%} OK")

    if verbose:
        print(f"  => {'PASS' if ok else 'no'}")
    return bool(ok)
