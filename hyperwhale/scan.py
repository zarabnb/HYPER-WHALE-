import httpx
async def scan(ca):
 async with httpx.AsyncClient(timeout=15) as c:
  r=await c.get("https://api.dexscreener.com/latest/dex/tokens/"+ca); r.raise_for_status(); pairs=r.json().get("pairs") or []
 if not pairs:return "No indexed pairs found for this contract."
 pairs.sort(key=lambda p:float((p.get("liquidity") or {}).get("usd") or 0),reverse=True)
 out=[]
 for p in pairs[:5]:
  t=p.get("baseToken") or {}; liq=float((p.get("liquidity") or {}).get("usd") or 0)
  out.append(f"<b>{t.get('name','?')} ({t.get('symbol','?')})</b> · {p.get('chainId','?')}\nPrice ${p.get('priceUsd') or 'n/a'} · Liquidity ${liq:,.0f} · FDV ${float(p.get('fdv') or 0):,.0f}")
 return "\n\n".join(out)+"\n\n<i>Market data only, not an audit.</i>"
