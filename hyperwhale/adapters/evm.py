"""0x Swap API v2 adapter. Quotes are separated from execution for confirmation."""
import httpx
from web3 import Web3
from eth_account import Account
from ..config import ZEROX_API_KEY, CHAIN_IDS, RPCS, EVM_FEE_WALLET, FEE_BPS

ERC20_ABI=[
 {"constant":True,"inputs":[{"name":"owner","type":"address"}],"name":"balanceOf","outputs":[{"name":"","type":"uint256"}],"type":"function"},
 {"constant":True,"inputs":[{"name":"spender","type":"address"}],"name":"allowance","outputs":[{"name":"","type":"uint256"}],"type":"function"},
 {"constant":False,"inputs":[{"name":"spender","type":"address"},{"name":"amount","type":"uint256"}],"name":"approve","outputs":[{"name":"","type":"bool"}],"type":"function"},
]
# Conservative allowlist: only chains explicitly validated against the aggregator are enabled.
TRADE_ENABLED_CHAINS={"ethereum","base","bnb","arbitrum","polygon","optimism","avalanche"}
NATIVE="0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"
def client(chain):
    if chain not in TRADE_ENABLED_CHAINS: raise RuntimeError(f"Trading is not enabled for {chain}; route support has not been verified.")
    rpc=RPCS.get(chain)
    if not rpc: raise RuntimeError(f"No RPC configured for {chain}")
    w=Web3(Web3.HTTPProvider(rpc,request_kwargs={"timeout":20}))
    if not w.is_connected(): raise RuntimeError(f"RPC unavailable for {chain}")
    return w
async def get_quote(chain, wallet_address, token_in, token_out, amount_wei, slippage_bps=150):
    if chain not in TRADE_ENABLED_CHAINS: raise RuntimeError(f"Trading is not enabled for {chain}.")
    if not ZEROX_API_KEY: raise RuntimeError("ZEROX_API_KEY is required for EVM swaps")
    if not Web3.is_address(token_in) or not Web3.is_address(token_out): raise ValueError("Invalid token address")
    if int(amount_wei)<=0: raise ValueError("Amount must be positive")
    params={"chainId":CHAIN_IDS[chain],"sellToken":token_in,"buyToken":token_out,"sellAmount":str(amount_wei),"taker":wallet_address,"slippageBps":str(slippage_bps),"swapFeeRecipient":EVM_FEE_WALLET,"swapFeeBps":str(FEE_BPS),"swapFeeToken":token_out}
    headers={"0x-api-key":ZEROX_API_KEY,"0x-version":"v2"}
    async with httpx.AsyncClient(timeout=30) as c:
        r=await c.get("https://api.0x.org/swap/allowance-holder/quote",params=params,headers=headers)
        if r.status_code>=400: raise RuntimeError(f"0x quote/fee request failed ({r.status_code}): {r.text[:300]}")
        q=r.json()
    if not q.get("transaction") or not q.get("buyAmount"): raise RuntimeError("Aggregator returned an incomplete quote")
    # Require explicit fee metadata before accepting the quote.
    fees=q.get("fees") or {}
    if not fees.get("integratorFee"):
        raise RuntimeError("Aggregator did not confirm the configured platform fee; refusing to trade.")
    return q
async def execute_quote(chain, private_key, q):
    w=client(chain); acct=Account.from_key(private_key); tx=dict(q["transaction"])
    if tx.get("to") is None or tx.get("data") is None: raise RuntimeError("Invalid transaction from aggregator")
    allowance=q.get("issues",{}).get("allowance") or {}; spender=allowance.get("spender")
    sell=q.get("sellToken") or ""
    if spender and sell.lower()!=NATIVE:
        token=w.eth.contract(address=Web3.to_checksum_address(sell),abi=ERC20_ABI)
        current=token.functions.allowance(acct.address,Web3.to_checksum_address(spender)).call()
        sell_amount=int(q.get("sellAmount",0))
        if current<sell_amount:
            approval=token.functions.approve(Web3.to_checksum_address(spender),sell_amount).build_transaction({"from":acct.address,"nonce":w.eth.get_transaction_count(acct.address),"chainId":CHAIN_IDS[chain],"gasPrice":w.eth.gas_price})
            approval["gas"]=int(w.eth.estimate_gas(approval)*1.2)
            signed=Account.sign_transaction(approval,private_key)
            ah=w.eth.send_raw_transaction(signed.raw_transaction); receipt=w.eth.wait_for_transaction_receipt(ah,timeout=180)
            if receipt.status!=1: raise RuntimeError("Token approval failed")
    tx["chainId"]=CHAIN_IDS[chain]; tx["nonce"]=w.eth.get_transaction_count(acct.address)
    tx["gasPrice"]=w.eth.gas_price; tx["value"]=int(tx.get("value","0"))
    tx["gas"]=int(tx.get("gas") or w.eth.estimate_gas({"from":acct.address,"to":tx["to"],"data":tx["data"],"value":tx["value"]})*1.2)
    signed=Account.sign_transaction(tx,private_key); h=w.eth.send_raw_transaction(signed.raw_transaction)
    receipt=w.eth.wait_for_transaction_receipt(h,timeout=240)
    if receipt.status!=1: raise RuntimeError("Swap transaction reverted")
    return h.hex()
