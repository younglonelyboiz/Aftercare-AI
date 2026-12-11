"""Local parent/child hybrid IR. The same implementation serves CLI and evaluation.

Indexes are derived artifacts; original parent content/IDs remain unchanged.
Callers must supply only documents they are authorized to search.
"""
from dataclasses import dataclass
import re
import numpy as np
from rank_bm25 import BM25Okapi

from .ingest.quality_pdf import child_windows


def tokens(text):
    words=re.findall(r'\w+',text.lower())
    return words+[a+'_'+b for a,b in zip(words,words[1:])]


@dataclass(frozen=True)
class IRConfig:
    candidate_k: int=50
    rerank_k: int=50
    children: bool=True
    blend: float=0.0  # 0: pure reranker; 1: pure retrieval fusion


CONFIGS={
    'baseline15':IRConfig(15,15,False,0),
    'wide50':IRConfig(50,50,False,0),
    'wide50_blend':IRConfig(50,50,False,0.5),
    'wide50_rrf':IRConfig(50,50,False,1),
    'child50':IRConfig(50,50,True,0),
    'child50_blend':IRConfig(50,50,True,0.5),
}


def make_children(chunks):
    texts=[];parents=[]
    for i,c in enumerate(chunks):
        for text in child_windows(c['content']):
            texts.append(text);parents.append(i)
    return texts,np.array(parents,dtype=np.int32)


class HybridIndex:
    def __init__(self,chunks,parent_vectors,child_vectors=None,child_parents=None):
        if len(chunks)!=len(parent_vectors):raise ValueError('Parent vector count mismatch')
        if child_vectors is not None and (child_parents is None or len(child_vectors)!=len(child_parents)):
            raise ValueError('Child vector count mismatch')
        self.chunks=chunks;self.parents=np.asarray(parent_vectors)
        self.children=child_vectors;self.child_parents=child_parents
        self.groups={}
        for store in ['ALL']+sorted({c.get('knowledge_store','ALL') for c in chunks}-{'ALL'}):
            ids=np.array([i for i,c in enumerate(chunks) if store=='ALL' or c.get('knowledge_store')==store])
            bm=BM25Okapi([tokens(chunks[i]['content']+' '+(chunks[i].get('section_title') or '')) for i in ids]) if len(ids) else None
            self.groups[store]=(ids,bm)

    def candidates(self,query,query_vector,config:IRConfig,store='ALL'):
        if store not in self.groups:return [],{}
        ids,bm=self.groups[store]
        if not len(ids):return [],{}
        ds=self.parents[ids]@query_vector
        dense=[int(ids[i]) for i in np.argsort(-ds,kind='stable')[:config.candidate_k]]
        bs=bm.get_scores(tokens(query))
        sparse=[int(ids[i]) for i in np.argsort(-bs,kind='stable')[:config.candidate_k] if bs[i]>0]
        lists=[dense,sparse]
        if config.children:
            if self.children is None:raise ValueError('This config requires a child index')
            allowed=np.isin(self.child_parents,ids)
            child_ids=np.flatnonzero(allowed)
            scores=self.children[child_ids]@query_vector
            ranking=[];seen=set()
            for j in np.argsort(-scores,kind='stable'):
                parent=int(self.child_parents[child_ids[j]])
                if parent not in seen:
                    ranking.append(parent);seen.add(parent)
                if len(ranking)>=config.candidate_k:break
            lists.append(ranking)
        fused={}
        for seq in lists:
            for rank,i in enumerate(seq,1):fused[i]=fused.get(i,0)+1/(60+rank)
        ids=sorted(fused,key=lambda i:(-fused[i],i))[:config.rerank_k]
        return ids,fused


def rank_candidates(candidates,rerank_scores,config:IRConfig):
    if not candidates:return []
    if config.blend==1:return list(candidates)
    ranked=sorted(candidates,key=lambda i:(-float(rerank_scores[i]),i))
    if config.blend==0:return ranked
    rr={i:r for r,i in enumerate(ranked,1)}
    fused={i:(1-config.blend)/(20+rr[i])+config.blend/(20+r) for r,i in enumerate(candidates,1)}
    return sorted(candidates,key=lambda i:(-fused[i],i))
