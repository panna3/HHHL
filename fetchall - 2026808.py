import os
import requests
import pandas as pd
import yfinance as yf
import matplotlib.pyplot as plt
import datetime
from io import BytesIO
import base64
import webbrowser
import mplfinance as mpf

# Import the user's API keys from config.py
try:
    from config import FINNHUB_API_KEY #, FMP_API_KEY
except ImportError:
    FINNHUB_API_KEY = None
    # FMP_API_KEY = None

# Ensure the API keys are provided
if not FINNHUB_API_KEY:
    raise ValueError("Please provide your Finnhub API key in config.py")
# if not FMP_API_KEY:
#     raise ValueError("Please provide your Financial Modeling Prep API key in config.py")

# Define the limit for the number of symbols to process
SYMBOLS_LIMIT = 50

# Define criteria
sectors = []
max_price = 100
min_listing_date = datetime.datetime.now() - datetime.timedelta(days=365*30)

# Define the path for the result folder
result_folder = os.path.join(os.path.dirname(__file__), "result")
os.makedirs(result_folder, exist_ok=True)

# Initialize list to store data for HTML report
html_data = []

# Function to fetch stock data
# def fetch_stock_data(ticker):
#     stock = yf.Ticker(ticker)
#     return stock.history(period="max")
# def fetch_stock_data(ticker):
#     url = f"https://financialmodelingprep.com/api/v3/historical-price-full/{ticker}?apikey={FMP_API_KEY}&serietype=line"
#     response = requests.get(url)
#     if response.status_code == 200:
#         data = response.json()
#         if "historical" in data:
#             df = pd.DataFrame(data["historical"])
#             df["date"] = pd.to_datetime(df["date"])
#             df.set_index("date", inplace=True)
#             df.sort_index(inplace=True)
#             df.rename(columns={"close": "Close", "high": "High", "low": "Low"}, inplace=True)  # match yfinance column names
#             return df
#         else:
#             print(f"No historical data for {ticker}")
#     else:
#         print(f"Error fetching historical data for {ticker}: {response.status_code}")
#     return pd.DataFrame()
def fetch_stock_data(ticker):
    # FMP経由ではなく yfinance を使用する（無料・無制限に近いため）
    try:
        stock = yf.Ticker(ticker)
        # 直近1年分のデータを取得
        df = stock.history(period="1y")
        if not df.empty:
            # 判定ロジックに合わせてインデックスをソート
            df.sort_index(inplace=True)
            # カラム名を統一（yfinanceは最初からClose, High, Lowの大文字）
            return df
        else:
            print(f"No data for {ticker} via yfinance")
    except Exception as e:
        print(f"Error fetching {ticker}: {e}")
    return pd.DataFrame()

# Function to identify uptrend over the last month
def is_uptrend(df):
    if df.empty or len(df) < 30:
        print("Insufficient data for uptrend analysis")
        return False

    df['High_diff'] = df['High'].diff()
    df['Low_diff'] = df['Low'].diff()
    print(f"High differences:", df['High_diff'].tail(30))
    print(f"Low differences:", df['Low_diff'].tail(30))

    higher_highs = df['High_diff'] > 0
    higher_lows = df['Low_diff'] > 0
    print(f"Higher highs:", higher_highs.tail(30))
    print(f"Higher lows:", higher_lows.tail(30))

    return higher_highs.tail(30).sum() >= 2 and higher_lows.tail(30).sum() >= 2

# Function to generate base64 encoded image from matplotlib figure
def generate_base64_image(fig):
    buf = BytesIO()
    fig.savefig(buf, format='png')
    buf.seek(0)
    base64_image = base64.b64encode(buf.read()).decode('utf-8')
    buf.close()
    return base64_image

# Function to create and encode stock data graph
def create_encoded_stock_graph(df, ticker, exchange):
    # 日本の証券会社スタイル
    mc = mpf.make_marketcolors(up='red', down='blue', edge='inherit', wick='inherit', volume='inherit')
    # タイトルやラベルのフォントサイズを適切に設定
    s  = mpf.make_mpf_style(marketcolors=mc, gridstyle=':', y_on_right=True, base_mpf_style='charles')

    timeframes = [
        ('Daily (1Y)', '1y', '1d'),
        ('Weekly (5Y)', '5y', '1wk'),
        ('Monthly (ALL)', 'max', '1mo')
    ]
    
    # 3/2（1.5倍）を意識した横長サイズ
    fig, axes = plt.subplots(1, 3, figsize=(24, 5), dpi=100)
    stock = yf.Ticker(ticker)

    for i, (label, prd, itv) in enumerate(timeframes):
        tf_df = stock.history(period=prd, interval=itv)
        if not tf_df.empty:
            # プロット時の引数を調整して見やすく
            mpf.plot(tf_df, type='candle', ax=axes[i], style=s, 
                     datetime_format='%Y/%m', 
                     xrotation=20, # 角度を浅くして読みやすく
                     tight_layout=True, 
                     show_nontrading=False)
            
            # フォントサイズを下げて、チャート領域を広く確保
            axes[i].set_title(label, fontsize=14, fontweight='bold')
            axes[i].tick_params(labelsize=10) # 目盛りを少し小さく
        else:
            axes[i].text(0.5, 0.5, 'No Data', ha='center')

    plt.subplots_adjust(wspace=0.2, bottom=0.15) # グラフ間の隙間を確保
    
    buf = BytesIO()
    # 修正ポイント：dpiを上げすぎず、保存時の品質を安定させる
    plt.savefig(buf, format='png', bbox_inches='tight', dpi=100)
    base64_image = base64.b64encode(buf.getvalue()).decode('utf-8')
    plt.close(fig)
    return base64_image

# Function to fetch additional company details from FMP
def fetch_company_details(ticker):
    try:
        yt = yf.Ticker(ticker)
        info = yt.info
        
        # yfinanceからIPO日（最初の取引日）を取得する
        # yfinanceでは 'firstTradeDateEpochUtc' などに格納されています
        import datetime
        raw_date = info.get('firstTradeDateEpochUtc')
        if raw_date:
            # 形式を「YYYY-MM-DD」の読みやすい形に変換
            ipo_date = datetime.datetime.fromtimestamp(raw_date).strftime('%Y-%m-%d')
        else:
            # 取れない場合は空欄にする
            ipo_date = 'N/A'

        return {
            'companyName': info.get('longName', 'N/A'),
            'sector': info.get('sector', 'N/A'),
            'website': info.get('website', 'N/A'),
            'description': info.get('longBusinessSummary', 'N/A'),
            'ipoDate': ipo_date  # ここで正しい日付を返します
        }
    except Exception as e:
        print(f"Error fetching details for {ticker}: {e}")
        return {}
        
# Function to filter stocks based on criteria
def filter_stocks(limit=SYMBOLS_LIMIT):
    filtered_stocks = []

    url = f'https://finnhub.io/api/v1/stock/symbol?exchange=US&token={FINNHUB_API_KEY}'
    response = requests.get(url)
    print(f"Response status code: {response.status_code}")
    print(f"Response content: {response.content.decode('utf-8')}")

    if response.status_code != 200:
        print("Error fetching stock symbols")
        return []

    try:
        stocks = response.json()
        print(f"Parsed JSON type: {type(stocks)}")
        print(f"Parsed JSON: {stocks[:5]}")  # Print only the first 5 items for brevity
    except ValueError as e:
        print(f"Error parsing JSON: {e}")
        return []

    if not isinstance(stocks, list):
        print("Error: Expected a list of stocks")
        return []

    for i, stock in enumerate(stocks):
        if i >= limit:
            break

        symbol = stock.get('symbol')
        description = stock.get('description')

        # Get company profile to check sector and IPO date
        profile_url = f'https://finnhub.io/api/v1/stock/profile2?symbol={symbol}&token={FINNHUB_API_KEY}'
        profile_response = requests.get(profile_url)
        profile = profile_response.json()
        print(f"Profile for {symbol}: {profile}")

        if not profile:
            continue

        #ipo_date_str = profile.get('ipo', None)
        ipo_date_str = profile.get('ipo', 'N/A')
        sector = profile.get('finnhubIndustry', None)
        exchange = profile.get('exchange', 'UNKNOWN')
        current_price_url = f'https://finnhub.io/api/v1/quote?symbol={symbol}&token={FINNHUB_API_KEY}'
        current_price_response = requests.get(current_price_url)
        current_price = current_price_response.json().get('c', 0)

        print(f"Symbol: {symbol}, Sector: {sector}, Exchange: {exchange}, IPO Date: {ipo_date_str}, Current Price: {current_price}")

        if ipo_date_str is None:
            print(f"Excluded {symbol} because IPO date is missing.")
            continue

        if current_price == 0:
            print(f"Excluded {symbol} because current price is 0.")
            continue

        if current_price > max_price:
            print(f"Excluded {symbol} because current price {current_price} exceeds max price {max_price}.")
            continue

        try:
            ipo_date = datetime.datetime.strptime(ipo_date_str, '%Y-%m-%d')
        except ValueError:
            print(f"Invalid IPO date format for {symbol}: {ipo_date_str}")
            continue

        if ipo_date <= min_listing_date:
            print(f"Excluded {symbol} because IPO date {ipo_date} is before minimum listing date {min_listing_date}.")
            continue

        # Fetch additional company details from FMP
        company_details = fetch_company_details(symbol)
        profile.update(company_details)

        if profile.get('ipoDate') == 'N/A' or not profile.get('ipoDate'):
                profile['ipoDate'] = ipo_date_str

        filtered_stocks.append((symbol, exchange, profile, current_price))
        print(f"Included {symbol}")

    return filtered_stocks

# Get the filtered list of stocks
filtered_stock_tickers = filter_stocks()
print(f"Filtered stock tickers: {filtered_stock_tickers}")

# Check each stock and save the graph if it's in uptrend
for ticker, exchange, profile, current_price in filtered_stock_tickers:
    data = fetch_stock_data(ticker)
    if not data.empty:
        if is_uptrend(data):
            base64_image = create_encoded_stock_graph(data, ticker, exchange)
            html_data.append({
                'ticker': ticker,
                'exchange': exchange,
                'profile': profile,
                'base64_image': base64_image,
                'current_price': current_price
            })
        else:
            print(f"{ticker} is not in an uptrend")
    else:
        print(f"No data found for {ticker}")

# Generate a unique filename for the HTML report
timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
html_filename = os.path.join(result_folder, f"stock_report_{timestamp}.html")

# Generate HTML report
html_content = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Stock Report</title>
<style>
    body { font-family: Arial, sans-serif; background-color: #f4f7f9; color: #333; padding: 40px; margin: 0; }
    
    .report-header { text-align: center; margin-bottom: 50px; background: white; padding: 40px; border-radius: 15px; box-shadow: 0 4px 15px rgba(0,0,0,0.05); border-top: 8px solid #1a73e8; }
    .report-header h1 { font-size: 2.5em; color: #1a73e8; margin: 0; letter-spacing: 2px; }
    .report-header p { color: #666; font-size: 1.1em; margin-top: 10px; }

    .stock-item { 
        background: white; 
        padding: 40px; 
        margin-bottom: 50px; 
        border-radius: 20px; 
        box-shadow: 0 10px 25px rgba(0,0,0,0.08);
        border: 1px solid #e1e4e8;
    }

    h2 { color: #1a73e8; font-size: 2.2em; margin-bottom: 10px; border-bottom: 2px solid #f0f2f5; padding-bottom: 10px; }
    .meta-info { font-size: 15px; color: #777; margin-bottom: 20px; }

    /* Description: ボーダーを消し、横幅を1400pxまで拡張 */
    .description-box {
        background-color: #f8f9fa;
        padding: 25px;
        margin: 20px auto 40px auto; 
        line-height: 1.8;
        font-size: 16px;
        color: #444;
        max-width: 1400px; /* ここを大きくして横長に */
        text-align: left;
        border-radius: 12px;
        border: none; /* ボーダーを削除 */
    }

    .stock-item img { 
        width: 100%; 
        max-width: 1400px; /* Descriptionの幅に合わせる */
        height: auto; 
        display: block;
        margin: 20px auto; /* グラフを中央に */
        border-radius: 4px;
    }
</style>
    <script>
        function openGraph(dataUrl) {
            var win = window.open();
            win.document.write('<iframe src="' + dataUrl + '" frameborder="0" style="border:0; width:100%; height:100%;" allowfullscreen></iframe>');
        }
    </script>
</head>
<body>
    <div class="report-header">
        <h1>MARKET SCANNER PRO</h1>
        <p>Target: Under 30 Years from IPO | Multi-Timeframe Analysis</p>
    </div>
    <div class="stock-list">
"""

for item in html_data:
    profile = item['profile']
    display_ipo = profile.get('ipoDate', 'N/A')
    data_url = f"data:image/png;base64,{item['base64_image']}"
    html_content += f"""
    <div class="stock-item">
        <h2>{profile.get('companyName', 'N/A')} ({item['ticker']})</h2>
        <div class="meta-info">
            Sector: {profile.get('sector', 'N/A')} | IPO Date: {display_ipo} | Price: ${item['current_price']}
        </div>
        
        <div class="description-box">
            <strong>Business Summary:</strong><br>
            {profile.get('description', 'N/A')}
        </div>

        <img src="{data_url}" alt="{item['ticker']} Stock Price" onclick="openGraph('{data_url}')">
    </div>
    """

html_content += """
    </div>
</body>
</html>
"""

# Save the HTML report
with open(html_filename, "w", encoding="utf-8") as f:
    f.write(html_content)

print(f"HTML report saved at {html_filename}")

webbrowser.open(f"file://{html_filename}")
