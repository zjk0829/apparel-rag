import pytest
from rag_qa.core.document_processor import Chunker, read_sections
from scripts.govern_products import govern

def test_parent_child_identity(tmp_path):
    p=tmp_path/'policy.md';p.write_text('# 退货条件\n'+'保持完好。'*90+'定制商品例外。',encoding='utf-8')
    meta=dict(doc_id='p',version='v1',brand='DEMO',channel='official')
    parents,children=Chunker().split(p,meta)
    assert len(children)>1
    assert all(c['parent_id'] in {p['id'] for p in parents} for c in children)
    assert parents[0]['text'].endswith('定制商品例外。')
    _,v2=Chunker().split(p,{**meta,'version':'v2'})
    assert not {c['id'] for c in children}&{c['id'] for c in v2}

def test_table_headers_preserved(tmp_path):
    p=tmp_path/'sizes.md';p.write_text('# B002 尺码\n|款号|尺码|衣长(cm)|\n|---|---|---|\n|B002|M|70|',encoding='utf-8')
    assert '衣长(cm): 70' in ''.join(read_sections(p))

def test_govern_units_and_duplicates(tmp_path):
    p=tmp_path/'data.csv';p.write_text('款号,SKU,品牌,尺码,颜色,面料,衣长,胸围,版本\na001,A001-M,DEMO,m,黑色,羊毛80%,1000mm,108cm,v1\na001,A001-M,DEMO,m,黑色,羊毛80%,1000mm,108cm,v1',encoding='utf-8')
    result=govern(p)
    assert len(result)==1 and result[0]['length_cm']==100 and result[0]['product_code']=='A001'

def test_empty_doc(tmp_path):
    p=tmp_path/'empty.md';p.write_text('',encoding='utf-8')
    assert Chunker().split(p,dict(doc_id='x',version='v1'))==([],[])
