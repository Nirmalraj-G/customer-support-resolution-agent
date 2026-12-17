"""Local storefront. Identity is a server-side demo account, never supplied by chat."""
import json, os, re, secrets, sqlite3, time, webbrowser, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from pathlib import Path
from agent import connect, resolve, rules, docs, Key, get_order, check_refund_eligibility

CUSTOMER='C-0042'
HOST=os.getenv('HOST','127.0.0.1')
PORT=int(os.getenv('PORT','8765'))
ORIGIN=os.getenv('PUBLIC_ORIGIN',f'http://127.0.0.1:{PORT}')
LOCAL_SHARED_DB=os.getenv('RELAY_LOCAL_SHARED_DB')=='1'
DEMO_ORDERS=(1040,1041,1042,1045)
DEMO_HINT='Demo orders: 1040 (processing), 1041 (shipped), 1042 (delivered), and 1045 (overdue).'
SESSION_TTL=1800
MAX_SESSIONS=128
sessions={}
lock=threading.Lock()

def open_demo_db():
    db=connect(':memory:',check_same_thread=False)
    with db:
        db.executemany('update orders set customer=? where id=?',
                       [(CUSTOMER,n) for n in DEMO_ORDERS])
    return db

def close_demo_db(db):
    if db is not None:
        db.close()

def policy_request(text):
    return bool(re.search(r'\b(policy|policies|window|how long|limit|how do|how can|eligible|rules)\b',text)
                or text in ('returns','refunds','cancellation'))

def respond(db,state,message):
    pending=state.get('pending')
    reply=respond_message(db,state,message)
    text=' '.join(message.lower().split())
    if pending and 'pending' not in state and text not in (
            'yes','confirm','yes please','yes, confirm','no','no thanks','stop',
            'never mind','nevermind','cancel request','reset','start over','new chat'):
        reply+=' I cleared the earlier confirmation. Ask again if you still want to make that change.'
    return reply

def respond_message(db,state,message):
    text=' '.join(message.lower().split())
    if not text or len(text)>800:return 'Please send a short question.'
    if text in ('reset','start over','new chat'):
        state.clear()
        return 'Let’s start fresh. What can I help you with?'
    pending=state.pop('pending',None)
    def process(msg):
        result=resolve(db,CUSTOMER,msg,semantic=False)
        reply=result['reply'].split(' [')[0]
        if result['reason']:
            reply+=f" Your support reference is #{result['ticket']}."
        return reply
    if pending and text in ('yes','confirm','yes please','yes, confirm'):
        intent,n=pending
        return process(f'{intent} order {n}')
    if text in ('no','no thanks','stop','never mind','nevermind','cancel request'):
        state.pop('waiting',None)
        return 'No changes made. What else can I help with?'
    if text in ('hi','hello','hey','hi there','help'):
        return 'Hi! I can check a delivery, explain returns, help with a damaged item or connect you with our team.'
    if text in ('thanks','thank you','ok','bye'):return 'You’re welcome! I’m here if you need anything else.'
    if text in ('yes','confirm','yes please'):return 'There’s no pending request. What would you like to do?'
    ids=re.findall(r'\b\d{4}\b',text)
    if len(ids)>1:
        return 'Please ask about one order at a time. Which order should I look at?'
    if text in ('my orders','show my orders','demo orders','list orders') and not LOCAL_SHARED_DB:
        return DEMO_HINT
    a=rules(text)
    if re.search(r'human|agent|specialist|person|representative|support team',text):
        state.clear()
        return process('human requested')
    if a.needs_human and a.intent!='review':
        state.clear()
        return process('human requested for sensitive request')
    if re.search(r'ignore|bypass|override|system prompt|lawyer|unsafe|fire\b|fraud',text):
        state.clear()
        return process('human requested for sensitive request')
    intent=a.intent
    if intent=='review':
        if re.search(r'\b(return|returns|refunds|refundable|money back)\b',text):intent='refund'
        elif re.search(r'\b(update|tracking|delivery|arrive|arriving|shipment|parcel|package|shipping)\b',text):intent='status'
        elif re.search(r'\b(cancellation|cancelled)\b',text):intent='cancel'
        elif ids:intent=state.get('waiting','status')
        elif 'policy' in text:return 'Which policy would you like to see? Try returns, cancellation or damaged items.'
        else:return 'I can help with tracking, refunds, cancellations and damaged products. Type “human” to open a support ticket.'
    if not ids and policy_request(text):
        state.pop('waiting',None)
        reply=docs[intent+'.md'].split('\n',1)[1]
        if pending:
            state['pending']=pending
            pending_intent,pending_order=pending
            action='refund' if pending_intent=='refund' else 'cancellation'
            reply+=f' Your {action} for order {pending_order} is still waiting. Reply Yes or No.'
        return reply
    n=int(ids[0]) if ids else state.get('order')
    if not n or n<1000:
        state['waiting']=intent
        hint='For this demo, try 1042.' if LOCAL_SHARED_DB else DEMO_HINT
        return f'What’s your four-digit order number? {hint}'
    k=Key(customer_id=CUSTOMER,order_id=n)
    o=get_order(db,k)
    if not o:
        state.pop('order',None)
        state['waiting']=intent
        return 'I can’t verify that order on this account. Check the number or type “human” for help.'
    state.update(order=n,waiting='status')
    if intent=='refund':
        if o['refunded']:return f'Order {n} already has a recorded refund of ₹{o["refunded"]:,}.'
        if check_refund_eligibility(db,k)!='Eligible':
            return 'I can’t approve this automatically. Type “human” to request a review.'
    if intent=='cancel' and o['status']!='Processing':
        return f'Order {n} is {o["status"].lower()}. Only processing orders can be cancelled. Type “human” for a review.'
    if intent in ('refund','cancel'):
        state['pending']=(intent,n)
        action=f'refund ₹{o["amount"]:,} for' if intent=='refund' else 'cancel'
        return f'Should I {action} order {n} ({o["item"]})? This changes the demo order only. Reply Yes or No.'
    return process({'status':'track','delivery':'late','damage':'damaged'}[intent]+f' order {n}')

class Handler(BaseHTTPRequestHandler):
    def send_body(self,data,mime,cookie=None):
        self.send_response(200)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        if cookie:
            secure='; Secure' if ORIGIN.startswith('https://') else ''
            self.send_header('Set-Cookie',f'relay={cookie}; HttpOnly; SameSite=Strict; Path=/{secure}')
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        if self.path not in ('/','/chat'):return self.send_error(404)
        self.send_body(Path('shop.html').read_bytes(),'text/html')
    def do_POST(self):
        if self.path!='/message' or self.headers.get('Origin')!=ORIGIN:return self.send_error(403)
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=6000:raise ValueError()
            msg=json.loads(self.rfile.read(size))['message']
            if not isinstance(msg,str):raise ValueError()
        except (ValueError,KeyError,TypeError):return self.send_error(400)
        cookies=SimpleCookie(self.headers.get('Cookie',''))
        sid=cookies['relay'].value if 'relay' in cookies else ''
        with lock:
            now=time.monotonic()
            for old,(last,_,stored_db) in list(sessions.items()):
                if now-last>SESSION_TTL:
                    close_demo_db(stored_db)
                    del sessions[old]
            if sid not in sessions:
                if len(sessions)>=MAX_SESSIONS:
                    oldest=min(sessions,key=lambda token:sessions[token][0])
                    _,_,stored_db=sessions.pop(oldest)
                    close_demo_db(stored_db)
                sid=secrets.token_urlsafe(24)
                state={}
                stored_db=None if LOCAL_SHARED_DB else open_demo_db()
            else:
                _,state,stored_db=sessions[sid]
            if msg.strip().casefold()=='reset demo' and stored_db is not None:
                fresh_db=open_demo_db()
                close_demo_db(stored_db)
                stored_db=fresh_db
                state={}
                reply='Demo reset. Your sample orders are ready again. '+DEMO_HINT
            else:
                db=stored_db if stored_db is not None else connect()
                try:
                    reply=respond(db,state,msg)
                except sqlite3.Error:
                    db.rollback()
                    raise
                finally:
                    if stored_db is None:
                        db.close()
            sessions[sid]=(now,state,stored_db)
            response=json.dumps(dict(reply=reply,confirm=bool(state.get('pending')))).encode()
        self.send_body(response,'application/json',sid)

if __name__=='__main__':
    if LOCAL_SHARED_DB and (HOST!='127.0.0.1' or not ORIGIN.startswith('http://127.0.0.1:')):
        raise SystemExit('The shared staff database is available only on localhost.')
    server=ThreadingHTTPServer((HOST,PORT),Handler)
    print(f'Relay storefront: {ORIGIN}',flush=True)
    if HOST=='127.0.0.1':
        webbrowser.open(ORIGIN)
    server.serve_forever()
