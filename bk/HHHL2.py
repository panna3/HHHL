import requests
from bs4 import BeautifulSoup
import yfinance as yf
import numpy as np

# Function to fetch stock names based on criteria from Yahoo Finance
def fetch_stock_names(criteria_words):
    base_url = 'https://finance.yahoo.com/screener/predefined/'
    criteria_urls = [f"{base_url}/{criteria}" for criteria in criteria_words]
    
    stock_names = []
    for url in criteria_urls:
        try:
            response = requests.get(url)
            soup = BeautifulSoup(response.text, 'html.parser')
            for row in soup.select('table tbody tr'):
                stock_name = row.find_all('td')[0].text
                stock_names.append(stock_name.strip())
        except Exception as e:
            print(f"Failed to fetch data for {url}: {e}")
    
    return stock_names

# Function to analyze stock data and find stocks with uptrend and other criteria
def analyze_stocks(stock_symbols):
    uptrend_stocks = []
    
    for ticker_symbol in stock_symbols:
        try:
            ticker_obj = yf.Ticker(ticker_symbol)
            data = ticker_obj.history(period='10y')  # Fetch historical data for the past 10 years
            
            if data.empty:
                continue  # Skip tickers with no historical data
            
            # Calculate indicators
            data['MA50'] = data['Close'].rolling(window=50).mean()
            data['MA200'] = data['Close'].rolling(window=200).mean()
            data['Higher High'] = np.where(data['High'] > data['High'].shift(1), 1, 0)
            data['Higher Low'] = np.where(data['Low'] > data['Low'].shift(1), 1, 0)
            data['Uptrend'] = (data['Higher High'] & data['Higher Low']).rolling(window=5).sum() >= 3
            
            # Check if the stock is in uptrend and has other desired criteria
            if data['Uptrend'].iloc[-1]:
                uptrend_stocks.append({
                    'Ticker': ticker_symbol,
                    'Name': ticker_obj.info.get('longName', 'N/A'),
                    'Current Price': data['Close'].iloc[-1],
                    'P/E Ratio': ticker_obj.info.get('trailingPE', 'N/A'),
                    'P/B Ratio': ticker_obj.info.get('priceToBook', 'N/A'),
                    'P/S Ratio': ticker_obj.info.get('priceToSalesTrailing12Months', 'N/A')
                    # Add more information as needed
                })
        
        except Exception as e:
            print(f"Error fetching data for {ticker_symbol}: {str(e)}")
            continue
    
    return uptrend_stocks

# Main function to execute the combined functionality
def main():
    criteria_words = ['software', 'AI', 'semiconductor']
    stock_symbols = fetch_stock_names(criteria_words)
    
    if stock_symbols:
        print(f"Fetched {len(stock_symbols)} stock symbols based on criteria.")
        uptrend_stocks = analyze_stocks(stock_symbols)
        
        if uptrend_stocks:
            print("Stocks with uptrend and specified criteria:")
            for stock in uptrend_stocks:
                print(f"Ticker: {stock['Ticker']}, Name: {stock['Name']}, Current Price: {stock['Current Price']}, "
                      f"P/E Ratio: {stock['P/E Ratio']}, P/B Ratio: {stock['P/B Ratio']}, P/S Ratio: {stock['P/S Ratio']}")
        else:
            print("No stocks found that meet the criteria.")
    
    else:
        print("No stock symbols fetched based on criteria.")

if __name__ == "__main__":
    main()
