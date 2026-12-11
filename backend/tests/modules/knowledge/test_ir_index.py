import numpy as np
from src.modules.knowledge.ir_index import HybridIndex, IRConfig, make_children, rank_candidates


def test_child_hits_return_parent_and_respect_store_filter():
    chunks=[{'chunk_id':'a','content':'thuốc kiểm soát hen','knowledge_store':'care'},
            {'chunk_id':'b','content':'cấp cứu khó thở','knowledge_store':'emergency'}]
    idx=HybridIndex(chunks,np.array([[1.,0.],[0.,1.]]),np.array([[0.,1.],[1.,0.]]),np.array([0,1]))
    ids,_=idx.candidates('thuốc',[0.,1.],IRConfig(50,50,True),store='care')
    assert ids==[0]
    assert idx.candidates('thuốc',[0.,1.],IRConfig(),store='missing')==([],{})


def test_rerank_never_injects_a_positive_outside_candidates():
    assert rank_candidates([2,1],{0:100,1:3,2:2},IRConfig())==[1,2]
    assert rank_candidates([2,1],{},IRConfig(blend=1))==[2,1]


def test_child_mapping_does_not_change_parent_text():
    chunks=[{'content':' '.join(str(i) for i in range(150))}]
    original=chunks[0]['content']
    texts,parents=make_children(chunks)
    assert len(texts)==len(parents)==2 and set(parents)=={0}
    assert chunks[0]['content']==original
