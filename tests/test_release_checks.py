import ast
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def test_all_python_files_parse():
    for p in ROOT.rglob('*.py'):
        ast.parse(p.read_text())
def test_automation_is_opt_in_by_default():
    cfg=(ROOT/'hyperwhale/config.py').read_text()
    assert 'AUTO_TRADING_ENABLED=os.getenv("AUTO_TRADING_ENABLED","false")' in cfg
def test_automation_engines_present():
    src=(ROOT/'hyperwhale/automation.py').read_text()
    assert 'async def _copy_worker' in src
    assert 'async def _sniper_worker' in src
    assert 'async def _risk_worker' in src
def test_user_safety_controls_present():
    src=(ROOT/'hyperwhale/bot.py').read_text()
    for command in ['copy_add','copy_on','copy_off','sniper_on','sniper_off','risk','kill']:
        assert f'Command("{command}")' in src
def test_fee_configuration():
    cfg=(ROOT/'hyperwhale/config.py').read_text()
    assert 'PLATFORM_FEE_BPS' in cfg
    assert 'FJSFnHYqEYSw3ALUaWLDQXqWZoaVH9nCf9j7Cyn1aU6S' in cfg or 'SOLANA_FEE_WALLET' in cfg
def test_copy_does_not_replay_historical_transactions():
    src=(ROOT/'hyperwhale/automation.py').read_text()
    assert 'Seed cursor at setup time' in src
    assert 'await update_copy_cursor(uid,source,sigs[0]["signature"]); continue' in src

def test_daily_cap_and_liquidity_guard():
    src=(ROOT/'hyperwhale/automation.py').read_text()
    assert 'MAX_AUTOMATION_DAILY_SOL' in src
    assert 'MIN_AUTOMATION_LIQUIDITY_USD' in src
def test_public_branding():
    src=(ROOT/'hyperwhale/bot.py').read_text()
    assert 'HYPER WHALE' in src
    assert 'Command("status")' in src


def test_all_features_are_free_no_subscription_menu_or_invoice():
    src=(ROOT/'hyperwhale/bot.py').read_text()
    assert 'premium' not in src.lower()
    assert 'send_invoice' not in src
    assert 'pre_checkout_query' not in src
    assert 'LabeledPrice' not in src

def test_default_platform_fee_is_three_percent():
    cfg=(ROOT/'hyperwhale/config.py').read_text()
    env=(ROOT/'.env.example').read_text()
    assert 'FEE_BPS=int(os.getenv("PLATFORM_FEE_BPS","300"))' in cfg
    assert 'PLATFORM_FEE_BPS=300' in env


def test_start_has_welcome_and_builder_credit():
    src=(ROOT/'hyperwhale/bot.py').read_text()
    assert 'WELCOME TO HYPER WHALE' in src
    assert 'Built for the community by @zarabnb.' in src
    assert 'No subscriptions. No paid tiers.' in src


def test_automation_trade_records_use_configured_fee():
    src=(ROOT/'hyperwhale/automation.py').read_text()
    assert 'FEE_BPS' in src
    assert '"confirmed",400)' not in src


def test_welcome_is_fee_free_and_trade_quote_discloses_charge():
    src=(ROOT/'hyperwhale/bot.py').read_text()
    welcome=src.split('@dp.message(CommandStart())',1)[1].split('@dp.callback_query',1)[0]
    assert 'fee' not in welcome.lower()
    assert 'Platform service charge: {FEE_BPS/100:.2f}%' in src
