import json
from base.config import ROOT, Settings
from rag_qa.ingest import import_manifest

def seed_demo(store,retriever,cache):
    products=json.loads((ROOT/'data/products.json').read_text(encoding='utf-8'))
    faqs=json.loads((ROOT/'data/faqs.json').read_text(encoding='utf-8'))
    store.seed(products,faqs)
    return import_manifest(store,retriever,cache,ROOT/'data/documents/manifest.json')

if __name__=='__main__':
    from app import build_service
    settings=Settings()
    service=build_service(settings)
    if settings.app_mode=='full':
        from rag_qa.core.document_processor import Chunker
        from transformers import AutoTokenizer
        tokenizer=AutoTokenizer.from_pretrained(settings.bge_model)
        service.store.seed(json.loads((ROOT/'data/products.json').read_text(encoding='utf-8')),json.loads((ROOT/'data/faqs.json').read_text(encoding='utf-8')))
        print(import_manifest(service.store,service.retriever,service.cache,ROOT/'data/documents/manifest.json',Chunker(tokenizer)))
    else:
        print('演示数据已准备完成')
