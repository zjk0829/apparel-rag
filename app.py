from contextlib import asynccontextmanager
from secrets import compare_digest
from fastapi import FastAPI, Depends, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from base.config import ROOT, Settings
from base.schemas import QueryRequest, QueryResponse
from base.cache import MemoryTTL, RedisTTL
from mysql_qa.store import Store
from rag_qa.core.router import DemoRouter, QwenRouter
from rag_qa.core.vector_store import DemoRetriever, VectorStore
from service import QueryService

def build_service(settings):
    if settings.app_mode=='full' and (not settings.database_url.startswith('mysql') or not settings.service_api_key):
        raise RuntimeError('full模式需配置MySQL DATABASE_URL和SERVICE_API_KEY')
    store=Store(settings.database_url)
    if settings.app_mode=='demo':
        cache=MemoryTTL()
        retriever=DemoRetriever(store,settings)
        from scripts.seed import seed_demo
        seed_demo(store,retriever,cache)
        router=DemoRouter()
    else:
        cache=RedisTTL(settings.redis_url)
        retriever=VectorStore(store,settings)
        router=QwenRouter(settings)
    return QueryService(store,cache,router,retriever,settings)

def create_app(settings=None, service=None):
    settings=settings or Settings()
    @asynccontextmanager
    async def lifespan(app):
        app.state.service=service or build_service(settings)
        yield
        app.state.service.store.engine.dispose()
    app=FastAPI(title='服饰电商知识治理与RAG辅助查询',version='1.0.0',lifespan=lifespan)
    def authorize(x_api_key: str = Header(default='')):
        if settings.app_mode=='full' and not compare_digest(x_api_key,settings.service_api_key):
            raise HTTPException(401,'需要业务后端认证')
    app.mount('/static',StaticFiles(directory=ROOT/'static'),name='static')
    @app.get('/')
    def index():
        return FileResponse(ROOT/'static/index.html')
    @app.get('/health')
    def health():
        return {'status':'ready','mode':settings.app_mode,'demo_data':settings.app_mode=='demo'}
    @app.post('/api/query',response_model=QueryResponse,dependencies=[Depends(authorize)])
    def query(request:QueryRequest):
        try:
            return app.state.service.query(request)
        except Exception:
            import logging
            logging.getLogger(__name__).exception('辅助查询失败')
            raise HTTPException(503,'依赖服务暂不可用，请稍后重试或人工核实')
    return app

app=create_app()
if __name__=='__main__':
    import uvicorn
    uvicorn.run(app,host='127.0.0.1',port=18080)
