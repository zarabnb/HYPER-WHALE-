"""Jupiter v1 swap adapter. Requires a dedicated Solana fee wallet and RPC."""
import asyncio, base64, httpx
from solders.keypair import Keypair
from solders.transaction import VersionedTransaction
from solders.message import to_bytes_versioned
from solders.pubkey import Pubkey
from base58 import b58decode
from ..config import SOL_FEE_WALLET, FEE_BPS

JUP="https://lite-api.jup.ag/swap/v1"
WSOL="So11111111111111111111111111111111111111112"
TOKEN_PROGRAM=Pubkey.from_string("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA")
TOKEN_2022=Pubkey.from_string("TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb")
ASSOCIATED=Pubkey.from_string("ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL")

async def fee_ata(owner: str, mint: str, rpc_url: str) -> str:
    owner_pk, mint_pk = Pubkey.from_string(owner), Pubkey.from_string(mint)
    async with httpx.AsyncClient(timeout=20) as c:
        r=await c.post(rpc_url,json={"jsonrpc":"2.0","id":1,"method":"getAccountInfo","params":[mint,{"encoding":"base64"}]})
        data=r.json()
    info=(data.get("result") or {}).get("value")
    if not info: raise RuntimeError("Fee mint account not found on configured Solana RPC")
    try: token_program=Pubkey.from_string(info["owner"])
    except Exception: raise RuntimeError("Could not determine fee mint token program")
    if token_program not in (TOKEN_PROGRAM,TOKEN_2022): raise RuntimeError("Unsupported fee mint token program")
    ata,_=Pubkey.find_program_address([bytes(owner_pk),bytes(token_program),bytes(mint_pk)],ASSOCIATED)
    # Jupiter requires this fee token account to be initialized before the swap.
    async with httpx.AsyncClient(timeout=20) as c:
        r=await c.post(rpc_url,json={"jsonrpc":"2.0","id":2,"method":"getAccountInfo","params":[str(ata),{"encoding":"base64"}]})
        check=r.json()
    if not (check.get("result") or {}).get("value"):
        raise RuntimeError(f"Fee token account {ata} is not initialized. Create the associated token account for mint {mint} first.")
    return str(ata)

async def get_quote(input_mint, output_mint, amount, slippage_bps=150):
    if not SOL_FEE_WALLET: raise RuntimeError("Set SOLANA_FEE_WALLET to receive the Solana platform fee.")
    if int(amount)<=0: raise ValueError("Amount must be positive")
    async with httpx.AsyncClient(timeout=30) as c:
        r=await c.get(f"{JUP}/quote",params={"inputMint":input_mint,"outputMint":output_mint,"amount":str(amount),"slippageBps":str(slippage_bps),"platformFeeBps":str(FEE_BPS),"instructionVersion":"V2"})
        if r.status_code>=400: raise RuntimeError(f"Jupiter quote failed ({r.status_code}): {r.text[:250]}")
        q=r.json()
    if not q.get("outAmount") or not q.get("routePlan"): raise RuntimeError("Jupiter returned no executable route")
    return q

async def execute_quote(private_key, quote, rpc_url, fee_account):
    if not rpc_url: raise RuntimeError("SOLANA_RPC_URL is not configured")
    kp=Keypair.from_bytes(b58decode(private_key))
    body={"quoteResponse":quote,"userPublicKey":str(kp.pubkey()),"feeAccount":fee_account,"wrapAndUnwrapSol":True,"dynamicComputeUnitLimit":True}
    async with httpx.AsyncClient(timeout=45) as c:
        r=await c.post(f"{JUP}/swap",json=body)
        if r.status_code>=400: raise RuntimeError(f"Jupiter transaction build failed ({r.status_code}): {r.text[:300]}")
        tx64=r.json().get("swapTransaction")
        if not tx64: raise RuntimeError("Jupiter did not return a transaction")
        tx=VersionedTransaction.from_bytes(base64.b64decode(tx64))
        sig=kp.sign_message(to_bytes_versioned(tx.message))
        signed=VersionedTransaction.populate(tx.message,[sig])
        payload={"jsonrpc":"2.0","id":1,"method":"sendTransaction","params":[base64.b64encode(bytes(signed)).decode(),{"encoding":"base64","skipPreflight":False,"maxRetries":3,"preflightCommitment":"confirmed"}]}
        sent=await c.post(rpc_url,json=payload)
        data=sent.json()
        if sent.status_code>=400 or data.get("error"): raise RuntimeError(f"Solana RPC rejected transaction: {str(data.get('error') or sent.text)[:300]}")
        signature=data.get("result")
        if not signature: raise RuntimeError("RPC returned no transaction signature")
        # Confirm before reporting success.
        for _ in range(40):
            await asyncio.sleep(1.5)
            st=await c.post(rpc_url,json={"jsonrpc":"2.0","id":2,"method":"getSignatureStatuses","params":[[signature],{"searchTransactionHistory":True}]})
            vals=(st.json().get("result") or {}).get("value") or [None]
            status=vals[0]
            if status and status.get("err"): raise RuntimeError(f"Solana transaction failed: {status['err']}")
            if status and status.get("confirmationStatus") in ("confirmed","finalized"):
                return signature
        raise RuntimeError(f"Transaction sent but confirmation timed out; check signature {signature}")
