import os,sys
from pathlib import Path
os.environ.setdefault("BUSINESS_DATE","2026-12-14")
os.environ.setdefault("NDR_LLM_PROVIDER","disabled")
os.environ.setdefault("NDR_CHECKPOINT_DRIVER","memory")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT / "backend" / "app"))
sys.path.insert(1,str(ROOT))
os.environ.setdefault("OPS_USERNAME","test-operator")
os.environ.setdefault("OPS_PASSWORD","test-operator-password")
from cryptography.fernet import Fernet
os.environ.setdefault('PII_ENCRYPTION_KEY', Fernet.generate_key().decode())
