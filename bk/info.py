import yfinance as yf

# Create a Ticker object for AAPL
aapl = yf.Ticker('AAPL')

# Fetch basic information about AAPL
print("Basic Information:")
print(aapl.info)

# Fetch historical data for AAPL for the last month
print("\nHistorical Data for the Last Month:")
hist = aapl.history(period="1mo")
print(hist)

# Fetch major holders information for AAPL
print("\nMajor Holders:")
major_holders = aapl.major_holders
print(major_holders)

print("Inside roster holder:")
insider_roster_holders = aapl.insider_roster_holders
print(insider_roster_holders)
print(aapl.institutional_holders)
print(aapl.mutualfund_holders)
print(aapl.insider_transactions)
print(aapl.insider_purchases)
