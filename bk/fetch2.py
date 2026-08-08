import requests
from bs4 import BeautifulSoup
import yfinance as yf

def fetch_google_finance_portfolio_symbols(url):
    stock_symbols = []
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/58.0.3029.110 Safari/537.3"}
    
    response = requests.get(url, headers=headers)
    if response.status_code == 200:
        soup = BeautifulSoup(response.content, 'html.parser')
        # Adjust the selector based on the actual HTML structure of the Google Finance portfolio page
        rows = soup.find_all('tr', {'class': 'screener-row'})
        
        for row in rows:
            symbol_tag = row.find('td', {'class': 'screener-symbol'})
            if symbol_tag:
                symbol = symbol_tag.text.strip()
                stock_symbols.append(symbol)
    else:
        print(f"Failed to fetch data from {url}")
    
    return stock_symbols

def get_stock_info(symbols):
    for symbol in symbols:
        try:
            stock = yf.Ticker(symbol)
            info = stock.info
            print(f"Ticker: {symbol}")
            print(f"Name: {info.get('longName', 'N/A')}")
            print(f"Sector: {info.get('sector', 'N/A')}")
            print(f"Industry: {info.get('industry', 'N/A')}")
            print(f"Market Cap: {info.get('marketCap', 'N/A')}")
            print(f"Current Price: {info.get('currentPrice', 'N/A')}")
            print(f"P/E Ratio: {info.get('trailingPE', 'N/A')}")
            print(f"P/B Ratio: {info.get('priceToBook', 'N/A')}")
            print(f"P/S Ratio: {info.get('priceToSalesTrailing12Months', 'N/A')}")
            print(f"50 Day MA: {info.get('fiftyDayAverage', 'N/A')}")
            print(f"200 Day MA: {info.get('twoHundredDayAverage', 'N/A')}")
            print("------")
        except Exception as e:
            print(f"Failed to fetch data for {symbol}: {e}")

def main():
    url = 'https://www.google.com/finance/portfolio/a6fe0154-e6e4-4b71-b012-64db2d09f016'
    stock_symbols = fetch_google_finance_portfolio_symbols(url)
    
    if stock_symbols:
        print(f"Fetched {len(stock_symbols)} stock symbols:")
        print(stock_symbols)
        get_stock_info(stock_symbols)
    else:
        print("No stock symbols fetched.")

if __name__ == "__main__":
    main()
