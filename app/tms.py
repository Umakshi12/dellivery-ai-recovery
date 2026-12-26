from __future__ import annotations
import asyncio, hashlib, json, os, random, time
import httpx

class RateLimiter:
    def __init__(self, rate=28):
        self.rate=rate; self.tokens=rate; self.updated=time.monotonic(); self.lock=asyncio.Lock()
    async def acquire(self):
        async with self.lock:
            now=time.monotonic(); self.tokens=min(self.rate,self.tokens+(now-self.updated)*self.rate/60); self.updated=now
            if self.tokens<1:
                await asyncio.sleep((1-self.tokens)*60/self.rate); self.tokens=0; self.updated=time.monotonic()
            else: self.tokens-=1

class TMSClient:
    """Configurable adapter: rate limit, retry/backoff, pagination and idempotent writes."""
    _shared_limiters={}
    def __init__(self, base_url=None, api_key=None):
        self.base=(base_url or os.getenv('TMS_BASE_URL','')).rstrip('/')
        self.key=api_key or os.getenv('TMS_API_KEY','')
        self.limiter=self._shared_limiters.setdefault(self.key,RateLimiter(int(os.getenv('TMS_RPM','28'))))
        self.timeout=float(os.getenv('TMS_TIMEOUT','12'))
        self.paths={
          'ndr':os.getenv('TMS_NDR_PATH','/v1/ndr'),
          'shipment':os.getenv('TMS_SHIPMENT_PATH','/v1/shipments/{awb}'),
          'reattempt':os.getenv('TMS_REATTEMPT_PATH','/v1/shipments/{awb}/reattempt'),
          'address':os.getenv('TMS_ADDRESS_PATH','/v1/shipments/{awb}/address'),
          'prepaid':os.getenv('TMS_PREPAID_PATH','/v1/shipments/{awb}/payment-mode'),
          'rto':os.getenv('TMS_RTO_PATH','/v1/shipments/{awb}/rto'),
          'optout':os.getenv('TMS_OPTOUT_PATH','/v1/shipments/{awb}/opt-out'),
          'pincode':os.getenv('TMS_PINCODE_PATH','/v1/pincodes/{pincode}')}
    def configured(self): return bool(self.base and self.key)
    async def request(self, method, path, *, params=None, payload=None, idem=None):
        if not self.configured(): raise RuntimeError('TMS_BASE_URL and TMS_API_KEY are required')
        auth_header=os.getenv('TMS_AUTH_HEADER','Authorization'); scheme=os.getenv('TMS_AUTH_SCHEME','Bearer')
        headers={auth_header:(f'{scheme} {self.key}' if scheme else self.key),'Accept':'application/json'}
        if idem: headers['Idempotency-Key']=idem
        last=None
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for attempt in range(5):
                await self.limiter.acquire()
                try:
                    r=await client.request(method,self.base+path,headers=headers,params=params,json=payload)
                    if r.status_code==429:
                        # The sandbox sends Retry-After up to ~50s; honour it instead of capping at 30.
                        await asyncio.sleep(min(float(r.headers.get('Retry-After','2')),60))
                        if attempt==4: break
                        continue
                    if r.status_code>=500:
                        await asyncio.sleep(min(.4*2**attempt+random.random()*.15,5)); continue
                    r.raise_for_status(); return r.json() if r.content else {}
                except (httpx.TimeoutException,httpx.NetworkError) as e:
                    last=e; await asyncio.sleep(min(.4*2**attempt+random.random()*.15,5))
                except httpx.HTTPStatusError: raise
        raise RuntimeError(f'TMS request failed after retries: {last}')
    async def get_ndr(self, awb=None):
        page=1; out=[]
        while True:
            data=await self.request('GET',self.paths['ndr'],params={'page':page,'per_page':50,**({'awb':awb} if awb else {})})
            rows=data if isinstance(data,list) else data.get('data',data.get('items',data.get('results',[])))
            if isinstance(rows,dict): rows=rows.get('items',[])
            out.extend(rows or [])
            if not rows: break
            if isinstance(data,dict):
                nxt=data.get('next_page')
                if nxt is None and 'next_page' not in data: nxt=data.get('next')
                if not nxt: break
            page+=1
            if page>1000: break
        if awb: return next((x for x in out if x.get('awb')==awb),None)
        return out
    async def get_shipment(self,awb): return await self.request('GET',self.paths['shipment'].format(awb=awb))
    async def check_pincode(self,pincode): return await self.request('GET',self.paths['pincode'].format(pincode=pincode))
    def _reconciled(self, action, state, payload):
        """Value-based check: only a real state change counts as success.

        Substring matching on the shipment body is unsafe - the keys
        "address", "payment_mode" and "opted_out" are present on every
        shipment, so a naive fingerprint would confirm writes that never
        happened. Verified against the live sandbox contract.
        """
        st = state or {}
        timeline = " ".join(f"{t.get('event','')} {t.get('detail','')}" for t in st.get('timeline') or []).lower()
        if action == 'reattempt':
            na = st.get('next_attempt') or {}
            return bool(na) and (not payload.get('date') or na.get('date') == payload.get('date'))
        if action == 'address':
            addr = st.get('address') or {}
            return 'address_updated' in timeline or (
                payload.get('pincode') and addr.get('pincode') == payload.get('pincode')
                and payload.get('line1') and addr.get('line1') == payload.get('line1'))
        if action == 'prepaid':
            return str(st.get('payment_mode','')).upper().startswith('PREPAID') or bool(st.get('payment_link'))
        if action == 'rto':
            return str(st.get('status','')).upper() == 'RTO_CONFIRMED' or 'rto_confirmed' in timeline
        if action == 'optout':
            return st.get('opted_out') is True
        return False

    async def write(self,action,awb,payload,operation_id):
        key=hashlib.sha256(f'{awb}:{action}:{operation_id}'.encode()).hexdigest()
        try: return await self.request('POST',self.paths[action].format(awb=awb),payload=payload,idem=key)
        except Exception as exc:
            # A definitive 4xx (bad date, Sunday, not serviceable) is not ambiguous:
            # the write did not happen, so surface it without a reconciliation read.
            status=getattr(getattr(exc,'response',None),'status_code',None)
            if status is not None and 400 <= status < 500: raise
            # A lost response is ambiguous. Reconcile state before considering any retry.
            try:
                state=await self.get_shipment(awb)
                if self._reconciled(action,state,payload):
                    return {'verified_by_reconciliation':True,'shipment':state}
            except Exception: pass
            raise
