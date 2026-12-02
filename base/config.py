from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Literal

ROOT = Path(__file__).resolve().parents[1]

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / '.env', extra='ignore')
    app_mode: Literal['demo', 'full'] = 'demo'
    database_url: str = 'sqlite:///runtime/ecommerce.db'
    redis_url: str = 'redis://localhost:6379/0'
    milvus_uri: str = 'http://localhost:19530'
    milvus_collection: str = 'apparel_children'
    bge_model: str = 'BAAI/bge-m3'
    rerank_model: str = 'BAAI/bge-reranker-v2-m3'
    model_device: str = 'cpu'
    llm_base_url: str = 'http://localhost:8000/v1'
    llm_api_key: str = 'local-not-secret'
    llm_model: str = 'Qwen-7B-Chat'
    service_api_key: str = ''
    pending_ttl: int = 900
    faq_ttl: int = 3600
    rerank_threshold: float = 0.55
    recall_k: int = 30
    fusion_k: int = 10
    final_k: int = 5
