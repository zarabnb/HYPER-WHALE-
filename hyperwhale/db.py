import aiosqlite
from .config import DB_PATH
async def init_db():
 async with aiosqlite.connect(DB_PATH) as d:
  await d.executescript('''
  CREATE TABLE IF NOT EXISTS users(tg_id INTEGER PRIMARY KEY, username TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP, premium_until INTEGER DEFAULT 0);
  CREATE TABLE IF NOT EXISTS wallets(id INTEGER PRIMARY KEY AUTOINCREMENT,tg_id INTEGER,chain TEXT,label TEXT,address TEXT,secret TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP);
  CREATE TABLE IF NOT EXISTS prefs(tg_id INTEGER PRIMARY KEY,chain TEXT DEFAULT 'solana',slippage_bps INTEGER DEFAULT 150,buy_amount TEXT DEFAULT '0.05');
  CREATE TABLE IF NOT EXISTS watchlist(id INTEGER PRIMARY KEY AUTOINCREMENT,tg_id INTEGER,chain TEXT,address TEXT,label TEXT);
  CREATE TABLE IF NOT EXISTS trades(id INTEGER PRIMARY KEY AUTOINCREMENT,tg_id INTEGER,chain TEXT,side TEXT,token TEXT,amount TEXT,tx_hash TEXT,status TEXT,fee_bps INTEGER,created_at TEXT DEFAULT CURRENT_TIMESTAMP);
  CREATE TABLE IF NOT EXISTS payments(id INTEGER PRIMARY KEY AUTOINCREMENT,tg_id INTEGER,charge_id TEXT UNIQUE,amount INTEGER,currency TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP);
  '''); await d.commit()
async def ensure_user(uid,username):
 async with aiosqlite.connect(DB_PATH) as d:
  await d.execute("INSERT OR IGNORE INTO users(tg_id,username) VALUES(?,?)",(uid,username or ""))
  await d.execute("INSERT OR IGNORE INTO prefs(tg_id) VALUES(?)",(uid,)); await d.commit()
async def add_wallet(uid,chain,label,address,secret):
 async with aiosqlite.connect(DB_PATH) as d:
  await d.execute("INSERT INTO wallets(tg_id,chain,label,address,secret) VALUES(?,?,?,?,?)",(uid,chain,label,address,secret)); await d.commit()
async def list_wallets(uid):
 async with aiosqlite.connect(DB_PATH) as d:
  c=await d.execute("SELECT id,chain,label,address FROM wallets WHERE tg_id=?",(uid,)); return await c.fetchall()
async def get_wallet(uid,wid):
 async with aiosqlite.connect(DB_PATH) as d:
  c=await d.execute("SELECT id,chain,label,address,secret FROM wallets WHERE tg_id=? AND id=?",(uid,wid)); return await c.fetchone()
async def set_chain(uid,chain):
 async with aiosqlite.connect(DB_PATH) as d: await d.execute("UPDATE prefs SET chain=? WHERE tg_id=?",(chain,uid)); await d.commit()
async def get_prefs(uid):
 async with aiosqlite.connect(DB_PATH) as d:
  c=await d.execute("SELECT chain,slippage_bps,buy_amount FROM prefs WHERE tg_id=?",(uid,)); return await c.fetchone()
async def record_trade(uid,chain,side,token,amount,tx,status,fee):
 async with aiosqlite.connect(DB_PATH) as d:
  await d.execute("INSERT INTO trades(tg_id,chain,side,token,amount,tx_hash,status,fee_bps) VALUES(?,?,?,?,?,?,?,?)",(uid,chain,side,token,amount,tx,status,fee)); await d.commit()
async def trade_history(uid,limit=10):
 async with aiosqlite.connect(DB_PATH) as d:
  c=await d.execute("SELECT chain,side,token,amount,tx_hash,status,created_at FROM trades WHERE tg_id=? ORDER BY id DESC LIMIT ?",(uid,limit)); return await c.fetchall()
async def set_premium(uid,until):
 async with aiosqlite.connect(DB_PATH) as d: await d.execute("UPDATE users SET premium_until=? WHERE tg_id=?",(until,uid)); await d.commit()
async def is_premium(uid,owner_id):
 if uid==owner_id and owner_id: return True
 import time
 async with aiosqlite.connect(DB_PATH) as d:
  c=await d.execute("SELECT premium_until FROM users WHERE tg_id=?",(uid,)); r=await c.fetchone()
  return bool(r and r[0]>int(time.time()))
async def stats():
 async with aiosqlite.connect(DB_PATH) as d:
  u=(await (await d.execute("SELECT COUNT(*) FROM users")).fetchone())[0]
  w=(await (await d.execute("SELECT COUNT(*) FROM wallets")).fetchone())[0]
  t=(await (await d.execute("SELECT COUNT(*) FROM trades")).fetchone())[0]
  return u,w,t

async def _ensure_automation_schema():
 async with aiosqlite.connect(DB_PATH) as d:
  await d.executescript('''
  CREATE TABLE IF NOT EXISTS automation_copy(id INTEGER PRIMARY KEY AUTOINCREMENT,tg_id INTEGER,source_address TEXT,wallet_id INTEGER,buy_sol REAL,last_signature TEXT,active INTEGER DEFAULT 1,UNIQUE(tg_id,source_address));
  CREATE TABLE IF NOT EXISTS automation_sniper(tg_id INTEGER PRIMARY KEY,wallet_id INTEGER,buy_sol REAL,min_liquidity REAL,max_age_minutes REAL,active INTEGER DEFAULT 1);
  CREATE TABLE IF NOT EXISTS positions(id INTEGER PRIMARY KEY AUTOINCREMENT,tg_id INTEGER,wallet_id INTEGER,mint TEXT,token_amount TEXT,entry_price REAL,tp_pct REAL DEFAULT 30,sl_pct REAL DEFAULT 20,source TEXT,status TEXT DEFAULT 'open',entry_tx TEXT,exit_tx TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP,closed_at TEXT);
  CREATE TABLE IF NOT EXISTS automation_events(id INTEGER PRIMARY KEY AUTOINCREMENT,tg_id INTEGER,kind TEXT,event_key TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP,UNIQUE(tg_id,kind,event_key));
  '''); await d.commit()

async def add_copy_source(uid,source,wallet_id,buy_sol):
 await _ensure_automation_schema()
 async with aiosqlite.connect(DB_PATH) as d:
  await d.execute("INSERT INTO automation_copy(tg_id,source_address,wallet_id,buy_sol,active) VALUES(?,?,?,?,1) ON CONFLICT(tg_id,source_address) DO UPDATE SET wallet_id=excluded.wallet_id,buy_sol=excluded.buy_sol,active=1",(uid,source,wallet_id,buy_sol)); await d.commit()

async def set_automation_active(uid,kind,active):
 await _ensure_automation_schema()
 table="automation_copy" if kind=="copy" else "automation_sniper"
 async with aiosqlite.connect(DB_PATH) as d:
  await d.execute(f"UPDATE {table} SET active=? WHERE tg_id=?",(1 if active else 0,uid)); await d.commit()

async def add_sniper_config(uid,wallet_id,buy_sol,min_liq,max_age):
 await _ensure_automation_schema()
 async with aiosqlite.connect(DB_PATH) as d:
  await d.execute("INSERT INTO automation_sniper(tg_id,wallet_id,buy_sol,min_liquidity,max_age_minutes,active) VALUES(?,?,?,?,?,1) ON CONFLICT(tg_id) DO UPDATE SET wallet_id=excluded.wallet_id,buy_sol=excluded.buy_sol,min_liquidity=excluded.min_liquidity,max_age_minutes=excluded.max_age_minutes,active=1",(uid,wallet_id,buy_sol,min_liq,max_age)); await d.commit()

async def list_active_automation(kind):
 await _ensure_automation_schema()
 async with aiosqlite.connect(DB_PATH) as d:
  if kind=="copy":
   cur=await d.execute("SELECT tg_id,source_address,wallet_id,buy_sol,last_signature FROM automation_copy WHERE active=1")
  else:
   cur=await d.execute("SELECT tg_id,wallet_id,buy_sol,min_liquidity,max_age_minutes FROM automation_sniper WHERE active=1")
  return await cur.fetchall()

async def add_position(uid,wallet_id,mint,token_amount,entry_price,source,tp=30,sl=20):
 await _ensure_automation_schema()
 async with aiosqlite.connect(DB_PATH) as d:
  await d.execute("INSERT INTO positions(tg_id,wallet_id,mint,token_amount,entry_price,source,tp_pct,sl_pct) VALUES(?,?,?,?,?,?,?,?)",(uid,wallet_id,mint,str(token_amount),float(entry_price),source,tp,sl)); await d.commit()

async def event_seen(uid,kind,event_key):
 await _ensure_automation_schema()
 async with aiosqlite.connect(DB_PATH) as d:
  cur=await d.execute("SELECT 1 FROM automation_events WHERE tg_id=? AND kind=? AND event_key=?",(uid,kind,event_key))
  return bool(await cur.fetchone())

async def mark_event(uid,kind,event_key):
 await _ensure_automation_schema()
 async with aiosqlite.connect(DB_PATH) as d:
  await d.execute("INSERT OR IGNORE INTO automation_events(tg_id,kind,event_key) VALUES(?,?,?)",(uid,kind,event_key)); await d.commit()
