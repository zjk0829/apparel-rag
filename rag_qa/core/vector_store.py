"""服饰知识混合检索：FLAT+稀疏 → RRF → 子块精排 → SQL父块回填。"""
import json
from rank_bm25 import BM25Okapi
from rag_qa.core.text import tokens

def eligible(block, brand, channel, product_code):
    return block['brand'] == brand and block['channel'] == channel and block.get('product_code', '') in ('', product_code)

def fill_parents(store, children, brand, channel, product_code):
    citations = {}
    accepted = []
    for child in children:
        parent = store.parent(child['parent_id'])
        if not parent or not eligible(parent, brand, channel, product_code):
            continue
        accepted.append(child['id'])
        key = parent['id']
        if key not in citations:
            citations[key] = dict(source=parent['source'], doc_id=parent['doc_id'], version=parent['version'],
                                  parent_id=key, chunk_ids=[], text=parent['text'])
        citations[key]['chunk_ids'].append(child['id'])
    return list(citations.values()), accepted

class DemoRetriever:
    """轻量词法检索，适用于无外部模型服务的本地演示。"""
    def __init__(self, store, settings):
        self.store, self.settings = store, settings
    def publish(self, children):
        pass  # 演示版从已激活SQL父块重建子块，无外部向量索引。
    def search(self, query, brand, channel, product_code):
        candidates = []
        for parent in self.store.active_parents():
            if eligible(parent, brand, channel, product_code):
                for child in parent['children']:
                    candidates.append(child)
        if not candidates:
            return [], {'retriever': 'demo_bm25', 'child_ids': []}
        scores = BM25Okapi([tokens(c['text']) for c in candidates]).get_scores(tokens(query))
        # 至少有一个业务词重合；款号本身不能证明洗护问题有证据。
        business = set(tokens(query)) - set(tokens(product_code or '')) - {'这款', '这件', '怎么', '什么', '可以', '吗', '的', '是', '能', '我'}
        ranked = [c for score, c in sorted(zip(scores, candidates), key=lambda pair: pair[0], reverse=True)
                  if score > 0 and business.intersection(tokens(c['text']))][:self.settings.final_k]
        citations, ids = fill_parents(self.store, ranked, brand, channel, product_code)
        return citations, {'retriever': 'demo_bm25', 'child_ids': ids, 'parent_count': len(citations)}

class VectorStore:
    def __init__(self, store, settings):
        from FlagEmbedding import BGEM3FlagModel, FlagReranker
        from pymilvus import MilvusClient, DataType
        self.store, self.settings = store, settings
        self.embedder = BGEM3FlagModel(settings.bge_model, use_fp16=False, devices=settings.model_device)
        self.reranker = FlagReranker(settings.rerank_model, use_fp16=False, devices=settings.model_device)
        self.client = MilvusClient(uri=settings.milvus_uri)
        self.collection = settings.milvus_collection
        if not self.client.has_collection(self.collection):
            dim = len(self.embedder.encode(['初始化'], return_dense=True)['dense_vecs'][0])
            schema = self.client.create_schema(auto_id=False, enable_dynamic_field=False)
            for name, length in [('id',100), ('parent_id',100), ('text',65535), ('doc_id',80), ('version',40), ('brand',32), ('channel',32), ('product_code',32)]:
                schema.add_field(name, DataType.VARCHAR, max_length=length, is_primary=(name=='id'))
            schema.add_field('dense_vector', DataType.FLOAT_VECTOR, dim=dim)
            schema.add_field('sparse_vector', DataType.SPARSE_FLOAT_VECTOR)
            indexes = self.client.prepare_index_params()
            indexes.add_index(field_name='dense_vector', index_type='FLAT', metric_type='IP')
            indexes.add_index(field_name='sparse_vector', index_type='SPARSE_INVERTED_INDEX', metric_type='IP')
            self.client.create_collection(self.collection, schema=schema, index_params=indexes)
        self.client.load_collection(self.collection)
    def publish(self, children):
        for start in range(0, len(children), 32):
            batch = children[start:start+32]
            encoded = self.embedder.encode([c['text'] for c in batch], return_dense=True, return_sparse=True, return_colbert_vecs=False)
            rows = []
            for i, child in enumerate(batch):
                row = {k: child.get(k, '') for k in ['id','parent_id','text','doc_id','version','brand','channel','product_code']}
                row['dense_vector'] = encoded['dense_vecs'][i].tolist()
                row['sparse_vector'] = {int(k): float(v) for k,v in encoded['lexical_weights'][i].items()}
                rows.append(row)
            self.client.upsert(self.collection, rows)
        self.client.flush(self.collection)
    def search(self, query, brand, channel, product_code):
        from pymilvus import AnnSearchRequest, RRFRanker
        # SQL中的活动父块是版本真源：仅允许有效版本的子块进入两路召回。
        active = [p['id'] for p in self.store.active_parents() if eligible(p, brand, channel, product_code)]
        if not active:
            return [], {'retriever': 'bge_m3', 'child_ids': []}
        expr = 'parent_id in ' + json.dumps(active)
        encoded = self.embedder.encode([query], return_dense=True, return_sparse=True, return_colbert_vecs=False)
        dense = encoded['dense_vecs'][0].tolist()
        sparse = {int(k): float(v) for k,v in encoded['lexical_weights'][0].items()}
        requests = [AnnSearchRequest([vector], field, {'metric_type': 'IP', 'params': {}}, self.settings.recall_k, expr=expr)
                    for vector, field in [(dense, 'dense_vector'), (sparse, 'sparse_vector')]]
        hits = self.client.hybrid_search(self.collection, requests, RRFRanker(k=60), limit=self.settings.fusion_k,
                                       output_fields=['id','text','parent_id'], consistency_level='Strong')[0]
        children = [{**hit['entity'], 'id': str(hit['id'])} for hit in hits]
        if children:
            scores = self.reranker.compute_score([[query,c['text']] for c in children], normalize=True)
            if isinstance(scores, (float,int)):
                scores = [scores]
            children = [c for score,c in sorted(zip(scores,children),key=lambda x:x[0], reverse=True)
                        if score >= self.settings.rerank_threshold][:self.settings.final_k]
        citations, ids = fill_parents(self.store, children, brand, channel, product_code)
        return citations, {'retriever': 'bge_m3_dense_sparse_rrf_reranker', 'child_ids': ids, 'parent_count': len(citations)}
