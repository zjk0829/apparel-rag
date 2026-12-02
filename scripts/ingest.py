"""python -m scripts.ingest path/to/manifest.json"""
import argparse
from app import build_service
from base.config import Settings
from rag_qa.core.document_processor import Chunker
from rag_qa.ingest import import_manifest

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('manifest')
    args=parser.parse_args()
    settings=Settings()
    service=build_service(settings)
    tokenizer=None
    if settings.app_mode=='full':
        from transformers import AutoTokenizer
        tokenizer=AutoTokenizer.from_pretrained(settings.bge_model)
    print(import_manifest(service.store,service.retriever,service.cache,args.manifest,Chunker(tokenizer)))
