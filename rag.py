"""Retrieve stable, cited snippets. TF-IDF is lexical; MiniLM gives dense semantic vectors."""
from functools import lru_cache
from dataclasses import dataclass, field
from threading import Lock
from time import monotonic
import logging
from knowledge_base import TIPS
from settings import retrieval_backend

@dataclass
class Retrieval:
    tips: list[dict] = field(default_factory=list)
    backend: str = "none"
    warning: str = ""

# A single topic-sized tip is a chunk; using stable keys makes citations reproducible.
def documents():
    return [t for _,t,_ in TIPS]

@lru_cache(maxsize=1)
def tfidf_index():
    from sklearn.feature_extraction.text import TfidfVectorizer
    vec=TfidfVectorizer(stop_words="english",ngram_range=(1,2))
    matrix=vec.fit_transform(documents())
    return vec,matrix

def tfidf_search(query, k):
    from sklearn.metrics.pairwise import cosine_similarity
    vec,matrix=tfidf_index()
    scores=cosine_similarity(vec.transform([query]),matrix)[0]
    ranked=sorted(range(len(TIPS)),key=lambda i:(-scores[i],i))
    # Abstain instead of pretending unrelated tips are relevant.
    return [{"id":TIPS[i][0],"text":TIPS[i][1],"score":round(float(scores[i]),4)}
            for i in ranked[:k] if scores[i]>0]

def _collection(name, vectors):
    import chromadb
    collection=chromadb.EphemeralClient().create_collection(name,metadata={"hnsw:space":"cosine"})
    collection.add(ids=[i for i,_,_ in TIPS],documents=documents(),
                   metadatas=[m for _,_,m in TIPS],embeddings=vectors)
    return collection

@lru_cache(maxsize=1)
def chroma_tfidf_index():
    vec,matrix=tfidf_index()
    return vec,_collection("travel_tfidf",matrix.toarray().tolist())

@lru_cache(maxsize=1)
def semantic_index():
    from sentence_transformers import SentenceTransformer
    model=SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2",device="cpu",
                              local_files_only=True)
    return model,_collection("travel_minilm",model.encode(documents(),normalize_embeddings=True).tolist())

def _chroma_query(collection, vector, k, min_score=0.0):
    r=collection.query(query_embeddings=vector,n_results=k,include=["documents","distances"])
    return [{"id":i,"text":t,"score":round(1-float(d),4)}
            for i,t,d in zip(r["ids"][0],r["documents"][0],r["distances"][0])
            if 1-float(d)>min_score]

# Avoid repeated attempts to initialize an unavailable embedding model.
_lock=Lock()
_failed_until=0.0
def get_retrieval(query: str, k=3, backend=None) -> Retrieval:
    global _failed_until
    k=max(1,min(k,len(TIPS)))
    backend=backend or retrieval_backend()
    try:
        if backend=="chroma-tfidf":
            vec,col=chroma_tfidf_index()
            vector=vec.transform([query])
            tips=_chroma_query(col,vector.toarray().tolist(),k) if vector.nnz else []
            return Retrieval(tips,"Chroma + TF-IDF (lexical)")
        if backend=="minilm":
            with _lock:
                if monotonic()<_failed_until:
                    raise RuntimeError("Embedding model temporarily unavailable")
                try:
                    model,col=semantic_index()
                except Exception:
                    _failed_until=monotonic()+60
                    raise
            vector=model.encode([query],normalize_embeddings=True).tolist()
            return Retrieval(_chroma_query(col,vector,k,min_score=0.20),"Chroma + MiniLM (semantic)")
        return Retrieval(tfidf_search(query,k),"TF-IDF (lexical)")
    except Exception as exc:
        logging.getLogger("tripcraft").warning("retrieval_fallback type=%s", type(exc).__name__)
        return Retrieval(tfidf_search(query,k),"TF-IDF (lexical)",f"Requested {backend} unavailable. Using local lexical retrieval.")

def retrieve(query: str,k=3,semantic=False):
    # Compatibility helper for earlier exercises; semantic asks explicitly for MiniLM.
    return get_retrieval(query,k,"minilm" if semantic else "tfidf").tips
