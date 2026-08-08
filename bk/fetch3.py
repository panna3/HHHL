import os
import requests
import pandas as pd
import yfinance as yf
import matplotlib.pyplot as plt
import datetime
from config import FINNHUB_API_KEY

# Define the limit for the number of symbols to process
SYMBOLS_LIMIT = 50  # Increase the number of stocks to process

# Print the API key for debugging (remove this in production)
print(f"Using Finnhub API Key: {FINNHUB_API_KEY}")

# Define criteria (temporarily include all sectors for testing)
sectors = []  # Empty list means include all sectors for testing
max_price = 100
min_listing_date = datetime.datetime.now() - datetime.timedelta(days=365*30)  # Newly listed in the last 30 years

# Define the path for the result folder
result_folder = os.path.join(os.path.dirname(__file__), "result")
os.makedirs(result_folder, exist_ok=True)

# Function to fetch stock data
def fetch_stock_data(ticker):
    stock = yf.Ticker(ticker)
    return stock.history(period='max')  # Use 'max' to get the maximum available historical data

# Function to identify uptrend over the entire period
def is_uptrend(df):
    if df.empty or len(df) < 30:
        print("Insufficient data for uptrend analysis")
        return False

    df['High_diff'] = df['High'].diff()
    df['Low_diff'] = df['Low'].diff()
    
    higher_highs = df['High_diff'] > 0
    higher_lows = df['Low_diff'] > 0
    
    # Consider an uptrend if there are at least 1 and at most 2 higher highs and higher lows in the entire period
    return 1 <= higher_highs.sum() <= 2 and 1 <= higher_lows.sum() <= 2

# Function to identify recent uptrend over the last month
def is_recent_uptrend(df):
    if df.empty or len(df) < 30:
        print("Insufficient data for recent uptrend analysis")
        return False
    
    recent_df = df.tail(30).copy()
    recent_df.loc[:, 'High_diff'] = recent_df['High'].diff()
    recent_df.loc[:, 'Low_diff'] = recent_df['Low'].diff()
    
    higher_highs = recent_df['High_diff'] > 0
    higher_lows = recent_df['Low_diff'] > 0
    
    # Consider a recent uptrend if there are exactly 2 or 3 higher highs and higher lows in the last 30 days
    return 2 <= higher_highs.tail(30).sum() <= 5 and 2 <= higher_lows.tail(30).sum() <= 5

# Function to save stock data graphs
def save_stock_data_graph(df, ticker, exchange):
    plt.figure(figsize=(10, 5))
    plt.plot(df['Close'], label='Close Price')
    plt.title(f'{exchange}_{ticker} Stock Price')
    plt.xlabel('Date')
    plt.ylabel('Price')
    plt.legend()
    filepath = os.path.join(result_folder, f"{exchange}_{ticker}_stock_price.png")
    plt.savefig(filepath)
    plt.close()
    print(f"Saved graph for {exchange}_{ticker} at {filepath}")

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

        sector = profile.get('finnhubIndustry', None)
        exchange = profile.get('exchange', 'UNKNOWN')
        current_price_url = f'https://finnhub.io/api/v1/quote?symbol={symbol}&token={FINNHUB_API_KEY}'
        current_price_response = requests.get(current_price_url)
        current_price = current_price_response.json().get('c', 0)  # Get current price

        # Print the criteria being used for filtering
        print(f"Symbol: {symbol}, Sector: {sector}, Exchange: {exchange}, Current Price: {current_price}")

        # Filter criteria checks
        if current_price == 0:
            print(f"Excluded {symbol} because current price is 0.")
            continue

        if current_price > max_price:
            print(f"Excluded {symbol} because current price {current_price} exceeds max price {max_price}.")
            continue

        # If all criteria pass, add the symbol to filtered_stocks
        filtered_stocks.append((symbol, exchange))
        print(f"Included {symbol}")

    return filtered_stocks

# Get the filtered list of stocks
filtered_stock_tickers = filter_stocks()
print(f"Filtered stock tickers: {filtered_stock_tickers}")

# Check each stock and save the graph if it's in uptrend
for ticker, exchange in filtered_stock_tickers:
    data = fetch_stock_data(ticker)
    if not data.empty:
        if is_uptrend(data) and is_recent_uptrend(data):
            save_stock_data_graph(data, ticker, exchange)
        else:
            print(f"{ticker} is not in an uptrend")
    else:
        print(f"No data found for {ticker}")
