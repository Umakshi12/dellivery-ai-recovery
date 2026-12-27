import json, os, sqlite3, threading, uuid
from datetime import datetime, timezone
from cryptography.fernet import Fernet, InvalidToken
from .pii import mask_pii
DB=os.getenv('DATABASE_PATH','dellivery.db'); lock=threading.RLock()

def _fernet():
 key=os.getenv("PII_ENCRYPTION_KEY")
 if not key:
  if os.getenv("APP_ENV","").lower()=="production":
   raise RuntimeError("PII_ENCRYPTION_KEY is required in production")
  return None
 return Fernet(key.encode())

def _encrypt_context(value):
 raw=json.dumps(value,ensure_ascii=False)
 cipher=_fernet()
 return "fernet:"+cipher.encrypt(raw.encode()).decode() if cipher else raw

def _decrypt_context(value):
 raw=value or "{}"
 if raw.startswith("fernet:"):
  cipher=_fernet()
  if not cipher: raise RuntimeError("PII_ENCRYPTION_KEY is required to read encrypted conversation context")
  try: raw=cipher.decrypt(raw[7:].encode()).decode()
  except InvalidToken as exc: raise RuntimeError("Unable to decrypt conversation context; check PII_ENCRYPTION_KEY") from exc
 return json.loads(raw)

def conn():
 c=sqlite3.connect(DB,check_same_thread=False); c.row_factory=sqlite3.Row; return c

def init():
 with lock,conn() as c:
  c.executescript("""CREATE TABLE IF NOT EXISTS conversations(id TEXT PRIMARY KEY, awb TEXT, ndr_id TEXT, brand TEXT, language TEXT, reason TEXT, status TEXT, state TEXT, context TEXT, phone_hash TEXT, created_at TEXT, updated_at TEXT, human_takeover INTEGER DEFAULT 0, opted_out INTEGER DEFAULT 0);
  CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id TEXT, role TEXT, text TEXT, created_at TEXT);
  CREATE TABLE IF NOT EXISTS timeline(id INTEGER PRIMARY KEY AUTOINCREMENT, awb TEXT, conversation_id TEXT, event TEXT, detail TEXT, created_at TEXT);
  CREATE TABLE IF NOT EXISTS operations(operation_id TEXT PRIMARY KEY, awb TEXT, action TEXT, status TEXT, result TEXT, created_at TEXT);
  CREATE TABLE IF NOT EXISTS optouts(phone_hash TEXT PRIMARY KEY, created_at TEXT);
  CREATE TABLE IF NOT EXISTS brand_configs(brand TEXT PRIMARY KEY, config TEXT NOT NULL, updated_at TEXT);
  CREATE TABLE IF NOT EXISTS telegram_links(chat_id TEXT PRIMARY KEY, conversation_id TEXT, awb TEXT, created_at TEXT);""")
  cols={r['name'] for r in c.execute('PRAGMA table_info(conversations)')}
  if 'phone_hash' not in cols: c.execute('ALTER TABLE conversations ADD COLUMN phone_hash TEXT')
  # Encrypt legacy/plaintext context rows when an encryption key is configured.
  cipher=_fernet()
  if cipher:
   for row in c.execute("SELECT id,context FROM conversations").fetchall():
    raw=row["context"] or "{}"
    if not raw.startswith("fernet:"):
     encrypted="fernet:"+cipher.encrypt(raw.encode()).decode()
     c.execute("UPDATE conversations SET context=? WHERE id=?",(encrypted,row["id"]))

def add_event(awb,cid,event,detail=''):
 with lock,conn() as c: c.execute('INSERT INTO timeline(awb,conversation_id,event,detail,created_at) VALUES(?,?,?,?,?)',(awb,cid,event,mask_pii(detail),datetime.now(timezone.utc).isoformat()))

def add_message(cid,role,text):
 # Raw customer content is never persisted. PII masking applies to both roles.
 safe=mask_pii(text)
 now=datetime.now(timezone.utc).isoformat()
 with lock,conn() as c:
  row=c.execute('SELECT awb FROM conversations WHERE id=?',(cid,)).fetchone()
  c.execute('INSERT INTO messages(conversation_id,role,text,created_at) VALUES(?,?,?,?)',(cid,role,safe,now))
  if row: c.execute('INSERT INTO timeline(awb,conversation_id,event,detail,created_at) VALUES(?,?,?,?,?)',(row['awb'],cid,'CUSTOMER_MESSAGE' if role=='customer' else 'AGENT_MESSAGE','message content redacted',now))

def create_conversation(awb,ndr,language='en'):
 import hashlib, hmac
 cid=str(uuid.uuid4()); now=datetime.now(timezone.utc).isoformat()
 phone=(ndr.get('customer') or {}).get('phone','')
 hash_secret=os.getenv('OPTOUT_HASH_SECRET') or os.getenv('TMS_API_KEY') or 'local-development-only-change-me'
 phone_hash=hmac.new(hash_secret.encode(),str(phone).encode(),hashlib.sha256).hexdigest() if phone else None
 with lock,conn() as c:
  legacy_hash=hashlib.sha256(str(phone).encode()).hexdigest() if phone else None
  opted=bool(phone_hash and c.execute('SELECT 1 FROM optouts WHERE phone_hash IN (?,?)',(phone_hash,legacy_hash)).fetchone())
  c.execute('INSERT INTO conversations(id,awb,ndr_id,brand,language,reason,status,state,context,phone_hash,created_at,updated_at,opted_out) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(cid,awb,ndr.get('ndr_id'),ndr.get('brand'),language,'[REDACTED]' if ndr.get('reason_code') is None else ndr.get('reason_code'),'opted_out' if opted else 'active','OPTED_OUT' if opted else 'STARTED','{}',phone_hash,now,now,1 if opted else 0))
 return cid

def get_conversation(cid):
 with conn() as c:
  r=c.execute('SELECT * FROM conversations WHERE id=?',(cid,)).fetchone(); return dict(r) if r else None

def update_conversation(cid,**kw):
 kw['updated_at']=datetime.now(timezone.utc).isoformat(); fields=','.join(f'{k}=?' for k in kw)
 with lock,conn() as c: c.execute(f'UPDATE conversations SET {fields} WHERE id=?',(*kw.values(),cid))

def get_context(row): return _decrypt_context(row.get('context') or '{}')
def set_context(cid,ctx): update_conversation(cid,context=_encrypt_context(ctx))
def messages(cid):
 with conn() as c: return [dict(x) for x in c.execute('SELECT * FROM messages WHERE conversation_id=? ORDER BY id',(cid,))]
def timeline(awb):
 with conn() as c: return [dict(x) for x in c.execute('SELECT * FROM timeline WHERE awb=? ORDER BY id DESC',(awb,))]
def list_conversations():
 with conn() as c: return [dict(x) for x in c.execute('SELECT * FROM conversations ORDER BY updated_at DESC')]
def operation(oid):
 with conn() as c:
  r=c.execute('SELECT * FROM operations WHERE operation_id=?',(oid,)).fetchone(); return dict(r) if r else None
def _safe_audit_value(value,key=''):
 sensitive={'address','customer','phone','pincode','pin','email','name','landmark','line1','payment_link'}
 if key.lower() in sensitive: return '[REDACTED]'
 if isinstance(value,dict): return {str(k):_safe_audit_value(v,str(k)) for k,v in value.items()}
 if isinstance(value,list): return [_safe_audit_value(v,key) for v in value]
 if isinstance(value,str): return mask_pii(value)
 return value

def save_operation(oid,awb,action,status,result):
 safe_result=_safe_audit_value(result)
 with lock,conn() as c: c.execute('INSERT OR REPLACE INTO operations VALUES(?,?,?,?,?,?)',(oid,awb,action,status,json.dumps(safe_result,default=str),datetime.now(timezone.utc).isoformat()))
def add_optout(phone_hash):
 with lock,conn() as c: c.execute('INSERT OR IGNORE INTO optouts VALUES(?,?)',(phone_hash,datetime.now(timezone.utc).isoformat()))
def get_by_ndr(ndr_id):
 with conn() as c:
  r=c.execute('SELECT * FROM conversations WHERE ndr_id=?',(ndr_id,)).fetchone(); return dict(r) if r else None
def save_brand_config(brand,config):
 with lock,conn() as c: c.execute('INSERT OR REPLACE INTO brand_configs VALUES(?,?,?)',(brand,json.dumps(config,ensure_ascii=False),datetime.now(timezone.utc).isoformat()))
def get_brand_configs():
 with conn() as c: return {r['brand']:json.loads(r['config']) for r in c.execute('SELECT * FROM brand_configs')}

# --- Telegram channel links -------------------------------------------------
def tg_link(chat_id):
 with conn() as c:
  r=c.execute('SELECT * FROM telegram_links WHERE chat_id=?',(str(chat_id),)).fetchone(); return dict(r) if r else None

def tg_link_by_conversation(cid):
 with conn() as c:
  r=c.execute('SELECT * FROM telegram_links WHERE conversation_id=?',(cid,)).fetchone(); return dict(r) if r else None

def tg_save(chat_id,conversation_id=None,awb=None):
 now=datetime.now(timezone.utc).isoformat()
 with lock,conn() as c:
  c.execute('INSERT OR REPLACE INTO telegram_links(chat_id,conversation_id,awb,created_at) VALUES(?,?,?,?)',(str(chat_id),conversation_id,awb,now))

def tg_delete(chat_id):
 with lock,conn() as c: c.execute('DELETE FROM telegram_links WHERE chat_id=?',(str(chat_id),))
