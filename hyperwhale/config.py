import os
from dotenv import load_dotenv
load_dotenv()
BOT_TOKEN=os.getenv("BOT_TOKEN","")
OWNER_ID=int(os.getenv("OWNER_TELEGRAM_ID","0") or 0)
DB_PATH=os.getenv("DATABASE_PATH","./hyper_whale.db")
ENC_KEY=os.getenv("WALLET_ENCRYPTION_KEY","")
FEE_BPS=int(os.getenv("PLATFORM_FEE_BPS","300"))
EVM_FEE_WALLET=os.getenv("EVM_FEE_WALLET","0xB6Cb72B580555EB27cf96504C3Ef89DaD1D2DA32")
SOL_FEE_WALLET=os.getenv("SOLANA_FEE_WALLET","FJSFnHYqEYSw3ALUaWLDQXqWZoaVH9nCf9j7Cyn1aU6S")
SOLANA_RPC_URL=os.getenv("SOLANA_RPC_URL","https://api.mainnet-beta.solana.com")
JUPITER_API_KEY=os.getenv("JUPITER_API_KEY","")
ZEROX_API_KEY=os.getenv("ZEROX_API_KEY","")
RPCS={
 "ethereum":os.getenv("ETHEREUM_RPC_URL",""),
 "base":os.getenv("BASE_RPC_URL",""),
 "bnb":os.getenv("BNB_RPC_URL",""),
 "arbitrum":os.getenv("ARBITRUM_RPC_URL",""),
 "polygon":os.getenv("POLYGON_RPC_URL",""),
 "optimism":os.getenv("OPTIMISM_RPC_URL",""),
 "avalanche":os.getenv("AVALANCHE_RPC_URL",""),
 "robinhood":os.getenv("ROBINHOOD_RPC_URL",""),
 "xlayer":os.getenv("XLAYER_RPC_URL",""),
}
CHAIN_IDS={"ethereum":1,"base":8453,"bnb":56,"arbitrum":42161,"polygon":137,"optimism":10,"avalanche":43114,"robinhood":4663,"xlayer":196}
CHAIN_NAMES={"solana":"Solana","ethereum":"Ethereum","base":"Base","bnb":"BNB Chain","arbitrum":"Arbitrum","polygon":"Polygon","optimism":"Optimism","avalanche":"Avalanche","robinhood":"Robinhood Chain","xlayer":"X Layer"}
NATIVE={"ethereum":"ETH","base":"ETH","bnb":"BNB","arbitrum":"ETH","polygon":"POL","optimism":"ETH","avalanche":"AVAX","robinhood":"ETH","xlayer":"OKB","solana":"SOL"}

if not 1 <= FEE_BPS <= 1000:
    raise ValueError("PLATFORM_FEE_BPS must be between 1 and 1000 (0.01%–10%).")
AUTO_TRADING_ENABLED=os.getenv("AUTO_TRADING_ENABLED","false").lower() in ("1","true","yes")
COPY_POLL_SECONDS=int(os.getenv("COPY_POLL_SECONDS","12"))
SNIPER_POLL_SECONDS=int(os.getenv("SNIPER_POLL_SECONDS","20"))
MAX_AUTOMATION_DAILY_SOL=float(os.getenv("MAX_AUTOMATION_DAILY_SOL","0.10"))
MIN_AUTOMATION_LIQUIDITY_USD=float(os.getenv("MIN_AUTOMATION_LIQUIDITY_USD","5000"))
