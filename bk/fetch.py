import yfinance as yf

# Function to fetch stock symbols based on sector criteria from Yahoo Finance
def fetch_stock_symbols(criteria_words):
    stock_symbols = []

    for criteria in criteria_words:
        # Fetching stock symbols based on sector criteria
        symbols = yf.download(f'^{criteria}', period='1d')  # Using index for sectors
        stock_symbols.extend(symbols.index.tolist())

    return stock_symbols

# Main function to execute fetching of stock symbols
def main():
    criteria_words = ['SOXX', 'SOXL', 'SOXS']  # Example symbols for semiconductor
    stock_symbols = fetch_stock_symbols(criteria_words)
    
    if stock_symbols:
        print(f"Fetched {len(stock_symbols)} stock symbols based on criteria:")
        print(stock_symbols)
    else:
        print("No stock symbols fetched based on criteria.")

if __name__ == "__main__":
    main()
