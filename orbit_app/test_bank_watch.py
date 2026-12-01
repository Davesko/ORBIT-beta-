"""Bankfigyelő (owner, 30 Nov): Számlázz.hu invoices crossed out by the OTP payments that name the buyer."""
import datetime,json,subprocess,tempfile,unittest,urllib.parse
from pathlib import Path
from unittest.mock import patch

import bank_watch as bw
import connections
from studio import Studio

APP='0f1e2d3c-4b5a-6978-8a9b-acbdcedf0011'

def invoice_xml(number,buyer,gross,due,kind='SZ',issued='2026-10-01',paid=None,method='átutalás'):
 pays=''.join('<kifizetes><datum>2026-10-05</datum><jogcim>átutalás</jogcim><osszeg>%s</osszeg></kifizetes>'%p for p in (paid or []))
 return ('<?xml version="1.0" encoding="UTF-8"?><szamla xmlns="http://www.szamlazz.hu/szamla"><vevo><nev>%s</nev></vevo><alap><szamlaszam>%s</szamlaszam><tipus>%s</tipus>'
         '<kelt>%s</kelt><fizh>%s</fizh><fizmod>%s</fizmod><devizanem>HUF</devizanem></alap><osszegek><totalossz><netto>0</netto><brutto>%s</brutto></totalossz></osszegek>%s</szamla>'
         %(buyer,number,kind,issued,due,method,gross,('<kifizetesek>'+pays+'</kifizetesek>') if pays else '')).encode()

MISSING=b'<?xml version="1.0" encoding="UTF-8"?><xmlszamlavalasz xmlns="http://www.szamlazz.hu/xmlszamlavalasz"><sikeres>false</sikeres><hibakod>7</hibakod><hibauzenet>Hianyzo adat</hibauzenet></xmlszamlavalasz>'

class Bank(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
  self.s=Studio(Path(self.temp.name));self.addCleanup(self.s.db.close);bw.schema(self.s)
  self.calls=[];self.invoices={};self.pages={}
  bw._send_hook=self.fake;self.addCleanup(setattr,bw,'_send_hook',None)

 def fake(self,req,timeout):
  self.calls.append(req)
  if req.full_url.startswith(bw.SZ):
   body=req.data.decode()
   field=body.split('name="',1)[1].split('"',1)[0]
   if field=='action-szamla_agent_kifiz':return b'',{'szlahu_kifiz':'ok'}
   number=body.split('<szamlaszam>',1)[1].split('<',1)[0]
   return self.invoices.get(number,MISSING),{}
  url=urllib.parse.urlsplit(req.full_url);q=dict(urllib.parse.parse_qsl(url.query))
  if url.path=='/aspsps':return json.dumps(dict(aspsps=[dict(name='K&H Bank',country='HU'),dict(name='OTP Bank',country='HU',maximum_consent_validity=15552000)])).encode(),{}
  if url.path=='/auth':return json.dumps(dict(url='https://otp.example/consent',authorization_id='a')).encode(),{}
  if url.path=='/sessions':return json.dumps(dict(session_id='sess',accounts=[dict(uid='acc1',account_id=dict(iban='HU42117730161111101800000000'),currency='HUF')],access=dict(valid_until='2027-05-01T00:00:00+00:00'))).encode(),{}
  if url.path.endswith('/transactions'):
   self.last_query=q;return json.dumps(self.pages.get(q.get('continuation_key',''),dict(transactions=[]))).encode(),{}
  raise AssertionError(req.full_url)

 def key(self):
  pem=Path(self.temp.name)/'k.pem'
  subprocess.run(['/usr/bin/openssl','genrsa','-out',str(pem),'2048'],check=True,capture_output=True)
  return pem

 def credit(self,ref,amount,text,date='2026-11-20',kind='CRDT'):
  return dict(entry_reference=ref,transaction_amount=dict(amount=str(amount),currency='HUF'),credit_debit_indicator=kind,status='BOOK',booking_date=date,remittance_information=[text],debtor=dict(name='Nagy Anna'))

 def invoices_ready(self,*rows):
  for r in rows:bw.store_invoice(self.s,bw.parse_invoice(invoice_xml(*r)))

 def state(self,number):return self.s.db.execute('SELECT state FROM bank_invoices WHERE number=?',(number,)).fetchone()[0]

 def test_jwt_is_a_valid_rs256_signature(self):
  pem=self.key();token=bw.jwt(APP,pem,now=1000)
  head,body,sig=token.split('.')
  self.assertEqual(json.loads(bw.base64.urlsafe_b64decode(head+'==')),dict(typ='JWT',alg='RS256',kid=APP))
  claims=json.loads(bw.base64.urlsafe_b64decode(body+'=='))
  self.assertEqual((claims['iss'],claims['aud'],claims['exp']-claims['iat']),('enablebanking.com','api.enablebanking.com',3600))
  pub=Path(self.temp.name)/'p.pem';subprocess.run(['/usr/bin/openssl','rsa','-in',str(pem),'-pubout','-out',str(pub)],check=True,capture_output=True)
  sigf=Path(self.temp.name)/'sig';sigf.write_bytes(bw.base64.urlsafe_b64decode(sig+'=='))
  r=subprocess.run(['/usr/bin/openssl','dgst','-sha256','-verify',str(pub),'-signature',str(sigf)],input=(head+'.'+body).encode(),capture_output=True)
  self.assertEqual(r.returncode,0,r.stdout+r.stderr)

 def test_setup_finds_otp_and_connects(self):
  pem=self.key()
  with self.assertRaises(bw.BankError):bw.save_bank(self.s,dict(app_id='nope'))
  r=bw.save_bank(self.s,dict(app_id=APP,key=pem.read_text()))
  self.assertEqual(r['bank'],'OTP Bank');self.assertEqual(oct(bw.key_path(self.s).stat().st_mode)[-3:],'600')
  bw.connect(self.s)
  auth=json.loads(self.calls[-1].data);self.assertEqual(auth['aspsp'],dict(name='OTP Bank',country='HU'));self.assertEqual(auth['psu_type'],'personal')
  self.assertEqual(auth['redirect_url'],bw.LOCAL_REDIRECT)
  with self.assertRaises(bw.BankError):bw.callback(self.s,bw.LOCAL_REDIRECT+'?code=x&state=wrong')
  state=connections.read(bw.PENDING,self.s.root)['state']
  r=bw.callback(self.s,bw.LOCAL_REDIRECT+'?code=abc&state='+state)
  self.assertIn('…000000',r['message']);c=bw.cfg(self.s);self.assertEqual(c['session'],'sess');self.assertTrue(c['backfill'])
  self.assertNotIn(pem.read_text()[30:60],json.dumps(bw.overview(self.s)))

 def test_parse_invoice(self):
  inv=bw.parse_invoice(invoice_xml('E-ABC-2026-3','Kovács és Társa Kft.','127000','2026-11-10',paid=['27000']))
  self.assertEqual((inv['number'],inv['buyer'],inv['gross'],inv['due'],inv['szamlazz_paid']),('E-ABC-2026-3','Kovács és Társa Kft.',127000.0,'2026-11-10',27000.0))
  self.assertIsNone(bw.parse_invoice(MISSING))
  with self.assertRaises(bw.BankError):bw.parse_invoice(MISSING.replace(b'<hibakod>7','<hibakod>3'.encode()))

 def test_invoice_walk_covers_past_years_and_stops_at_the_end(self):
  for n in (1,2,3):self.invoices['E-ABC-2025-%d'%n]=invoice_xml('E-ABC-2025-%d'%n,'Régi Bt.','1000','2025-03-01',issued='2025-02-01')
  for n in (1,2,3,4):self.invoices['E-ABC-2026-%d'%n]=invoice_xml('E-ABC-2026-%d'%n,'Alfa Kft.',str(n*1000),'2026-11-01')
  self.invoices['E-ABC-2026-5']=invoice_xml('E-ABC-2026-5','Díjbekérő Kft.','5000','2026-11-01',kind='D')
  self.invoices['E-ABC-2026-6']=invoice_xml('E-ABC-2026-6','Bolt Kft.','800','2026-11-01',method='Bankkártya')
  bw.set_secret(self.s,'szamlazz','a'*40)
  bw.save_szamlazz(self.s,dict(sample='E-ABC-2026-2',start_year=2025))
  bw.sync_invoices(self.s)
  rows={r['number']:r['state'] for r in self.s.rows('SELECT number,state FROM bank_invoices')}
  self.assertEqual(len([n for n in rows if n.startswith('E-ABC-2025')]),3)
  self.assertEqual(rows['E-ABC-2026-5'],'skip');self.assertEqual(rows['E-ABC-2026-6'],'cash')
  asked=len(self.calls);bw.sync_invoices(self.s)
  # Second pass: 3+4 open invoices and 3+3 misses; the pro forma and the card-paid one are not asked again.
  self.assertEqual(len(self.calls)-asked,13)

 def test_company_name_and_amount_crosses_out(self):
  self.invoices_ready(('E-1','Kovács és Társa Kft.','127000','2026-11-10'),('E-2','Péter Szerviz Bt.','50000','2026-11-15'),('E-3','Péter Szerviz Bt.','30000','2026-11-15'))
  self.s.db.execute("INSERT INTO bank_tx(ref,account,date,amount,currency,text,debtor,seen) VALUES('t1','a','2026-11-20',127000,'HUF','KOVACS ES TARSA','Nagy Anna',0)")
  self.s.db.execute("INSERT INTO bank_tx(ref,account,date,amount,currency,text,debtor,seen) VALUES('t2','a','2026-11-21',80000,'HUF','peter szerviz','Nagy Anna',0)")
  self.s.db.execute("INSERT INTO bank_tx(ref,account,date,amount,currency,text,debtor,seen) VALUES('t3','a','2026-11-22',9999,'HUF','zsebpenz','Nagy Anna',0)")
  bw.match_all(self.s)
  self.assertEqual(self.state('E-1'),'paid')
  self.assertEqual((self.state('E-2'),self.state('E-3')),('open','open'),'two invoices summed: waits for a yes')
  o=bw.overview(self.s);self.assertEqual(len(o['suggestions']),1);self.assertEqual(len(o['suggestions'][0]['invoices']),2)
  self.assertEqual([x['ref'] for x in o['unknown']],['t3'])
  bw.decide(self.s,'t2',True);self.assertEqual((self.state('E-2'),self.state('E-3')),('paid','paid'))
  bw.mark(self.s,'E-1','open');self.assertEqual(self.state('E-1'),'open')

 def test_invoice_number_in_note_and_partial_payment(self):
  self.invoices_ready(('E-ABC-2026-7','Gamma Zrt.','100000','2026-11-10'))
  self.s.db.execute("INSERT INTO bank_tx(ref,account,date,amount,currency,text,debtor,seen) VALUES('t1','a','2026-11-20',40000,'HUF','szla E-ABC-2026-7','Nagy Anna',0)")
  bw.match_all(self.s);self.assertEqual(self.state('E-ABC-2026-7'),'partial')
  self.assertEqual(bw.open_invoices(self.s)[0]['remaining'],60000)

 def test_bank_sync_backfills_then_reads_recent_days(self):
  self.invoices_ready(('E-9','Delta Kft.','20000','2026-11-01'))
  bw.update(self.s,session='sess',accounts=[dict(uid='acc1')],backfill=True,app_id=APP);bw.key_path(self.s).write_text(self.key().read_text())
  self.pages['']=dict(transactions=[self.credit('r1',20000,'DELTA KFT'),self.credit('r2',5000,'kifizetes',kind='DBIT')],continuation_key='p2')
  self.pages['p2']=dict(transactions=[self.credit('r3',1500,'visszautalas')],continuation_key=None)
  self.assertEqual(bw.sync_bank(self.s),2)
  self.assertEqual(self.last_query.get('strategy'),'longest')
  bw.match_all(self.s);self.assertEqual(self.state('E-9'),'paid')
  self.assertEqual(bw.sync_bank(self.s),0,'same entry_reference is stored once')
  self.assertIn('date_from',self.last_query);self.assertFalse(bw.cfg(self.s)['backfill'])

 def test_overdue_reaches_the_chat_card(self):
  self.assertIsNone(bw.for_chat(self.s))
  self.invoices_ready(('E-5','Lassú Fizető Kft.','45000','2020-01-10'),('E-6','Pontos Kft.','10000','2999-01-01'))
  bw.update(self.s,prefix='E-')
  card=bw.for_chat(self.s)
  self.assertEqual([i['number'] for i in card['overdue']],['E-5']);self.assertEqual(card['total'],'45 000 Ft')
  bw.update(self.s,enabled=False);self.assertIsNone(bw.for_chat(self.s))

 def test_book_payment_only_what_was_matched(self):
  self.invoices_ready(('E-1','Kovács Kft.','1000','2026-11-10'))
  bw.set_secret(self.s,'szamlazz','a'*40)
  with self.assertRaises(bw.BankError):bw.book(self.s,'E-1')
  self.s.db.execute("INSERT INTO bank_tx(ref,account,date,amount,currency,text,debtor,seen) VALUES('t1','a','2026-11-20',1000,'HUF','kovacs','',0)");bw.match_all(self.s)
  bw.book(self.s,'E-1')
  body=self.calls[-1].data.decode();self.assertIn('name="action-szamla_agent_kifiz"',body);self.assertIn('<osszeg>1000</osszeg>',body);self.assertIn('<datum>2026-11-20</datum>',body)

 def test_routes_and_autonomy(self):
  import autonomy,project_apps
  self.assertIn('setup',project_apps.dispatch(self.s,'universe','bank_status',{})['result'])
  bw.update(self.s,prefix='E-')
  items=[i for g in autonomy.overview(self.s)['groups'] for i in g['items'] if i['id']=='bank']
  self.assertTrue(items and items[0]['on'])
  autonomy.toggle(self.s,'bank',False);self.assertFalse(bw.enabled(self.s))
  self.assertIn('bank',autonomy.PAUSABLE)

 def test_name_score(self):
  self.assertEqual(bw.name_score('Kovács és Társa Kft.','KOVACS ES TARSA KFT utalas'),1.0)
  self.assertEqual(bw.name_score('Péter Szerviz Bt.','peterszerviz'),1.0)
  self.assertLess(bw.name_score('Alfa Építő Kft.','beta'),0.5)

if __name__=='__main__':unittest.main()
