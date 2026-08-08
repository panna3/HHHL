import yfinance as yf
import numpy as np

# Function to find cheap stocks with recent uptrends
def find_cheap_stocks():
    cheap_stocks = []
    all_tickers = yf.Tickers('all')  # Fetch all tickers available
    
    for ticker_symbol in all_tickers.tickers:
        try:
            ticker_obj = yf.Ticker(ticker_symbol)
            data = ticker_obj.history(period='10y')  # Fetch historical data for the past year
            
            if data.empty:
                continue  # Skip tickers with no historical data
            
            # Calculate indicators
            data['MA50'] = data['Close'].rolling(window=50).mean()
            data['MA200'] = data['Close'].rolling(window=200).mean()
            data['Higher High'] = np.where(data['High'] > data['High'].shift(1), 1, 0)
            data['Higher Low'] = np.where(data['Low'] > data['Low'].shift(1), 1, 0)
            data['Uptrend'] = (data['Higher High'] & data['Higher Low']).rolling(window=5).sum() >= 3
            
            # Check if the stock is in uptrend and has cheap valuation
            if data['Uptrend'].iloc[-1]:
                company_info = ticker_obj.info
                current_price = data['Close'].iloc[-1]
                pe_ratio = company_info.get('trailingPE', np.nan)
                pb_ratio = company_info.get('priceToBook', np.nan)
                ps_ratio = company_info.get('priceToSalesTrailing12Months', np.nan)
                
                # Customize criteria for cheap stocks based on your preference
                if pe_ratio and pb_ratio and ps_ratio:
                    if pe_ratio < 20 and pb_ratio < 3 and ps_ratio < 3:  # Example criteria for cheap valuation
                        cheap_stocks.append({
                            'Ticker': ticker_symbol,
                            'Name': company_info.get('longName', 'N/A'),
                            'Current Price': current_price,
                            'P/E Ratio': pe_ratio,
                            'P/B Ratio': pb_ratio,
                            'P/S Ratio': ps_ratio
                            # Add more information as needed
                        })
        
        except Exception as e:
            print(f"Error fetching data for {ticker_symbol}: {str(e)}")
            continue
    
    return cheap_stocks

# Example usage
def main():
    cheap_stocks = find_cheap_stocks()
    
    if cheap_stocks:
        print("Cheap stocks showing uptrend:")
        for stock in cheap_stocks:
            print(f"Ticker: {stock['Ticker']}, Name: {stock['Name']}, Current Price: {stock['Current Price']}, "
                  f"P/E Ratio: {stock['P/E Ratio']}, P/B Ratio: {stock['P/B Ratio']}, P/S Ratio: {stock['P/S Ratio']}")
    else:
        print("No cheap stocks found in uptrend with specified criteria.")

if __name__ == "__main__":
    main()
