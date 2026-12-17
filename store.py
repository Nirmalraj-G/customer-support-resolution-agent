import sqlite3
from datetime import date,timedelta
from pydantic import BaseModel,Field,ConfigDict,validate_call
from typing import Annotated,Literal

LIMIT=5000
class Key(BaseModel):
    model_config=ConfigDict(strict=True,extra='forbid')
    customer_id:str=Field(pattern=r'^C-\d{4}$')
    order_id:int=Field(ge=1000,le=9999)

def connect(path='support.db', *, check_same_thread=True):
    db=sqlite3.connect(path,timeout=10,check_same_thread=check_same_thread)
    db.row_factory=sqlite3.Row
    db.executescript("""
    CREATE TABLE IF NOT EXISTS customers(id TEXT PRIMARY KEY,name TEXT);
    CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY,customer TEXT,status TEXT,amount INTEGER,placed TEXT,due TEXT,delivered TEXT);
    CREATE TABLE IF NOT EXISTS order_items(order_id INTEGER PRIMARY KEY,item TEXT);
    CREATE TABLE IF NOT EXISTS refunds(order_id INTEGER PRIMARY KEY,amount INTEGER,created DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY,customer TEXT,order_id INTEGER,action TEXT,reply TEXT,reason TEXT);
    CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY,created DEFAULT CURRENT_TIMESTAMP,ticket INTEGER,trace TEXT);
    """)
    if not db.execute('select 1 from orders').fetchone():
        with db:
            for i in range(200):
                n=1000+i
                c=f'C-{i:04}'
                status,price,age=[('Processing',950,1),('Shipped',2500,4),('Delivered',3200,10),('Delivered',6500,10),('Delivered',1800,45),('Shipped',4600,14),('Cancelled',800,3),('Delivered',5000,32),('Processing',7200,2),('Shipped',999,12)][i%10]
                day=lambda a:(date.today()-timedelta(days=a)).isoformat()
                db.execute('insert into customers values(?,?)',(c,f'Shopper {i}'))
                db.execute('insert into orders values(?,?,?,?,?,?,?)',(n,c,status,price,day(age),day(age-5),day(age-2) if status=='Delivered' else None))
                db.execute('insert into order_items values(?,?)',(n,['Keyboard','Mouse','Headset','Speaker','Charger','Webcam','Router'][i%7]))
    return db

def get_order(db,key:Key):
    key=Key.model_validate(key)
    row=db.execute("""select o.*,i.item,r.amount as refunded from orders o
    join order_items i on i.order_id=o.id left join refunds r on r.order_id=o.id
    where o.id=? and o.customer=?""",(key.order_id,key.customer_id)).fetchone()
    return dict(row) if row else None

def late(order):
    return (date.today()-date.fromisoformat(order['due'])).days

def check_refund_eligibility(db,key:Key):
    o=get_order(db,key)
    if not o:return 'Order unavailable'
    if o['refunded'] is not None:return 'Already refunded'
    if not 0<o['amount']<=LIMIT:return 'Outside automatic limit'
    if o['status']=='Delivered' and o['delivered'] and 0<=(date.today()-date.fromisoformat(o['delivered'])).days<=30:return 'Eligible'
    if o['status']=='Shipped' and late(o)>=7:return 'Eligible'
    return 'Outside delivery or return rules'

@validate_call(config=ConfigDict(arbitrary_types_allowed=True))
def issue_refund(db:sqlite3.Connection,key:Key,amount:Annotated[int,Field(strict=True,gt=0,le=LIMIT)]):
    o=get_order(db,key)
    if not o or amount!=o['amount'] or check_refund_eligibility(db,key)!='Eligible':return False
    return db.execute("insert or ignore into refunds(order_id,amount) values(?,?)",(key.order_id,amount)).rowcount==1

def cancel_order(db,key:Key):
    k=Key.model_validate(key)
    return db.execute("""update orders set status='Cancelled' where id=? and customer=? and status='Processing'
    and not exists(select 1 from refunds where order_id=orders.id)""",(k.order_id,k.customer_id)).rowcount==1

class Ticket(BaseModel):
    customer:str=Field(pattern=r'^C-\d{4}$')
    order_id:int|None
    action:Literal['issue_refund','cancel_order','inform','escalate']
    reply:str=Field(min_length=1)
    reason:str

def update_ticket(db,t:Ticket):
    t=Ticket.model_validate(t)
    return db.execute('insert into tickets(customer,order_id,action,reply,reason) values(?,?,?,?,?)',tuple(t.model_dump().values())).lastrowid

def escalate_to_human(db,t):
    t=Ticket.model_validate(t)
    if t.action!='escalate' or not t.reason:raise ValueError('Missing handoff evidence')
    return update_ticket(db,t)

if __name__=='__main__':
    print(check_refund_eligibility(connect(),Key(customer_id='C-0042',order_id=1042)))
