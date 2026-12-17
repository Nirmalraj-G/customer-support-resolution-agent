"""Local storefront. Identity is a server-side demo account, never supplied by chat."""
import json, re, secrets, time, webbrowser, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from pathlib import Path
from agent import connect, resolve, rules, docs, Key, get_order, check_refund_eligibility

CUSTOMER='C-0042'
ORIGIN='http://127.0.0.1:8765'
sessions={}
lock=threading.Lock()

def respond(db,state,message):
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
    ids=re.findall(r'\b\d{4}\b',text)
    if len(ids)>1:return 'Please ask about one order at a time.'
    intent=a.intent
    if intent=='review':
        if re.search(r'\b(return|returns|refunds|refundable|money back)\b',text):intent='refund'
        elif re.search(r'\b(update|tracking|delivery|arrive|arriving|shipment|parcel|package|shipping)\b',text):intent='status'
        elif re.search(r'\b(cancellation|cancelled)\b',text):intent='cancel'
        elif ids:intent=state.get('waiting','status')
        elif 'policy' in text:return 'Which policy would you like to see? Try returns, cancellation or damaged items.'
        else:return 'I can help with tracking, refunds, cancellations and damaged products. Type “human” to open a support ticket.'
    if not ids and (re.search(r'policy|window|how long|limit|how do|how can|eligible|rules',text) or text in ('returns','refunds','cancellation')):
        state.pop('waiting',None)
        return docs[intent+'.md'].split('\n',1)[1]
    n=int(ids[0]) if ids else state.get('order')
    if not n or n<1000:
        state['waiting']=intent
        return 'What’s your four-digit order number? For this demo, try 1042.'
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
        if cookie:self.send_header('Set-Cookie',f'relay={cookie}; HttpOnly; SameSite=Strict; Path=/')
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
            for old in list(sessions):
                if now-sessions[old][0]>1800:del sessions[old]
            if sid not in sessions:sid=secrets.token_urlsafe(24)
            state=sessions.get(sid,(0,{}))[1]
            sessions[sid]=(now,state)
            db=connect()
            try:reply=respond(db,state,msg)
            finally:db.close()
            self.send_body(json.dumps(dict(reply=reply,confirm=bool(state.get('pending')))).encode(),'application/json',sid)

if __name__=='__main__':
    server=ThreadingHTTPServer(('127.0.0.1',8765),Handler)
    webbrowser.open(ORIGIN)
    server.serve_forever()
