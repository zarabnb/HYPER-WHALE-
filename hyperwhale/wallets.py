from eth_account import Account
from solders.keypair import Keypair
from base58 import b58encode,b58decode
def create_evm():
 a=Account.create(); return a.address,a.key.hex()
def import_evm(key):
 a=Account.from_key(key.strip()); return a.address,a.key.hex()
def create_sol():
 k=Keypair(); return str(k.pubkey()),b58encode(bytes(k)).decode()
def import_sol(key):
 k=Keypair.from_bytes(b58decode(key.strip())); return str(k.pubkey()),b58encode(bytes(k)).decode()
