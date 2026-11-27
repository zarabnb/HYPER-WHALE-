"""Opt-in Solana automation workers for Hyper Whale.

Automation is globally disabled unless AUTO_TRADING_ENABLED=true. Per-user
copy/sniper settings are separately opt-in. Only Solana is automated here;
EVM automation remains disabled until chain-specific event parsing and testing
are completed.
"""
import asyncio, time, logging
import httpx, aiosqlite
from .config import DB_PATH, SOLANA_RPC_URL, SOL_FEE_WALLET, FEE_BPS, AUTO_TRADING_ENABLED, SNIPER_POLL_SECONDS, COPY_POLL_SECONDS, MAX_AUTOMATION_DAILY_SOL, MIN_AUTOMATION_LIQUIDITY_USD
from .db import get_wallet, record_trade, add_position, list_active_automation, event_seen, mark_event
from .security import unseal
from .adapters.solana import get_quote, execute_quote, fee_ata, WSOL

log=logging.getLogger("hyper_whale.automation")
DEX="https://api.dexscreener.com"

async def rpc(method, params):
    async with httpx.AsyncClient(timeout=20) as c:
        r=await c.post(SOLANA_RPC_URL,json={"jsonrpc":"2.0","id":1,"method":method,"params":params})
        r.raise_for_status(); data=r.json()
    if data.get("error"): raise RuntimeError(str(data["error"]))
    return data.get("result")

async def _buy(uid, wallet_id, mint, sol_amount, source):
    w=await get_wallet(uid,int(wallet_id))
    if not w or w[1]!="solana": return False
    lamports=int(float(sol_amount)*1_000_000_000)
    if lamports<=0: return False
    if float(sol_amount)>MAX_AUTOMATION_DAILY_SOL:
        raise RuntimeError("Order exceeds configured automation daily cap")
    async with aiosqlite.connect(DB_PATH) as d:
        cur=await d.execute("SELECT COALESCE(SUM(CAST(amount AS INTEGER)),0) FROM trades WHERE tg_id=? AND side IN ('copy','sniper') AND created_at >= datetime('now','-1 day') AND status='confirmed'",(uid,))
        spent=(await cur.fetchone())[0] or 0
    if spent+lamports>int(MAX_AUTOMATION_DAILY_SOL*1_000_000_000):
        raise RuntimeError(f"Daily automation cap ({MAX_AUTOMATION_DAILY_SOL:g} SOL) reached")
    async with httpx.AsyncClient(timeout=15) as c:
        pr=await c.get(f"{DEX}/tokens/v1/solana/{mint}"); pr.raise_for_status(); pairs=pr.json()
    if not pairs or not pairs[0].get("priceUsd"):
        raise RuntimeError("No reliable indexed USD price for this token; refusing automated entry")
    entry_price=float(pairs[0]["priceUsd"])
    liquidity=float((pairs[0].get("liquidity") or {}).get("usd") or 0)
    if liquidity<MIN_AUTOMATION_LIQUIDITY_USD:
        raise RuntimeError(f"Token liquidity below safety floor (${MIN_AUTOMATION_LIQUIDITY_USD:g})")
    q=await get_quote(WSOL,mint,lamports)
    fee_acc=await fee_ata(SOL_FEE_WALLET,mint,SOLANA_RPC_URL)
    sig=await execute_quote(unseal(w[4]),q,SOLANA_RPC_URL,fee_acc)
    await record_trade(uid,"solana",source,mint,str(lamports),sig,"confirmed",FEE_BPS)
    await add_position(uid,int(wallet_id),mint,int(q["outAmount"]),entry_price,source)
    return True

async def _copy_worker():
    while True:
        try:
            rows=await list_active_automation("copy")
            for uid, source, wallet_id, buy_sol, last_sig in rows:
                try:
                    sigs=await rpc("getSignaturesForAddress",[source,{"limit":8}])
                    if not sigs: continue
                    if not last_sig:
                        # Seed cursor at setup time; never mirror historical trades.
                        await update_copy_cursor(uid,source,sigs[0]["signature"]); continue
                    # Process only signatures newer than stored cursor, oldest first.
                    fresh=[]
                    for s in sigs:
                        if s["signature"]==last_sig: break
                        if not s.get("err"): fresh.append(s["signature"])
                    if not fresh:
                        await update_copy_cursor(uid,source,sigs[0]["signature"]); continue
                    for sig in reversed(fresh):
                        tx=await rpc("getTransaction",[sig,{"encoding":"jsonParsed","maxSupportedTransactionVersion":0}])
                        if not tx: continue
                        event_key=f"{source}:{sig}"
                        if await event_seen(uid,"copy",event_key): continue
                        meta=tx.get("meta") or {}
                        logs=" ".join(meta.get("logMessages") or [])
                        # Require Jupiter swap program in transaction logs; avoids copying transfers.
                        if "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4" not in logs:
                            await mark_event(uid,"copy",event_key); continue
                        pre={}
                        for b in meta.get("preTokenBalances") or []: pre[(b.get("owner"),b.get("mint"))]=int((b.get("uiTokenAmount") or {}).get("amount",0))
                        candidates=[]
                        for b in meta.get("postTokenBalances") or []:
                            owner=b.get("owner"); mint=b.get("mint"); after=int((b.get("uiTokenAmount") or {}).get("amount",0)); before=pre.get((owner,mint),0)
                            if owner==source and after>before and mint!=WSOL: candidates.append((mint,after-before))
                        if candidates:
                            mint,_=max(candidates,key=lambda x:x[1])
                            await _buy(uid,wallet_id,mint,buy_sol,"copy")
                        await mark_event(uid,"copy",event_key)
                    await update_copy_cursor(uid,source,sigs[0]["signature"])
                except Exception as e: log.warning("copy worker user %s: %s",uid,e)
        except Exception as e: log.exception("copy worker cycle failed: %s",e)
        await asyncio.sleep(max(5,COPY_POLL_SECONDS))

async def _sniper_worker():
    while True:
        try:
            configs=await list_active_automation("sniper")
            if configs:
                async with httpx.AsyncClient(timeout=20) as c:
                    r=await c.get(f"{DEX}/token-profiles/latest/v1"); r.raise_for_status(); profiles=r.json()
                for uid,wallet_id,buy_sol,min_liq,max_age in configs:
                    for p in profiles[:100]:
                        if p.get("chainId")!="solana": continue
                        mint=p.get("tokenAddress")
                        if not mint or await event_seen(uid,"sniper",mint): continue
                        try:
                            async with httpx.AsyncClient(timeout=15) as c:
                                pr=await c.get(f"{DEX}/token-pairs/v1/solana/{mint}"); pr.raise_for_status(); pairs=pr.json()
                            eligible=[]
                            now=time.time()*1000
                            for pair in pairs or []:
                                liq=float((pair.get("liquidity") or {}).get("usd") or 0)
                                created=pair.get("pairCreatedAt") or now
                                age=(now-created)/60000
                                if liq>=float(min_liq) and 0<=age<=float(max_age): eligible.append(pair)
                            if eligible:
                                await _buy(uid,wallet_id,mint,buy_sol,"sniper")
                                await mark_event(uid,"sniper",mint)
                        except Exception as e: log.info("sniper skip %s: %s",mint,e)
        except Exception as e: log.exception("sniper worker cycle failed: %s",e)
        await asyncio.sleep(max(10,SNIPER_POLL_SECONDS))

async def _risk_worker():
    """Price-based TP/SL for positions opened by this bot; Solana only."""
    while True:
        try:
            positions=await list_open_positions()
            for p in positions:
                pid,uid,wallet_id,mint,token_amount,entry_price,tp,sl=p
                try:
                    async with httpx.AsyncClient(timeout=15) as c:
                        r=await c.get(f"{DEX}/tokens/v1/solana/{mint}"); r.raise_for_status(); pairs=r.json()
                    if not pairs: continue
                    price=float(pairs[0].get("priceUsd") or 0)
                    if price<=0 or entry_price<=0: continue
                    change=(price/entry_price-1)*100
                    if change>=float(tp) or change<=-abs(float(sl)):
                        w=await get_wallet(uid,int(wallet_id))
                        if not w: continue
                        # Sell all tracked token amount into WSOL. Fee ATA is for WSOL.
                        q=await get_quote(mint,WSOL,int(token_amount))
                        fee_acc=await fee_ata(SOL_FEE_WALLET,WSOL,SOLANA_RPC_URL)
                        sig=await execute_quote(unseal(w[4]),q,SOLANA_RPC_URL,fee_acc)
                        await record_trade(uid,"solana","risk_exit",mint,str(token_amount),sig,"confirmed",FEE_BPS)
                        await close_position(pid,sig)
                except Exception as e: log.warning("risk position %s: %s",pid,e)
        except Exception as e: log.exception("risk worker cycle failed: %s",e)
        await asyncio.sleep(15)

async def update_copy_cursor(uid,source,sig):
    async with aiosqlite.connect(DB_PATH) as d:
        await d.execute("UPDATE automation_copy SET last_signature=? WHERE tg_id=? AND source_address=?",(sig,uid,source)); await d.commit()

async def list_open_positions():
    async with aiosqlite.connect(DB_PATH) as d:
        cur=await d.execute("SELECT id,tg_id,wallet_id,mint,token_amount,entry_price,tp_pct,sl_pct FROM positions WHERE status='open'")
        return await cur.fetchall()

async def close_position(pid,sig):
    async with aiosqlite.connect(DB_PATH) as d:
        await d.execute("UPDATE positions SET status='closed',exit_tx=?,closed_at=CURRENT_TIMESTAMP WHERE id=?",(sig,pid)); await d.commit()

async def run_automation():
    if not AUTO_TRADING_ENABLED:
        log.warning("Automation workers are disabled. Set AUTO_TRADING_ENABLED=true only after configuring RPC and risk controls.")
        return
    await asyncio.gather(_copy_worker(),_sniper_worker(),_risk_worker())
