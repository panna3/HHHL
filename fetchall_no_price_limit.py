"""NYSE / NASDAQ 普通株から「higher high をちょうど付けたところ」の銘柄を抽出し、
インタラクティブなローソク足チャート付きの HTML レポートを生成する。

fetchall.py からの主な変更:
  - 価格レンジによる絞り込みを撤廃（fetchall.py の max_price）
  - トレンド判定を hh_filter.is_second_higher_high に置き換え（上昇開始直後だけ拾う）
  - 事前フィルタで NYSE / NASDAQ の Common Stock のみに限定
  - 銘柄ごとの情報取得を Finnhub → yfinance に変更（Finnhub はシンボル一覧の1回だけ）
  - チャートを matplotlib 静止画 → Plotly インタラクティブ（ズーム / 別ウィンドウ拡大）
"""

import os
import sys
import time
import datetime
import webbrowser

# Windowsコンソール（cp932）だと海外企業の説明文などで UnicodeEncodeError になるため
# 標準出力を UTF-8 に切り替える（Python 3.7+）
try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except (AttributeError, ValueError):
    pass

import requests
import pandas as pd
import yfinance as yf

from hh_filter import is_second_higher_high

try:
    from config import FINNHUB_API_KEY
except ImportError:
    FINNHUB_API_KEY = None
if not FINNHUB_API_KEY:
    raise ValueError("config.py に FINNHUB_API_KEY を設定してください")

# ------------------------------ 設定 ------------------------------------------
SYMBOLS_LIMIT = None         # None = NYSE/NASDAQ 全普通株をスキャン。数値にすると先頭 N 件だけ（テスト用）
MAX_YEARS_SINCE_IPO = 100    # IPO からこの年数を超える銘柄は除外（100=実質オフ。新規上場に絞るなら小さく）
MIN_BARS = 75                # 日足がこの本数未満の銘柄は判定対象外
MAX_RESULTS = 60             # レポートに載せる最大銘柄数（ブラウザ保護）
YF_PACING_SEC = 0.3          # yfinance 連続アクセスの間隔（Yahoo への礼儀）
BATCH_SIZE = 50              # 日足一括ダウンロードのチャンクサイズ

RESULT_FOLDER = os.path.join(os.path.dirname(__file__), "result")
os.makedirs(RESULT_FOLDER, exist_ok=True)


SCAN_JAPAN = True            # 東証銘柄も対象に含める
JP_TICKERS_FILE = os.path.join(os.path.dirname(__file__), "jp_tickers.txt")


# ------------------------ 銘柄ユニバースの取得 -------------------------------
def fetch_universe():
    """NYSE/NASDAQ 普通株（Finnhub）＋（SCAN_JAPAN なら）東証銘柄を返す。"""
    url = f'https://finnhub.io/api/v1/stock/symbol?exchange=US&token={FINNHUB_API_KEY}'
    resp = requests.get(url, timeout=30)
    if resp.status_code != 200:
        raise RuntimeError(f"Finnhub symbol 取得失敗: HTTP {resp.status_code}")
    stocks = resp.json()
    allowed = {'XNYS', 'XNAS'}
    us = sorted({s['symbol'] for s in stocks
                 if s.get('mic') in allowed and s.get('type') == 'Common Stock' and s.get('symbol')})
    print(f"US: {len(stocks)} -> {len(us)} (NYSE/NASDAQ common stock)")

    jp = []
    if SCAN_JAPAN:
        if os.path.exists(JP_TICKERS_FILE):
            jp = [l.strip() for l in open(JP_TICKERS_FILE, encoding='utf-8') if l.strip()]
            print(f"JP: {len(jp)} tickers (from cache {os.path.basename(JP_TICKERS_FILE)})")
        else:
            # 初回のみ: 4桁コード 1300-9999 を総当たり。実在するものだけ後で残る
            jp = [f"{c}.T" for c in range(1300, 10000)]
            print(f"JP: brute-forcing {len(jp)} candidate codes (first run — slow; result cached)")
    return us + jp


def save_jp_tickers(valid):
    """実在が確認できた東証ティッカーをキャッシュに保存（次回は総当たり不要）。"""
    valid = sorted(t for t in valid if t.endswith('.T'))
    if valid:
        with open(JP_TICKERS_FILE, "w", encoding='utf-8') as f:
            f.write("\n".join(valid))
        print(f"saved {len(valid)} JP tickers to {os.path.basename(JP_TICKERS_FILE)}")


def is_jp(ticker):
    return ticker.endswith('.T')


# ------------------------ yfinance ヘルパ ------------------------------------
def _yf(sym):
    # 東証(.T)はそのまま。US の BRK.B / AGM.A は Yahoo だと "-" 区切り
    if sym.endswith('.T'):
        return sym
    return sym.replace('.', '-')


_OHLC = ['Open', 'High', 'Low', 'Close']


def _clean(df):
    """OHLC が欠損した行（yfinance が返す当日ぶんの空バー等）を除く。"""
    if df is None or df.empty:
        return None
    if not set(_OHLC).issubset(df.columns):
        return None
    df = df.dropna(subset=_OHLC)
    return df if not df.empty else None


def download_daily_batch(symbols):
    """日足1年を一括ダウンロードして {symbol: DataFrame} を返す。"""
    out = {}
    for start in range(0, len(symbols), BATCH_SIZE):
        chunk = symbols[start:start + BATCH_SIZE]
        ymap = {_yf(s): s for s in chunk}
        try:
            data = yf.download(list(ymap), period='1y', interval='1d', group_by='ticker',
                               auto_adjust=True, threads=True, progress=False)
        except Exception as e:
            print(f"batch download failed ({chunk[0]}..): {e}")
            data = None

        for ysym, sym in ymap.items():
            df = None
            try:
                if data is not None and len(ymap) > 1 and ysym in data.columns.get_level_values(0):
                    df = data[ysym]
                elif data is not None and len(ymap) == 1:
                    df = data
            except Exception:
                df = None
            out[sym] = _clean(df)
        print(f"  daily batch {start + len(chunk)}/{len(symbols)}")
        time.sleep(YF_PACING_SEC)
    return out


def safe_info(symbol):
    try:
        return yf.Ticker(_yf(symbol)).info or {}
    except Exception as e:
        print(f"info fetch failed for {symbol}: {e}")
        return {}


def jp_profile(ticker):
    """東証銘柄の日本語プロフィール（社名・業種・特色）を finance.yahoo.co.jp から取得。"""
    import re
    code = ticker.split('.')[0]
    out = {'name': None, 'sector': None, 'desc': None}
    try:
        r = requests.get(f'https://finance.yahoo.co.jp/quote/{code}.T/profile',
                         headers={'User-Agent': 'Mozilla/5.0'}, timeout=15)
        txt = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', r.text))
        m = re.search(r'【特色】\s*(.{10,260}?)\s*(?:【|連結事業|企業情報|$)', txt)
        if m:
            out['desc'] = m.group(1).strip()
        m = re.search(r'業種分類\s*([^\s英]{2,20})', txt)
        if m:
            out['sector'] = m.group(1).strip()
        m = re.search(r'<title>\s*([^｜|<]+?)【', r.text)
        if m:
            out['name'] = m.group(1).strip()
    except Exception as e:
        print(f"jp_profile failed for {ticker}: {e}")
    return out


def ipo_date_from_info(info):
    raw = info.get('firstTradeDateEpochUtc') or info.get('firstTradeDateMilliseconds')
    if not raw:
        return None
    try:
        ts = raw / 1000 if raw > 1e11 else raw
        return datetime.datetime.fromtimestamp(ts)
    except Exception:
        return None


def history(symbol, period, interval):
    try:
        df = yf.Ticker(_yf(symbol)).history(period=period, interval=interval, auto_adjust=True)
        return _clean(df)
    except Exception as e:
        print(f"{interval} history failed for {symbol}: {e}")
        return None


# ------------------------ Plotly チャート -----------------------------------
# 方針: 各チャートは初期表示は小さく静止画（staticPlot）。クリックで全幅に拡大し
# 操作可能に。描画はスクロールで画面に入ったときに遅延実行（大量銘柄でも重くならない）。
def _fig_json(tf_df, title, intraday=False):
    import plotly.graph_objects as go

    if tf_df is None or tf_df.empty:
        return None
    fig = go.Figure(data=[go.Candlestick(
        x=tf_df.index,
        open=tf_df['Open'], high=tf_df['High'], low=tf_df['Low'], close=tf_df['Close'],
        increasing_line_color='#d32f2f', increasing_fillcolor='#d32f2f',   # 陽線=赤
        decreasing_line_color='#1565c0', decreasing_fillcolor='#1565c0',   # 陰線=青
        line_width=1, whiskerwidth=0.4, name='',
    )])
    fig.update_layout(
        title=dict(text=title, x=0.02, y=0.97, font=dict(size=12)),
        margin=dict(l=44, r=10, t=26, b=22),
        xaxis_rangeslider_visible=False,
        yaxis=dict(side='right', tickformat=',.2f'),
        showlegend=False, plot_bgcolor='white', paper_bgcolor='white', font=dict(size=10),
    )
    # 週末を詰める rangebreak は「日足以下」のときだけ。週足/月足は足がだいたい
    # 日曜付けになるため、これを入れると全ローソクが土〜月の穴に落ちて消えてしまう。
    breaks = []
    try:
        med_gap = pd.Series(tf_df.index).diff().dt.total_seconds().median() / 86400
    except Exception:
        med_gap = 1.0
    if med_gap is not None and med_gap <= 2.5:
        breaks.append(dict(bounds=['sat', 'mon']))
    if intraday:
        breaks.append(dict(bounds=[16, 9.5], pattern='hour'))  # 時間外を詰める（米国東部）
    fig.update_xaxes(showgrid=True, gridcolor='#eef1f4',
                     rangebreaks=breaks if breaks else None)
    fig.update_yaxes(showgrid=True, gridcolor='#eef1f4')
    # <script type="application/json"> 内で "</script" が閉じタグ扱いされないように
    return fig.to_json().replace('</', '<\\/')


def _resample_ohlc(df, rule):
    """日足 DataFrame を週足/月足などに再サンプリング。"""
    if df is None or df.empty:
        return df
    agg = {'Open': 'first', 'High': 'max', 'Low': 'min', 'Close': 'last'}
    out = df[['Open', 'High', 'Low', 'Close']].resample(rule).agg(agg).dropna()
    return out


def build_stock_charts_html(daily_1y_df, ticker):
    """1銘柄につきチャート1枚。楽天証券と同じく「日足 / 週足 / 月足」の足種タブ。

    - 日足: 直近1年ぶんの日足（初期表示）
    - 週足: 直近5年ぶんを週足に
    - 月足: 上場来すべてを月足に
    どれもドラッグでズーム、左へパンすればさらに過去も見られる。
    """
    dmax = history(ticker, 'max', '1d')
    if dmax is None or dmax.empty:
        dmax = daily_1y_df
    if dmax is None or dmax.empty:
        return '<div class="cbox nodata">No Data</div>'
    dmax = dmax.sort_index()

    def frame(key, label, df):
        if df is None or len(df) < 8:
            return None
        return (key, label, _fig_json(df, f'{ticker}  {label}'))

    # 日足=直近90本(約4ヶ月/ローソクが読める本数)、週足=直近2.5年、月足=上場来
    daily = dmax.tail(90)
    wk_src = dmax[dmax.index >= dmax.index[-1] - pd.Timedelta(days=int(2.5 * 366))]
    weekly = _resample_ohlc(wk_src, 'W')
    monthly = _resample_ohlc(dmax, 'ME')

    frames = [f for f in (
        frame('d', '日足', daily),
        frame('w', '週足', weekly),
        frame('m', '月足', monthly),
    ) if f is not None and f[2] is not None]
    if not frames:
        return '<div class="cbox nodata">No Data</div>'

    pid = f'p_{ticker}'
    keys = [k for k, _, _ in frames]
    default_key = 'd' if 'd' in keys else keys[0]   # 初期表示は日足
    default_json = f'j_{ticker}_{default_key}'
    tabs = ''.join(
        f'<button class="tab{" active" if k == default_key else ""}" '
        f'onclick="showTf(this,&quot;{pid}&quot;,&quot;j_{ticker}_{k}&quot;)">{label}</button>'
        for k, label, _ in frames
    )
    jsons = ''.join(
        f'<script type="application/json" id="j_{ticker}_{k}">{j}</script>'
        for k, _, j in frames
    )
    return (f'<div class="chart-card">'
            f'<div class="tabs">{tabs}<span class="hint">クリックで拡大／縮小</span></div>'
            f'<div class="cplot" id="{pid}" data-def="{default_json}" '
            f'onclick="toggleBig(this)"></div>'
            f'{jsons}</div>')


# ------------------------ スクリーニング本体 --------------------------------
def screen(symbols):
    """HH ブレイク直後の銘柄を抽出。日足は一括DL、詳細情報は通過銘柄だけ取得。"""
    daily_map = download_daily_batch(symbols)
    save_jp_tickers([s for s, v in daily_map.items() if v is not None])
    cutoff = datetime.datetime.now() - datetime.timedelta(days=365 * MAX_YEARS_SINCE_IPO)
    results = []

    for sym in symbols:
        df = daily_map.get(sym)
        if df is None or len(df) < MIN_BARS:
            continue
        df = df.sort_index()
        # 1段階目: 1年データで 3ヶ月＋1年 の両方が higher high 構造か
        if not is_second_higher_high(df, verbose=False):
            continue
        # 2段階目: 通過分だけ上場来の日足を取り、「全期間」でも higher high を要求
        full = history(sym, 'max', '1d')
        time.sleep(YF_PACING_SEC)
        if not is_second_higher_high(df, df_full=full, verbose=True):
            print(f"{sym}: not confirmed on all timeframes")
            continue

        # ここまで来た銘柄だけ詳細情報を取得（.info は重いので通過分のみ）
        info = safe_info(sym)
        time.sleep(YF_PACING_SEC)
        ipo = ipo_date_from_info(info)
        if ipo and ipo < cutoff:
            print(f"{sym}: excluded, IPO {ipo.date()} older than {MAX_YEARS_SINCE_IPO}y")
            continue

        name = info.get('longName') or info.get('shortName') or sym
        sector = info.get('sector', 'N/A')
        desc = info.get('longBusinessSummary', 'N/A')
        if is_jp(sym):                       # 東証銘柄は日本語プロフィールで上書き
            jp = jp_profile(sym)
            time.sleep(YF_PACING_SEC)
            name = jp['name'] or name
            sector = jp['sector'] or sector
            desc = jp['desc'] or desc

        px = round(float(df['Close'].iloc[-1]), 2)
        results.append({
            'ticker': sym,
            'companyName': name,
            'sector': sector,
            'ipoDate': ipo.strftime('%Y-%m-%d') if ipo else 'N/A',
            'description': desc,
            'price': (f"¥{px:,.0f}" if is_jp(sym) else f"${px:,.2f}"),
            'daily_df': df,
        })
        print(f"*** {sym} PASSED ***")

    return results


# ------------------------ HTML レポート -------------------------------------
def build_report(results, path):
    import plotly.offline as pyo
    # "</script" がバンドル内にあると閉じタグ扱いされるためエスケープ
    plotly_js = pyo.get_plotlyjs().replace('</script', '<\\/script')

    generated = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
    head = """<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Stock Report</title>
<style>
    body { font-family: Arial, "Hiragino Sans", "Meiryo", sans-serif; background:#f4f7f9; color:#333; padding:24px; margin:0; }
    .report-header { text-align:center; margin-bottom:28px; background:#fff; padding:24px; border-radius:15px; box-shadow:0 4px 15px rgba(0,0,0,.05); border-top:8px solid #1a73e8; }
    .report-header h1 { font-size:2em; color:#1a73e8; margin:0; letter-spacing:2px; }
    .report-header p { color:#999; font-size:.85em; margin:8px 0 0; }
    .stock-item { background:#fff; padding:22px; margin:0 auto 28px; max-width:1400px; border-radius:16px; box-shadow:0 8px 20px rgba(0,0,0,.07); border:1px solid #e1e4e8; }
    h2 { color:#1a73e8; font-size:1.5em; margin:0 0 6px; border-bottom:2px solid #f0f2f5; padding-bottom:6px; }
    .meta-info { font-size:13px; color:#777; margin-bottom:12px; }
    .description-box { background:#f8f9fa; padding:14px; margin:10px 0 16px; line-height:1.6; font-size:13px; color:#555; border-radius:10px; max-height:5.2em; overflow:hidden; }
    .chart-card { margin-top:10px; }
    .tabs { display:flex; flex-wrap:wrap; gap:6px; margin-bottom:8px; align-items:center; }
    .tab { font-size:13px; padding:5px 14px; border:1px solid #d0d7de; background:#f6f8fa; color:#333;
           border-radius:6px; cursor:pointer; }
    .tab.active { background:#1a73e8; color:#fff; border-color:#1a73e8; }
    .hint { font-size:11px; color:#999; margin-left:6px; }
    .cplot { width:100%; height:480px; cursor:zoom-in; }
    .chart-card.big .cplot { height:78vh; cursor:zoom-out; }
    .cbox.nodata { padding:30px; text-align:center; color:#aaa; font-size:13px; }
</style>
<script id="plotly-lib">%PLOTLY_JS%</script>
<script>
    var PLOT_CFG = {scrollZoom:false, responsive:true, displaylogo:false,
                    modeBarButtonsToRemove:['select2d','lasso2d','autoScale2d']};

    function renderTf(plotEl, jsonId){
        var raw = document.getElementById(jsonId);
        if(!raw || !plotEl) return;
        var fig = JSON.parse(raw.textContent);
        fig.layout = fig.layout || {};
        fig.layout.autosize = true; fig.layout.height = null;
        Plotly.react(plotEl, fig.data, fig.layout, PLOT_CFG);
        plotEl.dataset.cur = jsonId;
    }

    function showTf(btn, plotId, jsonId){
        var tabs = btn.parentNode.querySelectorAll('.tab');
        for (var i = 0; i < tabs.length; i++) tabs[i].classList.remove('active');
        btn.classList.add('active');
        renderTf(document.getElementById(plotId), jsonId);
    }

    // チャートをクリックで拡大／縮小
    function toggleBig(plotEl){
        var card = plotEl.closest('.chart-card');
        card.classList.toggle('big');
        setTimeout(function(){ Plotly.Plots.resize(plotEl); }, 30);
    }

    // 画面に入ったチャートだけ描画（大量銘柄でも軽い）
    document.addEventListener('DOMContentLoaded', function(){
        var io = new IntersectionObserver(function(entries){
            entries.forEach(function(e){
                if(e.isIntersecting){
                    var plotEl = e.target;
                    if(!plotEl.dataset.cur) renderTf(plotEl, plotEl.dataset.def);
                    io.unobserve(e.target);
                }
            });
        }, {rootMargin: '400px'});
        document.querySelectorAll('.cplot').forEach(function(p){ io.observe(p); });
    });
</script>
</head>
<body>
<div class="report-header">
    <h1>MARKET SCANNER PRO</h1>
    <p>%GENERATED% &middot; %COUNT% 銘柄 &middot; タブで期間切り替え</p>
</div>
<div class="stock-list">
""".replace("%PLOTLY_JS%", plotly_js).replace("%GENERATED%", generated).replace("%COUNT%", str(len(results)))

    body = ""
    for r in results:
        charts = build_stock_charts_html(r['daily_df'], r['ticker'])
        body += f"""
    <div class="stock-item">
        <h2>{r['companyName']} ({r['ticker']})</h2>
        <div class="meta-info">Sector: {r['sector']} | IPO: {r['ipoDate']} | Price: {r['price']}</div>
        <div class="description-box">{r['description']}</div>
        {charts}
    </div>
"""
    if not results:
        body = '<p style="text-align:center;color:#999;">該当銘柄なし</p>'

    with open(path, "w", encoding="utf-8") as f:
        f.write(head + body + "\n</div>\n</body>\n</html>\n")
    print(f"HTML report saved at {path}")


# ------------------------------ main ---------------------------------------
CACHE_PATH = os.path.join(RESULT_FOLDER, "_last_scan.pkl")


def main(report_only=False):
    import pickle

    if report_only and os.path.exists(CACHE_PATH):
        with open(CACHE_PATH, "rb") as f:
            results = pickle.load(f)
        print(f"Loaded {len(results)} cached result(s) from {CACHE_PATH}")
    else:
        universe = fetch_universe()
        targets = universe if not SYMBOLS_LIMIT else universe[:SYMBOLS_LIMIT]
        print(f"Scanning {len(targets)} symbols...")
        results = screen(targets)
        print(f"\n{len(results)} symbol(s) passed: {[r['ticker'] for r in results]}")
        with open(CACHE_PATH, "wb") as f:
            pickle.dump(results, f)

    if len(results) > MAX_RESULTS:
        print(f"(レポートは先頭 {MAX_RESULTS} 件のみ表示)")
        results = results[:MAX_RESULTS]

    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(RESULT_FOLDER, f"stock_report_{timestamp}.html")
    build_report(results, path)
    webbrowser.open(f"file://{path}")


if __name__ == "__main__":
    # `python fetchall_no_price_limit.py report` で直近スキャン結果からレポートだけ再生成
    main(report_only=(len(sys.argv) > 1 and sys.argv[1] == "report"))
