import os,re,hashlib
from pathlib import Path
from functools import lru_cache
os.environ['ANONYMIZED_TELEMETRY']='False'
docs={p.name:p.read_text(encoding='utf8').strip() for p in sorted(Path('data/policies').glob('*.md'))}
version=hashlib.sha256(str(docs).encode()).hexdigest()[:12]

@lru_cache
def index():
    import chromadb,torch
    from sentence_transformers import SentenceTransformer
    torch.set_num_threads(3)
    model=SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2',device='cpu')
    collection=chromadb.PersistentClient(path='.vectors').get_or_create_collection('policies-'+version,embedding_function=None)
    if collection.count()!=len(docs):
        collection.upsert(ids=list(docs),documents=list(docs.values()),metadatas=[dict(source=k,title=v.splitlines()[0]) for k,v in docs.items()],embeddings=model.encode(list(docs.values()),normalize_embeddings=True).tolist())
    return model,collection

@lru_cache(maxsize=512)
def retrieve(query,k=3,semantic=True):
    if semantic:
        m,c=index()
        names=c.query(query_embeddings=m.encode([query],normalize_embeddings=True).tolist(),n_results=min(k,len(docs)))['ids'][0]
    else:
        words=lambda x:set(re.findall('[a-z]+',x.lower()))-set('my the a is i to for order an and'.split())
        names=sorted(docs,key=lambda n:-len(words(query)&words(docs[n])))[:k]
    return [dict(source=n,text=docs[n]) for n in names]
