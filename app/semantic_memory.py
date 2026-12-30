"""Hybrid local retrieval: lexical evidence + concept vectors, optional offline encoder.

No network fetch or new model provider. With PODCAST_MEMORY_MODEL_DIR and
sentence-transformers installed, a local encoder can rank paraphrases.
Otherwise explicit semantic concepts keep the default lightweight.
"""
import math
import os
from collections import Counter
from functools import lru_cache
from pathlib import Path
from . import program_memory

GROUPS=(
("paraguas","sombrilla","parasol","proteger","cubrir","resguardar","refugio"),
("gotera","goteo","filtracion","humedad","agua","lluvia","charco","mojado"),
("misterio","enigma","incognita","pista","hipotesis","teoria","sospecha"),
("amistad","amigo","companero","complicidad","confianza","hermano","hermana"),
("discutir","debate","discrepar","desacuerdo","contradecir","objecion","opinion"),
("calma","tranquilidad","serenidad","reposo","descanso","relajado"),
("alegria","felicidad","contento","entusiasmo","celebracion","emocion"),
("broma","chiste","humor","risa","gracioso","divertido","comedia"),
("viaje","aventura","excursion","camino","recorrido","ruta","paseo"),
("comprender","entender","explicar","aclarar","razonar","interpretar"),
("comida","alimento","refrigerio","merienda","cena","desayuno","almuerzo"),
("miedo","terror","susto","temor","pavor","pesadilla","inquietud"),
("cuidado","proteger","acompanyar","apoyo","consuelo","empatía","ayuda"),
("regalo","obsequio","presente","sorpresa","premio"),
("hogar","casa","vivienda","habitacion","cuarto","sala"),
)
ALIASES={term:f"concept_{i}" for i,g in enumerate(GROUPS) for word in g for term in program_memory.terms(word)}

def vector(text):
    features=Counter()
    for word in program_memory.terms(text):
        features[word]+=1
        if word in ALIASES:features[ALIASES[word]]+=1.3
    return features

def cosine(a,b):
    if not a or not b:return 0.
    dot=sum(v*b.get(k,0) for k,v in a.items())
    den=math.sqrt(sum(x*x for x in a.values())*sum(x*x for x in b.values()))
    return dot/den if den else 0.

@lru_cache(maxsize=1)
def encoder(path):
    if not path or not Path(path).is_dir():return None
    try:
        from sentence_transformers import SentenceTransformer
        return SentenceTransformer(path,local_files_only=True)
    except Exception:return None

@lru_cache(maxsize=2048)
def embedding(path,text):
    model=encoder(path)
    if model is None:return None
    try:return tuple(float(x) for x in model.encode(text,normalize_embeddings=True))
    except Exception:return None

def rank(query,records,text_of,limit=6,*,offline=False):
    q=vector(query)
    if not q:return []
    path=os.getenv("PODCAST_MEMORY_MODEL_DIR","") if offline else ""
    qemb=embedding(path,query[:1500]) if path else None
    ranked=[]
    for i,row in enumerate(records):
        txt=text_of(row);local=cosine(q,vector(txt));dense=0.
        if qemb:
            emb=embedding(path,txt[:1600])
            if emb and len(emb)==len(qemb):dense=max(0.,sum(a*b for a,b in zip(qemb,emb)))
        score=max(local,dense*.85) if dense>=.55 else local
        if score>=.065:ranked.append((score,i,row,"offline_embedding" if dense*.85>local and dense>=.55 else "concept_lexical"))
    ranked.sort(key=lambda x:(x[0],x[1]),reverse=True)
    return ranked[:limit]

def evidence_ledger(rows):
    # Extract only literal, attributed positions. Do not infer lasting beliefs
    # or imply that a question is unresolved if later answers are ambiguous.
    eligible=[r for r in rows if r["basis"] in {"published","confirmed"} and r["action"] in {"narrate","banter"}]
    result={}
    for who in ("gizmito","perlita"):
        refs=[r for r in eligible if r["speaker"]==who and r.get("intent") in {"challenge","interpret","concede","reconcile","question"}][-3:]
        result[who]=[{"turn":r["turn"],"text":r["text"],"intent":r["intent"],"basis":r["basis"]} for r in refs]
    return result
