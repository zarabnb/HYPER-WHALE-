from cryptography.fernet import Fernet
from .config import ENC_KEY
def box():
    if not ENC_KEY: raise RuntimeError("WALLET_ENCRYPTION_KEY missing; wallet operations disabled.")
    try: return Fernet(ENC_KEY.encode())
    except Exception as e: raise RuntimeError("Invalid Fernet encryption key.") from e
def seal(s:str)->str: return box().encrypt(s.encode()).decode()
def unseal(s:str)->str: return box().decrypt(s.encode()).decode()
