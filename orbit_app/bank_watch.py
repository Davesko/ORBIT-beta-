"""Bankfigyelő (owner, 30 Nov): which issued invoices have been paid, and which are still waiting for money.

The owner issues invoices in Számlázz.hu. The buyers' payments may reach the owner's
OTP account through someone else, with the buyer company's name in the transfer note. So the payer on the statement is
not always the buyer: a payment is recognised by the company name (or the invoice number) in the note, then by the amount.

- Bank: Enable Banking (PSD2 account information, free for a private person's own linked accounts). Read only: it
  cannot move money. The consent is given in the OTP app and lasts as long as the bank allows (usually 90-180 days).
- Invoices: Számlázz.hu Számla Agent. It has no list call, so ORBIT walks the invoice numbers from a sample number
  (E-ABCD-2026-1, -2, ...). Registering a payment back in Számlázz.hu happens only on the owner's click.
- No model reads any of this: matching is plain code, and everything stays in studio.sqlite and the connections folder.
  A certain match (one open invoice of that company with exactly that amount) is crossed out by itself; anything less
  certain waits for the owner's yes.
"""
import base64,datetime,difflib,hashlib,html,itertools,json,re,secrets,subprocess,sys,time,unicodedata,urllib.error,urllib.parse,urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
import connections

EB='https://api.enablebanking.com'
SZ='https://www.szamlazz.hu/szamla/'
PORT=8758
LOCAL_REDIRECT='http://localhost:%d/bank'%PORT
CFG,SECRETS,KEY,PENDING='bank.json','bank-secrets.json','bank-enablebanking.pem','bank-pending.json'
SIGNUP=dict(enablebanking='https://enablebanking.com/sign-in/',control_panel='https://enablebanking.com/cp/applications',
            szamlazz='https://www.szamlazz.hu/szamla/main')
BANK_EVERY=6*3600;INVOICE_EVERY=12*3600;MISSES=3;MAX_WALK=3000
FORMS={'kft','bt','zrt','nyrt','kkt','ev','e.v','egyeni','vallalkozo','vallalkozas','kozkereseti','tarsasag','korlatolt','felelossegu',
       'reszvenytarsasag','zartkoruen','mukodo','betéti','beteti','es','and','the','hungary','magyarorszag','ltd','gmbh','kg','sro','co','inc','llc'}
_send_hook=None

class BankError(ValueError):pass

# Storage
def schema(s):
 s.db.executescript('''CREATE TABLE IF NOT EXISTS bank_invoices(number TEXT PRIMARY KEY,buyer TEXT,gross REAL,currency TEXT,issued TEXT,due TEXT,
  kind TEXT,method TEXT,szamlazz_paid REAL DEFAULT 0,state TEXT DEFAULT 'open',note TEXT DEFAULT '',booked REAL DEFAULT 0,updated REAL);
 CREATE TABLE IF NOT EXISTS bank_tx(ref TEXT PRIMARY KEY,account TEXT,date TEXT,amount REAL,currency TEXT,text TEXT,debtor TEXT,seen REAL,state TEXT DEFAULT 'new');
 CREATE TABLE IF NOT EXISTS bank_matches(id INTEGER PRIMARY KEY AUTOINCREMENT,tx TEXT,invoice TEXT,amount REAL,state TEXT,why TEXT,created REAL);''');s.db.commit()

def cfg(s):return connections.read(CFG,s.root)
def update(s,**changes):
 with connections.lock(s.root):connections.atomic(CFG,dict(connections.read(CFG,s.root),**changes),s.root)
def secret(s,name):return connections.read(SECRETS,s.root).get(name,'')
def set_secret(s,name,value):
 with connections.lock(s.root):
  data=connections.read(SECRETS,s.root)
  if value:data[name]=value
  else:data.pop(name,None)
  connections.atomic(SECRETS,data,s.root)
def key_path(s):return connections.folder(s.root)/KEY

# Network: the only two places that leave this Mac.
def send(req,timeout=40):
 if _send_hook:return _send_hook(req,timeout)
 if connections.under_test():raise BankError('Tesztfutás: valódi hálózati hívás nem indul.')
 with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=timeout) as r:return r.read(16*1024*1024),dict(r.headers)

def b64(data):return base64.urlsafe_b64encode(data).rstrip(b'=').decode()

def jwt(app_id,pem,now=None):
 """RS256 token for Enable Banking, signed with the system's openssl (the worker's Python has no crypto library)."""
 now=int(now or time.time())
 head=b64(json.dumps(dict(typ='JWT',alg='RS256',kid=app_id),separators=(',',':')).encode())
 body=b64(json.dumps(dict(iss='enablebanking.com',aud='api.enablebanking.com',iat=now,exp=now+3600),separators=(',',':')).encode())
 r=subprocess.run(['/usr/bin/openssl','dgst','-sha256','-sign',str(pem)],input=(head+'.'+body).encode(),capture_output=True,timeout=20)
 if r.returncode or not r.stdout:raise BankError('Az Enable Banking kulcsfájl nem használható aláírásra. Töltsd fel újra a .pem fájlt.')
 return head+'.'+body+'.'+b64(r.stdout)

def eb(s,method,path,body=None,timeout=60):
 c=cfg(s)
 if not c.get('app_id') or not key_path(s).is_file():raise BankError('Előbb add meg az Enable Banking alkalmazásod azonosítóját és kulcsát.')
 headers={'Authorization':'Bearer '+jwt(c['app_id'],key_path(s)),'Accept':'application/json','User-Agent':'ORBIT'}
 data=None
 if body is not None:data=json.dumps(body).encode();headers['Content-Type']='application/json'
 try:raw,_=send(urllib.request.Request(EB+path,data=data,headers=headers,method=method),timeout)
 except urllib.error.HTTPError as e:
  try:detail=json.loads(e.read(65536));detail=str(detail.get('message') or detail.get('detail') or detail.get('error') or '')[:300]
  except Exception:detail=''
  hint={401:'Az Enable Banking nem fogadta el az alkalmazásod kulcsát (azonosító vagy .pem fájl).',403:'Az Enable Banking nem engedte ezt a lekérdezést. Lehet, hogy a banki hozzájárulás lejárt: kösd össze újra az OTP-számlát.',
        404:'Az Enable Banking nem találja ezt az elemet.',422:'Az Enable Banking hibásnak találta a kérést.',429:'Az Enable Banking most túl sok kérést kapott; később újrapróbálom.'}.get(e.code,'Az Enable Banking hibát jelzett ('+str(e.code)+').')
  raise BankError(hint+(' '+detail if detail else '')) from None
 except OSError:raise BankError('Az Enable Banking nem érhető el; ellenőrizd az internetkapcsolatot.') from None
 return json.loads(raw or b'{}')

def szamlazz(s,field,xml,timeout=60):
 boundary='orbit'+secrets.token_hex(12)
 body=('--'+boundary+'\r\nContent-Disposition: form-data; name="'+field+'"; filename="orbit.xml"\r\nContent-Type: text/xml\r\n\r\n').encode()+xml.encode()+('\r\n--'+boundary+'--\r\n').encode()
 req=urllib.request.Request(SZ,data=body,headers={'Content-Type':'multipart/form-data; boundary='+boundary,'User-Agent':'ORBIT'},method='POST')
 try:raw,headers=send(req,timeout)
 except urllib.error.HTTPError as e:raise BankError('A Számlázz.hu hibát jelzett ('+str(e.code)+').') from None
 except OSError:raise BankError('A Számlázz.hu nem érhető el; ellenőrizd az internetkapcsolatot.') from None
 return raw,{k.lower():v for k,v in (headers or {}).items()}

# Text helpers
def plain(text):
 t=unicodedata.normalize('NFKD',str(text or '').lower())
 t=''.join(c for c in t if not unicodedata.combining(c))
 return re.sub(r'[^a-z0-9]+',' ',t).strip()

def core_tokens(name):
 words=[w for w in plain(name).split() if len(w)>1]
 core=[w for w in words if w not in FORMS and not w.isdigit()]
 return core or words

def name_score(buyer,text):
 """How surely the transfer note names this buyer: 1.0 when every distinctive word of the company name is there."""
 core=core_tokens(buyer);words=plain(text).split()
 if not core or not words:return 0.0
 joined=''.join(words)
 hit=0
 for w in core:
  if w in words or (len(w)>=4 and w in joined):hit+=1;continue
  if len(w)>=5 and any(difflib.SequenceMatcher(None,w,x).ratio()>=0.85 for x in words if abs(len(x)-len(w))<=2):hit+=1
 return hit/len(core)

def number_key(text):return re.sub(r'[^a-z0-9]','',plain(text))

def money(v):
 try:return round(float(str(v).replace(' ','').replace(',','.')),2)
 except (TypeError,ValueError):return 0.0

def today():return datetime.date.today().isoformat()

# Setup
def save_bank(s,args):
 app_id=str(args.get('app_id') or '').strip().lower()
 if not re.fullmatch(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}',app_id):raise BankError('Az alkalmazás azonosítója (Application ID) xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx alakú.')
 text=str(args.get('key') or '').strip()
 if not text:
  found=Path.home()/'Downloads'/(app_id+'.pem')
  if found.is_file():text=found.read_text(errors='replace').strip()
  elif not key_path(s).is_file():raise BankError('Nem találom a Letöltések mappában a '+app_id+'.pem fájlt. Másold be a tartalmát a kulcs mezőbe.')
 if text:
  if not re.search(r'-----BEGIN (RSA |ENCRYPTED )?PRIVATE KEY-----',text) or 'ENCRYPTED' in text:raise BankError('Ez nem titkosítatlan privát kulcs (.pem). Az Enable Banking által letöltött fájl tartalmát másold be.')
  path=key_path(s);path.write_text(text+'\n');path.chmod(0o600)
 redirect=str(args.get('redirect') or cfg(s).get('redirect') or LOCAL_REDIRECT).strip()
 if not re.fullmatch(r'https?://[^\s]{3,300}',redirect):raise BankError('A visszatérési cím http(s):// kezdetű legyen.')
 update(s,app_id=app_id,redirect=redirect,bank_error='')
 found=eb(s,'GET','/aspsps?country=HU&psu_type=personal')
 banks=found.get('aspsps') or []
 otp=next((b for b in banks if plain(b.get('name')).startswith('otp')),None)
 if not otp:raise BankError('Az Enable Banking magyar banklistájában most nincs OTP Bank. A kulcs rendben van; írd meg, és megnézem, melyik szolgáltatóval menne.')
 update(s,aspsp=dict(name=otp['name'],country=otp.get('country') or 'HU'),max_validity=int(otp.get('maximum_consent_validity') or 90*86400))
 return dict(message='Az Enable Banking kulcs rendben. Jöhet az OTP-számla összekapcsolása.',bank=otp['name'])

def connect(s):
 c=cfg(s)
 if not c.get('aspsp'):raise BankError('Előbb mentsd el az Enable Banking alkalmazásodat.')
 until=datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(seconds=max(86400,min(int(c.get('max_validity') or 90*86400),180*86400))-3600)
 state=secrets.token_urlsafe(24)
 r=eb(s,'POST','/auth',dict(access=dict(valid_until=until.replace(microsecond=0).isoformat()),aspsp=c['aspsp'],state=state,redirect_url=c.get('redirect') or LOCAL_REDIRECT,psu_type='personal',language='hu'))
 if not r.get('url'):raise BankError('Az Enable Banking nem adott belépési címet.')
 connections.atomic(PENDING,dict(state=state,at=time.time()),s.root);update(s,login='waiting',bank_error='')
 if (c.get('redirect') or LOCAL_REDIRECT).startswith(('http://localhost:%d'%PORT,'http://127.0.0.1:%d'%PORT)) and not connections.under_test():
  subprocess.Popen([sys.executable,str(Path(__file__).with_name('bank_runtime.py')),str(s.root)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
 if not connections.under_test():subprocess.run(['/usr/bin/open',r['url']],check=False,capture_output=True)
 return dict(message='Megnyílt az OTP belépés a böngészőben. Válaszd a magánszemély (lakossági) számlát, és hagyd jóvá az OTP alkalmazásban.',url=r['url'])

def finish_login(s,code,state):
 p=connections.read(PENDING,s.root)
 if not p or not code or not secrets.compare_digest(str(state or ''),str(p.get('state') or '')) or time.time()-p.get('at',0)>1800:
  raise BankError('Ez a banki belépés már nem érvényes. Indítsd újra az ORBIT-ból.')
 r=eb(s,'POST','/sessions',dict(code=code))
 accounts=[dict(uid=a.get('uid'),iban=(a.get('account_id') or {}).get('iban') or '',name=a.get('name') or '',currency=a.get('currency') or '') for a in r.get('accounts') or [] if a.get('uid')]
 if not accounts:raise BankError('A bank nem adott hozzáférést egyetlen számlához sem. Próbáld újra, és jelöld ki a számládat.')
 connections.atomic(PENDING,{},s.root)
 update(s,session=r.get('session_id'),accounts=accounts,valid_until=(r.get('access') or {}).get('valid_until') or '',login='done',bank_error='',backfill=True,bank_at=0)
 return dict(message='Összekapcsolva: '+', '.join(mask(a['iban']) or a['name'] or 'számla' for a in accounts)+'. A visszamenőleges befizetéseket most töltöm le.')

def callback(s,url):
 q=dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(str(url or '').strip()).query))
 if q.get('error'):
  update(s,login='error',bank_error='A bank nem adott engedélyt ('+q['error'][:80]+').');raise BankError('A bank nem adott engedélyt ('+q['error'][:80]+').')
 if not q.get('code'):raise BankError('Ebben a címben nincs belépési kód. A böngésző címsorában lévő teljes címet másold be, ami a „code=” részt is tartalmazza.')
 return finish_login(s,q['code'],q.get('state'))

def mask(iban):return ('…'+iban[-6:]) if iban else ''

def save_szamlazz(s,args):
 key=str(args.get('key') or '').strip()
 sample=str(args.get('sample') or '').strip()
 if key:
  if not 20<=len(key)<=200 or any(c.isspace() for c in key):raise BankError('Ez nem Számla Agent kulcsnak tűnik.')
  set_secret(s,'szamlazz',key.lower())
 if not secret(s,'szamlazz'):raise BankError('Add meg a Számla Agent kulcsot.')
 m=re.fullmatch(r'(.*?)(\d+)',sample)
 if not m:raise BankError('Adj meg egy kiállított számlád teljes sorszámát, például E-ABCD-2026-12.')
 prefix=m[1];year=re.search(r'(19|20)\d\d',prefix)
 start=int(args.get('start_year') or (int(year[0]) if year else datetime.date.today().year))
 found=query_invoice(s,sample)
 if not found:raise BankError('A Számlázz.hu nem talált ilyen számlát ('+sample+'). Ellenőrizd a sorszámot és a kulcsot.')
 update(s,prefix=prefix,year_in_prefix=year[0] if year else '',start_year=start,inv_error='',inv_at=0)
 store_invoice(s,found)
 return dict(message='A Számlázz.hu kapcsolat rendben ('+sample+': '+found['buyer']+'). A többi számládat most olvasom be.')

# Számlázz.hu
def query_invoice(s,number):
 key=secret(s,'szamlazz')
 xml=('<?xml version="1.0" encoding="UTF-8"?><xmlszamlaxml xmlns="http://www.szamlazz.hu/xmlszamlaxml" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
      'xsi:schemaLocation="http://www.szamlazz.hu/xmlszamlaxml https://www.szamlazz.hu/szamla/docs/xsds/agentxml/xmlszamlaxml.xsd">'
      '<szamlaagentkulcs>'+html.escape(key)+'</szamlaagentkulcs><szamlaszam>'+html.escape(number)+'</szamlaszam><rendelesSzam></rendelesSzam><pdf>false</pdf><szamlaKulsoAzon></szamlaKulsoAzon></xmlszamlaxml>')
 raw,headers=szamlazz(s,'action-szamla_agent_xml',xml)
 return parse_invoice(raw,headers)

def local(tag):return tag.rsplit('}',1)[-1]
def child(node,*path):
 for name in path:
  if node is None:return None
  node=next((c for c in node if local(c.tag)==name),None)
 return node
def txt(node,*path):
 n=child(node,*path);return (n.text or '').strip() if n is not None and n.text else ''

def parse_invoice(raw,headers=None):
 """One invoice from the Agent's answer, None when that number does not exist, BankError for anything else."""
 headers=headers or {}
 code=str(headers.get('szlahu_error_code') or '')
 try:root=ET.fromstring(raw)
 except ET.ParseError:
  t=raw.decode('utf-8','replace')[:300]
  if code=='7' or 'ismeretlen' in t.lower() or 'unknown invoice' in t.lower():return None
  raise BankError('A Számlázz.hu nem adott értelmezhető választ: '+t)
 if local(root.tag)=='xmlszamlavalasz':
  code=txt(root,'hibakod') or code
  if code=='7':return None
  if code=='3':raise BankError('A Számlázz.hu nem fogadta el a Számla Agent kulcsot.')
  raise BankError('A Számlázz.hu hibát jelzett ('+code+'): '+txt(root,'hibauzenet')[:200])
 if code=='7':return None
 alap=child(root,'alap')
 paid=sum(money(txt(k,'osszeg')) for k in (child(root,'kifizetesek') or []) if local(k.tag)=='kifizetes')
 return dict(number=txt(alap,'szamlaszam'),kind=txt(alap,'tipus') or 'SZ',issued=txt(alap,'kelt'),due=txt(alap,'fizh') or txt(alap,'kelt'),method=txt(alap,'fizmod'),
             currency=txt(alap,'devizanem') or 'HUF',gross=money(txt(root,'osszegek','totalossz','brutto')),buyer=txt(root,'vevo','nev'),szamlazz_paid=round(paid,2))

def store_invoice(s,inv):
 if not inv or not inv.get('number'):return
 old=s.db.execute('SELECT state,note FROM bank_invoices WHERE number=?',(inv['number'],)).fetchone()
 state=old[0] if old else 'open'
 if inv['kind'] not in ('SZ','VS','HS','ES','JS'):state='skip'          # pro forma, delivery note, reversal: nothing to collect
 elif inv['gross']<=0:state='skip'
 elif not old and re.search(r'k[eé]szp[eé]nz|bankk[aá]rty|k[aá]rty|ut[aá]nv[eé]t|paypal|stripe|barion|simplepay',plain(inv['method'])):state='cash'
 s.db.execute('''INSERT INTO bank_invoices(number,buyer,gross,currency,issued,due,kind,method,szamlazz_paid,state,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?)
  ON CONFLICT(number) DO UPDATE SET buyer=excluded.buyer,gross=excluded.gross,currency=excluded.currency,issued=excluded.issued,due=excluded.due,kind=excluded.kind,
  method=excluded.method,szamlazz_paid=excluded.szamlazz_paid,state=excluded.state,updated=excluded.updated''',
  (inv['number'],inv['buyer'],inv['gross'],inv['currency'],inv['issued'],inv['due'],inv['kind'],inv['method'],inv['szamlazz_paid'],state,time.time()))
 if inv['kind']=='SS':
  # A reversal cancels the open invoice of the same buyer with the opposite amount.
  row=s.db.execute("SELECT number FROM bank_invoices WHERE buyer=? AND abs(gross+?)<0.5 AND state IN ('open','partial') AND issued<=? ORDER BY issued DESC LIMIT 1",(inv['buyer'],inv['gross'],inv['issued'])).fetchone()
  if row:s.db.execute("UPDATE bank_invoices SET state='storno',note='Sztornózva: '||? WHERE number=?",(inv['number'],row[0]))
 s.db.commit()

def numbers_for(c,year):
 prefix=c['prefix']
 if c.get('year_in_prefix'):prefix=prefix.replace(c['year_in_prefix'],str(year),1)
 return prefix

def sync_invoices(s,limit=MAX_WALK):
 """Walk the numbering of every year from the start year: known paid ones are not asked again."""
 c=cfg(s)
 if not c.get('prefix') or not secret(s,'szamlazz'):return 0
 years=range(int(c.get('start_year') or datetime.date.today().year),datetime.date.today().year+1) if c.get('year_in_prefix') else [0]
 asked=0
 for year in years:
  prefix=numbers_for(c,year) if year else c['prefix'];n=0;misses=0
  while misses<MISSES and asked<limit:
   n+=1;number=prefix+str(n)
   row=s.db.execute('SELECT state FROM bank_invoices WHERE number=?',(number,)).fetchone()
   if row and row[0] in ('paid','skip','storno','cash','ignored'):misses=0;continue
   asked+=1;inv=query_invoice(s,number)
   if inv is None:misses+=1;continue
   misses=0;store_invoice(s,inv)
 update(s,inv_at=time.time(),inv_error='')
 return asked

def book(s,number):
 """Register the matched payment in Számlázz.hu: only on the owner's click, and only what ORBIT matched."""
 inv=s.db.execute('SELECT * FROM bank_invoices WHERE number=?',(number,)).fetchone()
 if not inv:raise BankError('Ismeretlen számla.')
 rows=s.rows("SELECT m.amount,t.date FROM bank_matches m JOIN bank_tx t ON t.ref=m.tx WHERE m.invoice=? AND m.state IN ('auto','confirmed') ORDER BY t.date",(number,))
 if not rows:raise BankError('Ehhez a számlához még nincs párosított befizetés.')
 pays=''.join('<kifizetes><datum>'+html.escape(r['date'])+'</datum><jogcim>átutalás</jogcim><osszeg>'+('%.2f'%r['amount']).rstrip('0').rstrip('.')+'</osszeg><leiras>ORBIT bankfigyelő</leiras></kifizetes>' for r in rows[:5])
 xml=('<?xml version="1.0" encoding="UTF-8"?><xmlszamlakifiz xmlns="http://www.szamlazz.hu/xmlszamlakifiz" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
      'xsi:schemaLocation="http://www.szamlazz.hu/xmlszamlakifiz https://www.szamlazz.hu/szamla/docs/xsds/agentkifiz/xmlszamlakifiz.xsd"><beallitasok><szamlaagentkulcs>'+html.escape(secret(s,'szamlazz'))+
      '</szamlaagentkulcs><szamlaszam>'+html.escape(number)+'</szamlaszam><additiv>false</additiv></beallitasok>'+pays+'</xmlszamlakifiz>')
 raw,headers=szamlazz(s,'action-szamla_agent_kifiz',xml)
 text=raw.decode('utf-8','replace')
 if headers.get('szlahu_error') or headers.get('szlahu_error_code') or text.startswith('[ERR]') or '<sikeres>false' in text:
  raise BankError('A Számlázz.hu nem rögzítette a jóváírást: '+(headers.get('szlahu_error') or text)[:200])
 s.db.execute('UPDATE bank_invoices SET booked=? WHERE number=?',(time.time(),number));s.db.commit()
 return dict(message='Rögzítve a Számlázz.hu-ban: '+number+' kifizetve.')

# Bank
def sync_bank(s):
 c=cfg(s)
 if not c.get('session') or not c.get('accounts'):return 0
 backfill=bool(c.get('backfill'))
 since=(datetime.date.today()-datetime.timedelta(days=10)).isoformat()
 got=0
 for a in c['accounts']:
  key=None
  for _ in range(60):
   q=dict(strategy='longest') if backfill else dict(date_from=since)
   if key:q['continuation_key']=key
   page=eb(s,'GET','/accounts/'+urllib.parse.quote(a['uid'])+'/transactions?'+urllib.parse.urlencode(q))
   for t in page.get('transactions') or []:got+=store_tx(s,a['uid'],t)
   key=page.get('continuation_key')
   if not key:break
 s.db.commit()
 update(s,bank_at=time.time(),bank_error='',backfill=False)
 return got

def store_tx(s,account,t):
 if t.get('credit_debit_indicator')!='CRDT' or (t.get('status') or 'BOOK')!='BOOK':return 0
 amount=t.get('transaction_amount') or {}
 date=t.get('booking_date') or t.get('value_date') or t.get('transaction_date') or today()
 info=' '.join(str(x) for x in (t.get('remittance_information') or []) if x)
 if t.get('note'):info=(info+' '+str(t['note'])).strip()
 debtor=str((t.get('debtor') or {}).get('name') or '')
 ref=str(t.get('entry_reference') or '') or 'h:'+'|'.join([account,date,str(amount.get('amount')),info,debtor])
 cur=s.db.execute('INSERT OR IGNORE INTO bank_tx(ref,account,date,amount,currency,text,debtor,seen) VALUES(?,?,?,?,?,?,?,?)',
  (ref,account,date,money(amount.get('amount')),amount.get('currency') or 'HUF',info[:500],debtor[:200],time.time()))
 return cur.rowcount

# Matching
def paid_of(s,number):
 row=s.db.execute("SELECT coalesce(sum(amount),0) FROM bank_matches WHERE invoice=? AND state IN ('auto','confirmed')",(number,)).fetchone()
 inv=s.db.execute('SELECT szamlazz_paid FROM bank_invoices WHERE number=?',(number,)).fetchone()
 return max(row[0],inv[0] if inv else 0)

def refresh_states(s):
 for inv in s.rows("SELECT number,gross,state FROM bank_invoices WHERE state IN ('open','partial','paid')"):
  paid=paid_of(s,inv['number'])
  state='paid' if paid>=inv['gross']-0.5 else 'partial' if paid>0 else 'open'
  if state!=inv['state']:s.db.execute('UPDATE bank_invoices SET state=? WHERE number=?',(state,inv['number']))
 s.db.commit()

def open_invoices(s):
 out=[]
 for r in s.rows("SELECT * FROM bank_invoices WHERE state IN ('open','partial') ORDER BY due,issued,number"):
  r['remaining']=round(r['gross']-paid_of(s,r['number']),2)
  pending=s.db.execute("SELECT 1 FROM bank_matches WHERE invoice=? AND state='suggested'",(r['number'],)).fetchone()
  if r['remaining']>0.5:r['pending']=bool(pending);out.append(r)
 return out

def suggest(s,tx,invoices,why,auto):
 left=tx['amount']
 for inv in invoices:
  part=round(min(left,inv['remaining']),2) if inv is not invoices[-1] else round(left,2)
  s.db.execute('INSERT INTO bank_matches(tx,invoice,amount,state,why,created) VALUES(?,?,?,?,?,?)',(tx['ref'],inv['number'],part,'auto' if auto else 'suggested',why,time.time()))
  left-=part
 s.db.execute('UPDATE bank_tx SET state=? WHERE ref=?',('matched' if auto else 'suggested',tx['ref']))

def match_all(s):
 """Pair every new payment once. Certain: crossed out. Likely: asks the owner. Unknown: stays for a manual pairing."""
 made=0
 for tx in s.rows("SELECT * FROM bank_tx WHERE state='new' ORDER BY date,ref"):
  invs=[i for i in open_invoices(s) if i['currency']==tx['currency'] and (i['issued'] or '0')<=tx['date'] and not i['pending']]
  text=tx['text']+' '+tx['debtor'];key=number_key(text)
  by_number=[i for i in invs if len(number_key(i['number']))>=4 and number_key(i['number']) in key]
  if by_number:
   total=round(sum(i['remaining'] for i in by_number),2)
   exact=abs(total-tx['amount'])<0.5 or (len(by_number)==1 and tx['amount']<=by_number[0]['remaining']+0.5)
   suggest(s,tx,by_number,'A közleményben ott a számla sorszáma.',exact);made+=1;continue
  scored=[(name_score(i['buyer'],tx['text']),i) for i in invs]
  best=max((sc for sc,_ in scored),default=0)
  if best<0.5:
   s.db.execute("UPDATE bank_tx SET state='unknown' WHERE ref=?",(tx['ref'],));continue
  sure=best>=0.99
  cands=[i for sc,i in scored if sc==best]
  buyer=cands[0]['buyer']
  same=[i for i in cands if abs(i['remaining']-tx['amount'])<0.5]
  if same:
   suggest(s,tx,[same[0]],'A közleményben „'+buyer+'” szerepel, és az összeg pontosan egyezik.',sure and len(same)==1);made+=1;continue
  combo=None
  pool=cands[:12]
  for size in range(2,min(4,len(pool))+1):
   combo=next((list(c) for c in itertools.combinations(pool,size) if abs(sum(i['remaining'] for i in c)-tx['amount'])<0.5),None)
   if combo:break
  if combo:
   suggest(s,tx,combo,'„'+buyer+'” több számlája együtt pontosan ennyi.',False);made+=1;continue
  near=[i for i in cands if abs(i['remaining']-tx['amount'])<=max(500,i['remaining']*0.01)]
  if near:
   suggest(s,tx,[near[0]],'„'+buyer+'” számlája, de az összeg kicsit eltér ('+fmt(near[0]['remaining'],tx['currency'])+' helyett '+fmt(tx['amount'],tx['currency'])+').',False);made+=1;continue
  if tx['amount']<cands[0]['remaining']:
   suggest(s,tx,[cands[0]],'„'+buyer+'” részletfizetése lehet a legrégebbi nyitott számlájára.',False);made+=1;continue
  s.db.execute("UPDATE bank_tx SET state='unknown' WHERE ref=?",(tx['ref'],))
 s.db.commit();refresh_states(s)
 return made

def fmt(v,cur='HUF'):
 n=('{:,.0f}' if cur=='HUF' or float(v).is_integer() else '{:,.2f}').format(v).replace(',',' ')
 return n+(' Ft' if cur=='HUF' else ' '+cur)

# Owner decisions
def decide(s,tx,yes):
 rows=s.db.execute("SELECT id FROM bank_matches WHERE tx=? AND state='suggested'",(tx,)).fetchall()
 if not rows:raise BankError('Ez a javaslat már nem él.')
 s.db.execute("UPDATE bank_matches SET state=? WHERE tx=? AND state='suggested'",('confirmed' if yes else 'rejected',tx))
 s.db.execute('UPDATE bank_tx SET state=? WHERE ref=?',('matched' if yes else 'unknown',tx));s.db.commit();refresh_states(s)
 return dict(message='Rendben, kihúztam.' if yes else 'Rendben, ezt nem párosítom.')

def assign(s,tx,numbers):
 row=s.db.execute('SELECT * FROM bank_tx WHERE ref=?',(tx,)).fetchone()
 if not row:raise BankError('Ismeretlen befizetés.')
 opens={i['number']:i for i in open_invoices(s)}
 chosen=[opens[n] for n in numbers if n in opens]
 if not chosen:raise BankError('Válassz legalább egy nyitott számlát.')
 s.db.execute("UPDATE bank_matches SET state='rejected' WHERE tx=? AND state IN ('suggested','auto','confirmed')",(tx,))
 suggest(s,dict(row),chosen,'Kézzel párosítva.',True);s.db.commit();refresh_states(s)
 return dict(message='Párosítva.')

def unmatch(s,number):
 s.db.execute("UPDATE bank_matches SET state='rejected' WHERE invoice=? AND state IN ('auto','confirmed')",(number,))
 for (tx,) in s.db.execute("SELECT DISTINCT tx FROM bank_matches WHERE invoice=?",(number,)).fetchall():
  if not s.db.execute("SELECT 1 FROM bank_matches WHERE tx=? AND state IN ('auto','confirmed','suggested')",(tx,)).fetchone():
   s.db.execute("UPDATE bank_tx SET state='unknown' WHERE ref=?",(tx,))
 s.db.execute("UPDATE bank_invoices SET state='open' WHERE number=? AND state IN ('paid','partial','ignored','cash','storno')",(number,));s.db.commit();refresh_states(s)
 return dict(message='Visszaállítva nyitottra.')

def mark(s,number,state):
 if state not in ('paid_other','ignored','open'):raise BankError('Ismeretlen állapot.')
 if state=='open':return unmatch(s,number)
 s.db.execute('UPDATE bank_invoices SET state=?,note=? WHERE number=?',('cash' if state=='paid_other' else 'ignored','Kézzel jelölve: '+('máshogy fizették' if state=='paid_other' else 'nem kell figyelni'),number));s.db.commit()
 return dict(message='Rendben.')

# Running by itself
def enabled(s):return cfg(s).get('enabled',True)

def tick(s,now=None):
 now=now or time.time()
 c=cfg(s)
 if not c or not enabled(s):return
 schema(s)
 if c.get('session') and (c.get('backfill') or now-c.get('bank_at',0)>=BANK_EVERY):
  try:sync_bank(s)
  except BankError as e:update(s,bank_error=str(e),bank_at=now)
 if c.get('prefix') and now-c.get('inv_at',0)>=INVOICE_EVERY:
  try:sync_invoices(s)
  except BankError as e:update(s,inv_error=str(e),inv_at=now)
 match_all(s)

def sync_now(s):
 c=cfg(s);notes=[]
 if c.get('prefix'):
  try:sync_invoices(s);notes.append('számlák frissítve')
  except BankError as e:update(s,inv_error=str(e));notes.append(str(e))
 if c.get('session'):
  try:n=sync_bank(s);notes.append(str(n)+' új jóváírás')
  except BankError as e:update(s,bank_error=str(e));notes.append(str(e))
 match_all(s)
 return dict(message=('; '.join(notes) or 'Még nincs bekötve se a bank, se a Számlázz.hu.').capitalize())

def consent_days(c):
 try:until=datetime.datetime.fromisoformat(str(c.get('valid_until') or '').replace('Z','+00:00'))
 except ValueError:return None
 return int((until-datetime.datetime.now(datetime.timezone.utc)).total_seconds()//86400)

def overview(s):
 schema(s);c=cfg(s);t=today()
 opens=open_invoices(s)
 for i in opens:
  i['overdue']=bool(i['due'] and i['due']<t)
  i['days']=(datetime.date.fromisoformat(t)-datetime.date.fromisoformat(i['due'])).days if i['due'] and re.fullmatch(r'\d{4}-\d\d-\d\d',i['due']) else 0
 sugg=[]
 for tx in s.rows("SELECT * FROM bank_tx WHERE state='suggested' ORDER BY date DESC"):
  ms=s.rows("SELECT m.invoice,m.amount,m.why,i.buyer,i.gross FROM bank_matches m JOIN bank_invoices i ON i.number=m.invoice WHERE m.tx=? AND m.state='suggested'",(tx['ref'],))
  if ms:sugg.append(dict(tx=tx['ref'],date=tx['date'],amount=tx['amount'],currency=tx['currency'],text=tx['text'],why=ms[0]['why'],invoices=ms))
 paid=[]
 for r in s.rows("SELECT * FROM bank_invoices WHERE state IN ('paid','cash','storno','ignored') ORDER BY coalesce(issued,'') DESC LIMIT 60"):
  m=s.db.execute("SELECT max(t.date) FROM bank_matches m JOIN bank_tx t ON t.ref=m.tx WHERE m.invoice=? AND m.state IN ('auto','confirmed')",(r['number'],)).fetchone()
  r['paid_on']=m[0] or '';r['matched']=bool(m[0]);paid.append(r)
 unknown=s.rows("SELECT ref,date,amount,currency,text,debtor FROM bank_tx WHERE state='unknown' AND date>=? ORDER BY date DESC LIMIT 40",((datetime.date.today()-datetime.timedelta(days=120)).isoformat(),))
 overdue=[i for i in opens if i['overdue']]
 return dict(setup=dict(bank_app=bool(c.get('app_id')),bank_name=(c.get('aspsp') or {}).get('name',''),connected=bool(c.get('session')),login=c.get('login',''),
              accounts=[dict(iban=mask(a.get('iban')),name=a.get('name')) for a in c.get('accounts') or []],consent_days=consent_days(c) if c.get('session') else None,
              redirect=c.get('redirect') or LOCAL_REDIRECT,local_redirect=LOCAL_REDIRECT,szamlazz=bool(secret(s,'szamlazz')),prefix=c.get('prefix',''),start_year=c.get('start_year'),
              bank_at=c.get('bank_at',0),inv_at=c.get('inv_at',0),bank_error=c.get('bank_error',''),inv_error=c.get('inv_error',''),enabled=enabled(s),links=SIGNUP),
             open=opens,overdue_total=round(sum(i['remaining'] for i in overdue),2),overdue_count=len(overdue),open_total=round(sum(i['remaining'] for i in opens),2),
             suggestions=sugg,paid=paid,unknown=unknown)

def for_chat(s):
 """The card in the main chat: unpaid overdue invoices, pairings waiting for a yes, an expiring bank consent."""
 try:
  c=cfg(s)
  if not c or not enabled(s) or not (c.get('session') or c.get('prefix')):return None
  schema(s);o=overview(s)
 except Exception:return None
 overdue=[dict(number=i['number'],buyer=i['buyer'],remaining=fmt(i['remaining'],i['currency']),days=i['days']) for i in o['open'] if i['overdue']]
 days=o['setup']['consent_days']
 expiring=days is not None and days<=7
 if not overdue and not o['suggestions'] and not expiring and not o['setup']['bank_error']:return None
 out=dict(overdue=overdue[:6],more=max(0,len(overdue)-6),total=fmt(o['overdue_total']) if overdue else '',suggestions=len(o['suggestions']),
          consent_days=days if expiring else None,error=o['setup']['bank_error'] or o['setup']['inv_error'])
 out['id']=hashlib.sha1(json.dumps(out,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:16]
 return out

def autonomy_entry(s):
 c=cfg(s)
 if not c:return None
 return dict(on=enabled(s),last=max(c.get('bank_at',0),c.get('inv_at',0)) or None)

def dispatch(s,op,args=None):
 args=args or {};schema(s)
 if op=='bank_status':return overview(s)
 if op=='bank_setup':return save_bank(s,args)
 if op=='bank_connect':return connect(s)
 if op=='bank_callback':return callback(s,args.get('url'))
 if op=='bank_szamlazz':return save_szamlazz(s,args)
 if op=='bank_sync':return sync_now(s)
 if op=='bank_decide':return decide(s,str(args.get('tx') or ''),bool(args.get('yes')))
 if op=='bank_assign':return assign(s,str(args.get('tx') or ''),[str(n) for n in args.get('invoices') or []])
 if op=='bank_mark':return mark(s,str(args.get('number') or ''),str(args.get('state') or ''))
 if op=='bank_book':return book(s,str(args.get('number') or ''))
 if op=='bank_ignore_tx':
  s.db.execute("UPDATE bank_tx SET state='ignored' WHERE ref=?",(str(args.get('tx') or ''),));s.db.commit();return dict(message='Elrejtve.')
 if op=='bank_open':
  url=SIGNUP.get(str(args.get('which') or ''))
  if not url:raise BankError('Ismeretlen link.')
  if not connections.under_test():subprocess.run(['/usr/bin/open',url],check=False,capture_output=True)
  return dict(opened=url)
 if op=='bank_enable':update(s,enabled=bool(args.get('on')));return dict(message='Bekapcsolva.' if args.get('on') else 'Kikapcsolva.')
 if op=='bank_disconnect':
  update(s,session='',accounts=[],valid_until='',login='');return dict(message='A bankkapcsolat törölve az ORBIT-ból. A letöltött befizetések megmaradnak.')
 raise ValueError('Ismeretlen bankfigyelő-művelet.')
