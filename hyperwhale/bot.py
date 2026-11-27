import asyncio, html, re, time
from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from .config import *
from .db import *
from .security import seal, unseal
from .wallets import *
from .adapters.evm import get_quote, execute_quote, client as evm_client
from .adapters.solana import get_quote as sol_get_quote, execute_quote as sol_execute_quote, fee_ata
from .scan import scan
from .automation import run_automation

bot=Bot(BOT_TOKEN,default=DefaultBotProperties(parse_mode=ParseMode.HTML)); dp=Dispatcher(); pending={}; trade_quotes={}; sol_trade_quotes={}

def menu():
    k=InlineKeyboardBuilder()
    for label, action in [("⚡ Buy / Swap","buy"),("💸 Sell","sell"),("👛 Wallets","wallets"),("🔎 Token scanner","scan"),("🐋 Copy trading","copy"),("🎯 Sniper","sniper"),("📊 Portfolio","portfolio"),("🧾 Trade history","history"),("⚙️ Settings","settings")]: k.button(text=label,callback_data=action)
    k.adjust(2); return k.as_markup()

@dp.message(CommandStart())
async def start(m):
    await ensure_user(m.from_user.id,m.from_user.username)
    first_name=html.escape(m.from_user.first_name or "Whale")
    welcome=(
        f"🐳 <b>WELCOME TO HYPER WHALE, {first_name.upper()}!</b>\n\n"
        "Your on-chain command centre is ready. Track tokens, manage your wallets and access trading tools — all directly inside Telegram.\n\n"
        "<b>Built for the community by @zarabnb.</b>\n"
        "No subscriptions. No paid tiers. Everyone gets access.\n\n"
        "<i>You're entering a public beta. Crypto trading is risky; use a dedicated wallet, protect your recovery phrase and never trade funds you cannot afford to lose.</i>\n\n"
        "Choose where you want to start 👇"
    )
    await m.answer(welcome,reply_markup=menu())

@dp.callback_query(F.data=="wallets")
async def wallet_menu(c):
    k=InlineKeyboardBuilder()
    for label, action in [("Create EVM wallet","new:evm"),("Create Solana wallet","new:solana"),("Import EVM wallet","import:evm"),("Import Solana wallet","import:solana"),("Watch public address","watch")]: k.button(text=label,callback_data=action)
    k.adjust(1); rows=await list_wallets(c.from_user.id)
    txt="<b>Your wallets</b>\n"+("\n".join(f"#{r[0]} {r[1]} · {r[2]} · <code>{html.escape(r[3])}</code>" for r in rows) if rows else "No wallets yet.")
    await c.message.answer(txt,reply_markup=k.as_markup()); await c.answer()

@dp.callback_query(F.data.startswith("new:"))
async def new_wallet(c):
    ch=c.data.split(":")[1]; addr,key=create_evm() if ch=="evm" else create_sol()
    try: enc=seal(key)
    except Exception as e: await c.message.answer(html.escape(str(e))); await c.answer(); return
    await add_wallet(c.from_user.id,ch,"Trading wallet",addr,enc)
    await c.message.answer(f"Created {ch} wallet: <code>{addr}</code>\n\n<b>Recovery key — shown once:</b>\n<code>{html.escape(key)}</code>\nBack it up offline. Never share it. Telegram is not a cold wallet; fund only a dedicated low-balance wallet after backup.")
    await c.answer()

@dp.callback_query(F.data.startswith("import:"))
async def import_start(c):
    pending[c.from_user.id]=( "import",c.data.split(":")[1] )
    await c.message.answer("Send a private key only for a dedicated low-balance wallet in this private chat. This is less safe than external wallet signing. Never use your main wallet. The message will be deleted where Telegram permits.")
    await c.answer()

@dp.callback_query(F.data=="watch")
async def watch_start(c):
    pending[c.from_user.id]=( "watch","" ); await c.message.answer("Send a public EVM or Solana address to monitor (watch-only). No signing permissions are granted."); await c.answer()

@dp.callback_query(F.data.in_({"buy","sell"}))
async def trade_start(c):
    await c.message.answer("<b>EVM swap format</b>\n<code>chain wallet_id token_in token_out amount_in_wei</code>\nExample: <code>base 1 0xEeeeeEeeeEeEeeEeEeEeeEEEeeeeEeeeeeeeEEeE 0xTOKEN 1000000000000000</code>\n\nA quote will be shown first. Nothing is signed or broadcast until you press Confirm. Native-token amounts are in wei. For Solana use: <code>sol wallet_id input_mint output_mint amount_in_base_units</code>. Both flows require explicit confirmation.")
    await c.answer()

@dp.message(F.text.regexp(r"^(ethereum|base|bnb|arbitrum|polygon|optimism|avalanche|robinhood|xlayer)\s+\d+\s+0x[a-fA-F0-9]{40}\s+0x[a-fA-F0-9]{40}\s+\d+$"))
async def evm_trade(m):
    try:
        chain,wid,tokenin,tokenout,amt=m.text.split(); w=await get_wallet(m.from_user.id,int(wid))
        if not w or w[1]!="evm": await m.answer("Wallet ID not found or not an EVM wallet."); return
        q=await get_quote(chain,w[3],tokenin,tokenout,int(amt))
        key=f"{m.from_user.id}:{int(time.time()*1000)}"; trade_quotes[key]=(chain,w[4],q,m.from_user.id)
        buy=int(q.get("buyAmount",0)); sell=int(q.get("sellAmount",amt)); fee=(q.get("fees") or {}).get("integratorFee") or {}
        kb=InlineKeyboardBuilder(); kb.button(text="✅ Confirm & execute",callback_data="tradeconfirm:"+key); kb.button(text="Cancel",callback_data="tradecancel:"+key); kb.adjust(1)
        await m.answer(f"<b>Quote ready — review before signing</b>\nChain: {html.escape(chain)}\nSell amount (base units): <code>{sell}</code>\nExpected buy amount (base units): <code>{buy}</code>\nPlatform service charge: {FEE_BPS/100:.2f}%\nNetwork gas and any DEX charges are separate.\nFee details: <code>{html.escape(str(fee)[:250])}</code>\n\nConfirm only if the token addresses and amounts are correct. Gas is additional.",reply_markup=kb.as_markup())
    except Exception as e: await m.answer("Quote failed safely: "+html.escape(str(e)))

@dp.callback_query(F.data.startswith("tradecancel:"))
async def trade_cancel(c):
    trade_quotes.pop(c.data.split(":",1)[1],None); await c.message.edit_text("Trade cancelled. No transaction was sent."); await c.answer()

@dp.callback_query(F.data.startswith("tradeconfirm:"))
async def trade_confirm(c):
    key=c.data.split(":",1)[1]; item=trade_quotes.get(key)
    if not item or item[3]!=c.from_user.id: await c.answer("Quote expired or unavailable",show_alert=True); return
    chain,secret,q,uid=item
    await c.answer("Executing…")
    try:
        tx=await execute_quote(chain,unseal(secret),q)
        await record_trade(uid,chain,"swap",q.get("buyToken",""),q.get("sellAmount",""),tx,"confirmed",FEE_BPS)
        await c.message.edit_text(f"✅ <b>Swap confirmed</b>\nChain: {chain}\nTransaction: <code>{tx}</code>\nService charge applied.\nVerify the transaction details on the chain explorer.")
    except Exception as e: await c.message.edit_text("Execution failed: "+html.escape(str(e)))
    finally: trade_quotes.pop(key,None)

@dp.message(F.text.regexp(r"^sol\s+\d+\s+[1-9A-HJ-NP-Za-km-z]{32,44}\s+[1-9A-HJ-NP-Za-km-z]{32,44}\s+\d+$"))
async def sol_trade(m):
    try:
        _,wid,tokenin,tokenout,amount=m.text.split(); w=await get_wallet(m.from_user.id,int(wid))
        if not w or w[1]!="solana": await m.answer("Wallet ID not found or not a Solana wallet."); return
        q=await sol_get_quote(tokenin,tokenout,int(amount))
        fee_acc=await fee_ata(SOL_FEE_WALLET,tokenout,SOLANA_RPC_URL)
        key=f"{m.from_user.id}:{int(time.time()*1000)}"; sol_trade_quotes[key]=(w[4],q,fee_acc,m.from_user.id)
        kb=InlineKeyboardBuilder(); kb.button(text="✅ Confirm Solana swap",callback_data="solconfirm:"+key); kb.button(text="Cancel",callback_data="solcancel:"+key); kb.adjust(1)
        await m.answer(f"<b>Jupiter quote ready</b>\nInput: <code>{html.escape(tokenin)}</code>\nOutput: <code>{html.escape(tokenout)}</code>\nExpected output (base units): <code>{q['outAmount']}</code>\nPlatform service charge: {FEE_BPS/100:.2f}%\nNetwork costs may apply.\nFee account: <code>{fee_acc}</code>\n\nConfirm only after checking the mint addresses. The fee ATA must already exist and be compatible with the output mint.",reply_markup=kb.as_markup())
    except Exception as e: await m.answer("Solana quote failed safely: "+html.escape(str(e)))

@dp.callback_query(F.data.startswith("solcancel:"))
async def sol_cancel(c):
    sol_trade_quotes.pop(c.data.split(":",1)[1],None); await c.message.edit_text("Solana swap cancelled; no transaction sent."); await c.answer()

@dp.callback_query(F.data.startswith("solconfirm:"))
async def sol_confirm(c):
    key=c.data.split(":",1)[1]; item=sol_trade_quotes.get(key)
    if not item or item[3]!=c.from_user.id: await c.answer("Quote expired or unavailable",show_alert=True); return
    secret,q,fee_acc,uid=item; await c.answer("Submitting Solana swap…")
    try:
        sig=await sol_execute_quote(unseal(secret),q,SOLANA_RPC_URL,fee_acc)
        await record_trade(uid,"solana","swap",q.get("outputMint",""),q.get("inAmount",""),sig,"confirmed",FEE_BPS)
        await c.message.edit_text(f"✅ <b>Solana swap confirmed</b>\nSignature: <code>{sig}</code>\nService charge applied. Verify the transaction and token balances on Solscan.")
    except Exception as e: await c.message.edit_text("Solana execution failed or is unconfirmed: "+html.escape(str(e)))
    finally: sol_trade_quotes.pop(key,None)

@dp.callback_query(F.data=="scan")
async def scan_prompt(c): await c.message.answer("Paste a token contract address (EVM or Solana). Scanner reports indexed market data; it is not a security audit."); await c.answer()

@dp.callback_query(F.data=="copy")
async def copy_menu(c):
    kb=InlineKeyboardBuilder(); kb.button(text="Add wallet to watchlist",callback_data="watch")
    await c.message.answer("<b>🐋 Solana copy trading</b>\nUse /automation for setup. Add a source with /copy_add, then /copy_on. It mirrors detected Jupiter swaps only. Use a dedicated wallet and small fixed buy size. EVM copy trading is not enabled.",reply_markup=kb.as_markup()); await c.answer()

@dp.callback_query(F.data=="sniper")
async def sniper_menu(c):
    await c.message.answer("<b>🎯 Solana auto sniper</b>\nUse /sniper_on wallet_id buy_SOL min_liquidity_USD max_pair_age_minutes. Disable with /sniper_off; /kill disables all new automated entries. Requires AUTO_TRADING_ENABLED=true on the server. EVM sniper is not enabled."); await c.answer()

@dp.callback_query(F.data=="portfolio")
async def portfolio(c):
    rows=await list_wallets(c.from_user.id)
    if not rows: await c.message.answer("Create a wallet first."); await c.answer(); return
    lines=["<b>Wallet portfolio</b>"]
    for wid,chain,label,address in rows: lines.append(f"#{wid} {chain} · <code>{html.escape(address)}</code> · balance lookup requires your configured RPC")
    await c.message.answer("\n".join(lines)+"\n\nThis release lists wallet addresses; aggregated token balances and realized/unrealized PnL are not yet available."); await c.answer()

@dp.callback_query(F.data=="history")
async def history(c):
    rows=await trade_history(c.from_user.id)
    await c.message.answer("<b>Recent trades</b>\n"+("\n".join(f"{r[0]} {r[1]} · {r[5]} · <code>{r[4] or '-'}</code>" for r in rows) if rows else "No trades yet.")); await c.answer()

@dp.callback_query(F.data=="settings")
async def settings(c): await c.message.answer(f"EVM fee recipient: <code>{EVM_FEE_WALLET}</code>\nSolana fee wallet: <code>{SOL_FEE_WALLET or 'not configured'}</code>\nTrading routes: Ethereum, Base, BNB, Arbitrum, Polygon, Optimism, Avalanche (RPC + 0x route required). Robinhood Chain and X Layer are not enabled for swaps."); await c.answer()

@dp.message(Command("status"))
async def status(m):
    rows=await list_wallets(m.from_user.id)
    await m.answer(f"<b>HYPER WHALE status</b>\nWallets: {len(rows)}\nAutomated strategies: Solana only; operator global switch controls execution.\nUse /automation for commands and /kill to stop new automated entries.")

@dp.message(Command("copy_add"))
async def copy_add(m):
    parts=(m.text or "").split()
    if len(parts)!=4:
        await m.answer("Usage: /copy_add <source_solana_wallet> <your_solana_wallet_id> <buy_amount_SOL>\nExample: /copy_add WALLET 2 0.02")
        return
    try:
        source,wid,amount=parts[1],int(parts[2]),float(parts[3])
        from solders.pubkey import Pubkey
        Pubkey.from_string(source)
        w=await get_wallet(m.from_user.id,wid)
        if not w or w[1]!="solana": raise ValueError("Destination wallet ID must be one of your Solana wallets")
        if not 0.001<=amount<=1: raise ValueError("Copy size must be between 0.001 and 1 SOL")
        await add_copy_source(m.from_user.id,source,wid,amount)
        await m.answer("🐋 Copy source saved. It will mirror detected Jupiter swaps only when AUTO_TRADING_ENABLED=true and /copy_on is enabled.")
    except Exception as e: await m.answer("Could not add source: "+html.escape(str(e)))

@dp.message(Command("copy_on"))
async def copy_on(m):
    await set_automation_active(m.from_user.id,"copy",True)
    await m.answer("Copy trading enabled for your saved sources. Global AUTO_TRADING_ENABLED must also be true.")

@dp.message(Command("copy_off"))
async def copy_off(m):
    await set_automation_active(m.from_user.id,"copy",False)
    await m.answer("Copy trading disabled.")

@dp.message(Command("sniper_on"))
async def sniper_on(m):
    parts=(m.text or "").split()
    if len(parts)!=5:
        await m.answer("Usage: /sniper_on <solana_wallet_id> <buy_SOL> <min_liquidity_USD> <max_pair_age_minutes>\nExample: /sniper_on 2 0.02 10000 15")
        return
    try:
        wid=int(parts[1]); amount=float(parts[2]); liq=float(parts[3]); age=float(parts[4])
        w=await get_wallet(m.from_user.id,wid)
        if not w or w[1]!="solana": raise ValueError("Choose one of your Solana wallets")
        if not 0.001<=amount<=1 or not 1000<=liq<=10000000 or not 1<=age<=120: raise ValueError("Limits: buy 0.001–1 SOL, liquidity $1k–$10m, pair age 1–120 minutes")
        await add_sniper_config(m.from_user.id,wid,amount,liq,age)
        await m.answer("🎯 Sniper configured and opted in. It only executes if AUTO_TRADING_ENABLED=true. New-pair feeds can be incomplete or delayed; use a dedicated low-balance wallet.")
    except Exception as e: await m.answer("Sniper setup failed: "+html.escape(str(e)))

@dp.message(Command("sniper_off"))
async def sniper_off(m):
    await set_automation_active(m.from_user.id,"sniper",False)
    await m.answer("Sniper disabled.")

@dp.message(Command("risk"))
async def risk(m):
    parts=(m.text or "").split()
    if len(parts)!=3:
        await m.answer("Usage: /risk <take_profit_percent> <stop_loss_percent>\nExample: /risk 30 20")
        return
    try:
        tp,sl=float(parts[1]),float(parts[2])
        if not 1<=tp<=500 or not 1<=sl<=90: raise ValueError("TP must be 1–500%; SL must be 1–90%")
        async with __import__("aiosqlite").connect(DB_PATH) as d:
            await d.execute("UPDATE positions SET tp_pct=?,sl_pct=? WHERE tg_id=? AND status='open'",(tp,sl,m.from_user.id)); await d.commit()
        await m.answer(f"Risk exits updated for your open automated positions: TP {tp:g}% / SL {sl:g}%. Price checks run approximately every 15 seconds; execution is not guaranteed during outages or illiquid markets.")
    except Exception as e: await m.answer("Risk settings failed: "+html.escape(str(e)))

@dp.message(Command("kill"))
async def kill(m):
    await set_automation_active(m.from_user.id,"copy",False)
    await set_automation_active(m.from_user.id,"sniper",False)
    await m.answer("🛑 Emergency stop: your copy trading and sniper entries are disabled. Existing TP/SL position monitoring remains active; it may still execute exits.")

@dp.message(Command("automation"))
async def automation_help(m):
    await m.answer("<b>HYPER WHALE automation commands</b>\n/copy_add address wallet_id buy_SOL — add Solana wallet to copy\n/copy_on — enable copy entries\n/copy_off — disable copy entries\n/sniper_on wallet_id buy_SOL min_liquidity_USD max_age_min — enable new-pair sniper\n/sniper_off — disable sniper\n/risk TP_percent SL_percent — update open-position exits\n/kill — emergency stop new automated entries\n\nAutomation is Solana-only in this release. EVM swaps remain manual. Global AUTO_TRADING_ENABLED must be enabled by the operator.")

@dp.message(Command("admin"))
async def admin(m):
    if m.from_user.id!=OWNER_ID or not OWNER_ID: return
    u,w,t=await stats()
    await m.answer(f"<b>ADMIN</b>\nUsers: {u}\nWallets: {w}\nTrades logged: {t}\nFee: {FEE_BPS/100:.2f}%\nEVM recipient: <code>{EVM_FEE_WALLET}</code>\nSolana fee wallet: <code>{SOL_FEE_WALLET or 'NOT SET'}</code>")

async def text_handler(m):
    st=pending.pop(m.from_user.id,None)
    if st:
        action,ch=st; raw=(m.text or "").strip()
        if action=="watch":
            if not re.fullmatch(r"0x[a-fA-F0-9]{40}|[1-9A-HJ-NP-Za-km-z]{32,44}",raw): await m.answer("That doesn't look like a valid public address."); return
            async with __import__("aiosqlite").connect(DB_PATH) as d:
                await d.execute("INSERT INTO watchlist(tg_id,chain,address,label) VALUES(?,?,?,?)",(m.from_user.id,"auto",raw,"tracked")); await d.commit()
            await m.answer("Watch-only address saved. No automatic trades will be made."); return
        try:
            addr,key=import_evm(raw) if ch=="evm" else import_sol(raw)
            await add_wallet(m.from_user.id,ch,"Imported trading wallet",addr,seal(key)); await m.answer(f"Imported wallet: <code>{addr}</code>")
        except Exception as e: await m.answer("Import failed: "+html.escape(str(e)))
        finally:
            try: await m.delete()
            except Exception: pass
        return
    raw=(m.text or "").strip()
    if raw and (raw.startswith("0x") or re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{32,44}",raw)):
        await m.answer("🧠 <b>HYPER WHALE AI is scanning indexed token data…</b>")
        try: await m.answer(await scan(raw),parse_mode="HTML")
        except Exception as e: await m.answer("Scan failed: "+html.escape(str(e)))

dp.message()(text_handler)

async def main():
    if not BOT_TOKEN: raise RuntimeError("BOT_TOKEN missing")
    if not ENC_KEY: raise RuntimeError("WALLET_ENCRYPTION_KEY missing; generate a Fernet key before startup")
    await init_db()
    worker=asyncio.create_task(run_automation())
    try: await dp.start_polling(bot)
    finally:
        worker.cancel()
        await bot.session.close()
if __name__=="__main__": asyncio.run(main())
