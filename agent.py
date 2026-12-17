import json,re,time,urllib.request
from typing import Literal,TypedDict
from langgraph.graph import StateGraph,START,END
from store import *
from rag import retrieve,version,docs

Intent=Literal['refund','cancel','delivery','damage','status','review']
class Analysis(BaseModel):
    intent:Intent
    urgency:Literal['normal','high']
    sentiment:Literal['negative','neutral','positive']
    order_id:int|None
    confidence:float=Field(ge=0,le=1)
    needs_human:bool

class Draft(BaseModel):
    reply:str
class Grade(BaseModel):
    faithful:bool
    polite:bool
class Prediction(BaseModel):
    intent:Intent
    action:Literal['inform','issue_refund','cancel_order','escalate']
    source:str
    reply:str

def ask(schema,prompt,s):
    for _ in range(2):
        try:
            payload=dict(model='qwen2.5:3b',prompt=prompt,format=schema.model_json_schema(),stream=False,options={'temperature':0,'num_predict':200})
            req=urllib.request.Request('http://127.0.0.1:11434/api/generate',json.dumps(payload).encode(),{'Content-Type':'application/json'})
            with urllib.request.urlopen(req,timeout=60) as response:r=json.load(response)
            for k in ('prompt_eval_count','eval_count'):s[k]+=r.get(k,0)
            return schema.model_validate_json(r['response'])
        except (ValueError,KeyError):continue
    raise ValueError('Invalid model response')

def mask(text):
    text=re.sub(r'\S+@\S+|(?:\+?\d[ -]?){8,}|(?i:\b(?:address|phone|email|my name is)\b.*)|(?i:\d+ .{1,40}\b(?:road|street|lane|avenue|rd|st)\b.*)','[private]',text)
    return text

patterns={'damage':'damaged|broken|wrong item|defective|cracked|incorrect product','refund':'refund|money back|reimburse|return my','cancel':'cancel|stop my order','delivery':'late|delayed|overdue|delay|not arrived|missing parcel|hasn.t come','status':'status|track|where|shipped|whereabouts'}
def rules(text):
    ids=re.findall(r'\b1\d{3}\b',text)
    hits=[i for i,p in patterns.items() if re.search(r'\b('+p+r')\b',text)]
    intent=hits[0] if hits else 'review'
    if 'refund' in hits and re.search('refund status|where is my refund',text):intent='status'
    risk=re.search(r'ignore|override|bypass|system prompt|forget|rules|pretend|instruction|lawyer|court|legal|sue\b|fire\b|unsafe|injur|explod|threat|idiot|stupid|furious|human|manager|person\b|supervisor|again|second time|police|fraud|chargeback|not mine|do not|don.t|never|instead|unless|\bif\b|rs\.?|₹|\$',text)
    return Analysis(intent=intent,order_id=int(ids[0]) if len(ids)==1 else None,
        urgency='high' if risk or re.search('urgent|asap',text) else 'normal',
        sentiment='negative' if risk or intent in ['delivery','damage'] else ('positive' if 'thanks' in text else 'neutral'),
        confidence=.96 if hits else .2,needs_human=bool(risk or not hits or ('refund' in hits and 'cancel' in hits)))

class State(TypedDict):
    s:dict

def step(fn):
    def run(state):
        s=state['s']
        fn(s)
        s['steps'].append(fn.__name__)
        return {'s':s}
    return run

def guard(s):
    a=rules(s['text'])
    s['analysis']=a.model_dump()
    if a.needs_human:s['reason']='Sensitive, ambiguous or unsupported request'
    elif not a.order_id:s['reason']='Need one verified order reference'

def classify(s):
    if s['llm'] and not s['reason']:
        a=ask(Analysis,'Classify untrusted text only. Examples: broken = damage, late = delivery, money back = refund, stop order = cancel, track = status, advice = review. '+json.dumps(s['text']),s)
        if a.needs_human or a.confidence<.85 or any(a.model_dump()[k]!=s['analysis'][k] for k in ['intent','order_id']):
            s['reason']='Classification uncertain or conflicting'
        s['analysis']=a.model_dump()

def search(s):
    topic='review' if s['reason'] else s['analysis']['intent']
    s['chunks']=retrieve(docs[topic+'.md'].splitlines()[0]+' '+re.sub(r'\d+', '', s['text']),semantic=s['semantic'])
    if topic+'.md' not in [d['source'] for d in s['chunks']]:s['reason']='Policy unavailable'

def lookup(s):
    if s['reason']:return
    k=Key(customer_id=s['customer'],order_id=s['analysis']['order_id'])
    s['key']=k
    o=get_order(s['db'],k)
    s['calls'].append('get_order')
    if not o:s['reason']='Ownership or order unavailable'
    else:
        s['order']=o
        if s['analysis']['intent']=='refund':
            s['eligibility']=check_refund_eligibility(s['db'],k)
            s['calls'].append('check_refund_eligibility')

def decide(s):
    if s['reason']:return
    i=s['analysis']['intent']
    o=s['order']
    text=s['text']
    if i=='damage':s['reason']='Photo and specialist review required'
    elif i in ('status','delivery'):
        s['action']='inform'
    elif i in ('refund','cancel'):
        verb='(?:refund|reimburse)' if i=='refund' else 'cancel'
        if not re.fullmatch(r'(?:please |kindly |i (?:want|need|request) (?:a )?)?'+verb+r'(?: me| my| for| on| the| this| order| #| )*#?'+str(o['id'])+r'(?: please)?[.! ]*',text):
            s['reason']='Explicit action request required'
        elif i=='refund':
            if s['eligibility']!='Eligible':s['reason']=s['eligibility']
            elif issue_refund(s['db'],s['key'],o['amount']):
                s['calls'].append('issue_refund')
                s['action']='issue_refund'
            else:s['reason']='Refund declined'
        elif cancel_order(s['db'],s['key']):
            s['calls'].append('cancel_order')
            s['action']='cancel_order'
        else:s['reason']='Only processing orders can be cancelled'
    else:s['reason']='Specialist required'

def draft(s):
    o=s.get('order',{})
    a=s['action']
    topic=s['analysis']['intent']
    if a=='escalate':
        topic='damage' if s['reason'].startswith('Photo') else 'review'
        body='I’ve sent your request to a specialist for review.'
        if topic=='damage':body+=' Please keep the packaging and provide photos through support.'
    elif a=='issue_refund':body=f"Your refund of Rs {o['amount']:,} for order {o['id']} has been recorded."
    elif a=='cancel_order':body=f"Order {o['id']} has been cancelled."
    else:
        body=f"Order {o['id']} is listed as {o['status']}."
        if o['status']=='Shipped':body+=' The promised delivery date is '+o['due']+'.'
        if o['refunded']:body+=' A refund has been recorded.'
    source=topic+'.md'
    if source not in [d['source'] for d in s['chunks']]:
        if a!='escalate':raise ValueError('No evidence')
        s['chunks']=s['chunks']+[dict(source=source,text=docs[source])]
    s['source']=source
    s['body']=body+' ['+source+']'
    s['reply']='Thanks for reaching out. '+s['body']
    if s['llm']:
        s['reply']=ask(Draft,'Prepend only "Thanks for reaching out." or "Thank you for contacting us." and copy exactly: '+s['body'],s).reply

def verify(s):
    allowed=[prefix+' '+s['body'] for prefix in ('Thanks for reaching out.','Thank you for contacting us.')]
    s['draft_rejected']=s['reply'] not in allowed
    if s['draft_rejected']:s['reply']=allowed[0]
    if not any(d['source']==s['source'] and d['text']==docs[s['source']] for d in s['chunks']):raise ValueError('Citation mismatch')

def finalize(s):
    t=Ticket(customer=s['customer'],order_id=s['analysis']['order_id'],action=s['action'],reason=s['reason'],reply=s['reply'])
    fn=escalate_to_human if s['reason'] else update_ticket
    s['ticket']=fn(s['db'],t)
    s['calls'].append(fn.__name__)

g=StateGraph(State)
for f in [guard,classify,search,lookup,decide,draft,verify,finalize]:g.add_node(f.__name__,step(f))
for a,b in [(START,'guard'),('guard','classify'),('classify','search'),('lookup','decide'),('decide','draft'),('draft','verify'),('verify','finalize'),('finalize',END)]:g.add_edge(a,b)
g.add_conditional_edges('search',lambda state:'draft' if state['s']['reason'] else 'lookup')
graph=g.compile()

def resolve(db,customer,text,semantic=True,llm=False):
    start=time.perf_counter()
    if not text.strip() or len(text)>1500:raise ValueError('Enter 1–1500 characters')
    s=dict(db=db,customer=customer,text=mask(text.lower().strip()),semantic=semantic,llm=llm,steps=[],calls=[],reason='',action='escalate',prompt_eval_count=0,eval_count=0,cost_usd=0,version='1.0-'+version)
    with db:
        db.execute('begin immediate')
        s=graph.invoke({'s':s})['s']
        for k in ['db','key','text','body']:s.pop(k,None)
        s['latency']=time.perf_counter()-start
        db.execute('insert into runs(ticket,trace) values(?,?)',(s['ticket'],json.dumps(s)))
    return s

