# HYPER WHALE — Telegram Trading Bot (Public Beta)

Hyper Whale is a Telegram-only multichain trading bot package. It has no website.

## Included

- Telegram bot UI, SQLite user/wallet/trade/payment storage.
- EVM and Solana wallet generation/import with Fernet encryption at rest.
- DexScreener token market-data lookup.
- Quote → explicit confirmation → execution for configured EVM 0x routes and Solana Jupiter routes.
- 3% configured platform fee on supported swaps and EVM/Solana fee recipients. No subscriptions, premium tiers, or paid feature gates; all bot features are free to access.
- Admin statistics, trade history and public-address watchlist.
- **Opt-in Solana copy trading**: polls watched addresses, looks for Jupiter swaps, identifies positive token balance deltas, then executes the configured fixed-size buy.
- **Opt-in Solana new-pair sniper**: watches DexScreener latest token profiles and filters by liquidity and pair age before buying.
- **Solana TP/SL monitor**: checks indexed token prices and submits an exit when a position crosses its configured threshold.
- Per-user `/kill` to disable new copy/sniper entries. Existing TP/SL exits continue to be monitored.
- Docker packaging and environment-based configuration.

## Important limits

This is a **public beta candidate, not a production-certified financial service**. It has not passed a live funded-wallet transaction test, independent security audit, or load test. The bot holds decrypted signing authority in its runtime for imported/generated wallets. This is a custodial-risk architecture; users must use dedicated low-balance wallets and must never use a main wallet. Do not publicly solicit deposits or claim audited/production-safe status.

Automated copy, sniper and TP/SL engines in this package are **Solana-only**. EVM manual swaps are supported where 0x routes and RPCs are configured; EVM copy/sniper/TP-SL automation is not implemented. Robinhood Chain and X Layer are intentionally disabled for trading until routing is verified. Copy-trading detection is heuristic and only mirrors transactions identified as Jupiter swaps; it can miss or misclassify activity. DexScreener feeds/prices may be delayed or incomplete. TP/SL execution is best-effort and cannot guarantee a fill or a stop price.

Automation is globally disabled by default. The operator must explicitly set `AUTO_TRADING_ENABLED=true` after private end-to-end testing. Each user must also opt in using commands. The 3% fee configuration must be independently verified on-chain for each route. The Solana fee wallet's associated token account must exist for each output mint used for a fee.

## Environment setup

1. Copy `.env.example` to `.env`.
2. Set `BOT_TOKEN`, `OWNER_TELEGRAM_ID`, `WALLET_ENCRYPTION_KEY`, RPC endpoints and `ZEROX_API_KEY`.
3. Generate the encryption key locally:

   ```bash
   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```

4. Install and start:

   ```bash
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   python -m hyperwhale.bot
   ```

Use Python 3.11 or 3.12. Keep `.env`, wallet backups and database files private. Back up the encryption key separately; losing it makes encrypted wallet secrets unrecoverable.

## Automation commands (Solana only)

- `/automation` — help
- `/copy_add <source_solana_wallet> <your_solana_wallet_id> <buy_amount_SOL>`
- `/copy_on` and `/copy_off`
- `/sniper_on <wallet_id> <buy_SOL> <min_liquidity_USD> <max_pair_age_minutes>`
- `/sniper_off`
- `/risk <take_profit_percent> <stop_loss_percent>` — applies to open automated positions
- `/kill` — disables new copy/sniper entries for that user

The worker runs only if the server has `AUTO_TRADING_ENABLED=true`. Use strict RPC providers; the public Solana RPC is rate-limited and unsuitable for a public bot.

## Docker

```bash
docker build -t hyper-whale .
docker run --env-file .env -v hyper-whale-data:/app/data hyper-whale
```

Set `DATABASE_PATH=/app/data/hyper_whale.db`. Run one polling instance only. For public traffic, use a managed persistent database, encrypted backups, secrets manager, monitoring, rate limits and an incident-response plan.

## Before public real-money launch

- Independent audit of wallet custody, encryption, transaction construction, fee handling and authorization.
- Verify the 3% fee recipient and exact amount in successful on-chain transactions.
- Test buy, sell, copy, sniper, TP and SL using tiny amounts on every route you enable.
- Add user-level daily spend/loss limits and enforce them server-side before enabling automation.
- Add abuse/rate controls, monitoring, alerts, privacy notice, terms, support and jurisdictional review.
- Never promise profit, execution price or guaranteed stop-loss behavior.
