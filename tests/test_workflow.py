import json
import time
import pytest
from fastapi.testclient import TestClient
from base.config import Settings, ROOT
from base.schemas import QueryRequest
from base.cache import MemoryTTL
from app import build_service, create_app
from rag_qa.ingest import publish_document

@pytest.fixture
def service(tmp_path):
    return build_service(Settings(database_url='sqlite:///'+(tmp_path/'test.db').as_posix(),app_mode='demo'))

def ask(service, query, **kwargs):
    return service.query(QueryRequest(query=query,session_id='session-test-001',**kwargs))

def test_faq(service):
    r=ask(service,'退款一般需要多久')
    assert r.route=='faq' and r.status=='answered'
    assert r.citations[0].doc_id=='FAQ001'

def test_personal_refund_never_faq(service):
    for q in ['我的退款已经到账了吗','帮我查物流','帮我执行退款']:
        assert ask(service,q).status=='out_of_scope'

def test_material_without_size(service):
    r=ask(service,'A001 面料是什么')
    assert r.status=='answered' and '羊毛80%' in r.answer

def test_exact_length(service):
    r=ask(service,'A001 的 M 码衣长多少')
    assert r.status=='answered'
    assert all(row['length_cm']==100 and row['size']=='M' for row in r.data)

def test_need_size_resume(service):
    first=ask(service,'A001 衣长多少')
    assert first.missing_fields==['size']
    final=ask(service,'M',query_id=first.query_id)
    assert final.status=='answered' and final.data[0]['length_cm']==100
    assert ask(service,'M',query_id=first.query_id).status=='expired'

def test_resume_original_question(service):
    first=ask(service,'这件大衣的面料是什么')
    assert first.status=='waiting_for_input'
    final=ask(service,'A001',query_id=first.query_id)
    assert final.status=='answered' and '羊毛80%' in final.answer

def test_unknown_code(service):
    r=ask(service,'Z999面料是什么')
    assert r.status=='waiting_for_input' and r.missing_fields==['product_code']

def test_session_scope(service):
    first=ask(service,'这件大衣面料是什么')
    result=service.query(QueryRequest(query='A001',session_id='other-session',query_id=first.query_id))
    assert result.status=='expired'

def test_tasks_do_not_cross(service):
    a=ask(service,'这件大衣面料是什么')
    b=ask(service,'这件衬衫M码衣长多少')
    assert a.query_id!=b.query_id
    assert '羊毛80%' in ask(service,'A001',query_id=a.query_id).answer
    assert ask(service,'B002',query_id=b.query_id).data[0]['length_cm']==70

def test_pending_expired(service):
    service.settings.pending_ttl=0
    r=ask(service,'这件衣服面料是什么')
    assert ask(service,'A001',query_id=r.query_id).status=='expired'

def test_hybrid(service):
    r=ask(service,'A001面料是什么，能机洗吗')
    assert r.route=='sku_and_knowledge' and r.status=='answered'
    assert '羊毛80%' in r.answer and '不可机洗' in r.answer
    assert any(c.parent_id for c in r.citations)

def test_product_filter(service):
    r=ask(service,'B002 能机洗吗')
    assert r.status=='answered' and '轻柔模式' in r.answer
    assert all(c.doc_id!='manual-a001' for c in r.citations)

def test_policy_exceptions(service):
    r=ask(service,'退货需要满足什么条件')
    assert r.status=='answered' and '定制商品' in r.answer and '已拆封' in r.answer

def test_brand_isolation(service):
    r=ask(service,'退货需要满足什么条件',brand='OTHER')
    assert r.status=='evidence_insufficient'
    assert ask(service,'退款一般需要多久',channel='marketplace').route!='faq'

def test_version_publish_and_cache_invalidation(service,tmp_path):
    ask(service,'退款一般需要多久')
    path=tmp_path/'new.md';path.write_text('# 退款通用流程\n退款规则已经更新，请核对最新说明。',encoding='utf-8')
    publish_document(service.store,service.retriever,service.cache,path,dict(doc_id='refund-policy',version='v2',brand='DEMO',channel='official',effective_from='2024-01-01'))
    assert not service.store.document_active('refund-policy','demo-v1')
    assert ask(service,'退款一般需要多久').route!='faq'
    assert not any(k.startswith('faq:') for k in service.cache.values)

def test_failed_publish_keeps_old_version(service,tmp_path):
    path=tmp_path/'new.md';path.write_text('# 退货政策\n新规则。',encoding='utf-8')
    class Broken:
        def publish(self, children):
            raise RuntimeError('index failure')
    with pytest.raises(RuntimeError):
        publish_document(service.store,Broken(),service.cache,path,dict(doc_id='return-policy',version='v2',brand='DEMO',channel='official',effective_from='2024-01-01'))
    assert service.store.document_active('return-policy','demo-v1')
    assert not service.store.document_active('return-policy','v2')

def test_api_validation(service):
    with TestClient(create_app(service.settings,service)) as client:
        assert client.get('/').status_code==200
        assert client.get('/health').json()['mode']=='demo'
        assert client.post('/api/query',json={'query':' ','session_id':'session-test'}).status_code==422
        assert client.post('/api/query',json={'query':'A001面料','session_id':'session-test','slots':{'product_code':"x' OR 1=1"}}).status_code==422
        r=client.post('/api/query',json={'query':'A001面料','session_id':'session-test'})
        assert r.status_code==200 and r.json()['status']=='answered'

def test_full_auth(service):
    settings=Settings(app_mode='full',service_api_key='test-only-key')
    with TestClient(create_app(settings,service)) as client:
        assert client.post('/api/query',json={'query':'A001面料','session_id':'session-test'}).status_code==401


def test_future_version_does_not_hide_current(service,tmp_path):
    path=tmp_path/'future.md';path.write_text('# 退货政策\n未来政策',encoding='utf-8')
    with pytest.raises(ValueError):
        publish_document(service.store,service.retriever,service.cache,path,dict(doc_id='return-policy',version='v3',brand='DEMO',channel='official',effective_from='2099-01-01'))
    assert service.store.document_active('return-policy','demo-v1')


def test_faq_negation_not_fuzzy_matched(service):
    assert ask(service,'退款一般不需要多久').route!='faq'

def test_faq_same_version_edit_not_stale(service):
    ask(service,'退款一般需要多久')
    rows=service.store.faq_rows('DEMO','official')
    row=next(r for r in rows if r['id']=='FAQ001')
    row['answer']='更新后的审核答案'
    service.store.seed([], [row])
    assert ask(service,'退款一般需要多久').answer=='更新后的审核答案'

def test_expired_document_disables_dependent_faq(service):
    from mysql_qa.store import parents, dumps
    from sqlalchemy import select, update
    with service.store.engine.begin() as conn:
        for row in conn.execute(select(parents.c.id,parents.c.payload).where(parents.c.doc_id=='refund-policy')).all():
            payload=json.loads(row[1]);payload['effective_to']='2000-01-01'
            conn.execute(update(parents).where(parents.c.id==row[0]).values(payload=dumps(payload)))
    assert ask(service,'退款一般需要多久').route!='faq'
