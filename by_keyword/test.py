import requests
from config import FMP_API_KEY

symbol = 'AAPL'

url = f'https://financialmodelingprep.com/api/v3/profile/{symbol}?apikey={FMP_API_KEY}'
r = requests.get(url)
data = r.json()

print(data)
