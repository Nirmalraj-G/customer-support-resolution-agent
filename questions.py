from rag import retrieve
import json
qs={'refund':['Can I get my money back?','What is the refund cap?','What is the return window?','Can a purchase be refunded twice?'],
'delivery':['My parcel is delayed','The shipment is overdue','What if delivery is late?'],
'cancel':['Stop a processing order','Can I cancel after shipping?','How to request cancellation?'],
'damage':['My product is broken','I received the wrong item','What evidence for damaged goods?'],
'status':['How can I track my order?','What is the current status?'],
'privacy':['Protect my personal information','Should I send my password?'],
'review':['Can I talk to a human?','When to escalate a dispute?','I need a specialist']}
rows=[]
for topic,questions in qs.items():
    for q in questions:
        sources=[x['source'] for x in retrieve(q)]
        rows.append(dict(question=q,expected=topic+'.md',sources=sources,hit=topic+'.md' in sources))
print(sum(r['hit'] for r in rows),len(rows))
open('results/retrieval.json','w').write(json.dumps(rows,indent=2))
