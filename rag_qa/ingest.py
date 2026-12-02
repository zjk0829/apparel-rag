import json
from pathlib import Path
from rag_qa.core.document_processor import Chunker

def publish_document(store, retriever, cache, path, meta, chunker=None):
    required = {'doc_id','version','brand','channel','effective_from'}
    if not required <= meta.keys():
        raise ValueError('文档元数据缺失: ' + str(required-meta.keys()))
    if not store.valid(meta):
        raise ValueError('当前发布命令仅支持立即生效且未过期的版本；未来版本需到生效日再发布')
    # 已发布版本不可覆盖，避免并发读到混合内容。修改时必须提高版本号。
    if store.document_active(meta['doc_id'], meta['version']):
        return {'skipped': True, 'doc_id': meta['doc_id']}
    parents, children = (chunker or Chunker()).split(path, meta)
    if not parents:
        raise ValueError('文档没有可索引的正文')
    for parent in parents:
        parent['children'] = [c for c in children if c['parent_id']==parent['id']]
    store.stage(parents)
    retriever.publish(children)  # 失败则旧版本保持激活，新版本不可查询。
    store.activate(meta['doc_id'], meta['version'])
    cache.clear_faq()
    return {'doc_id':meta['doc_id'], 'parents':len(parents), 'children':len(children)}

def import_manifest(store, retriever, cache, manifest_path, chunker=None):
    manifest_path=Path(manifest_path)
    entries=json.loads(manifest_path.read_text(encoding='utf-8'))
    return [publish_document(store,retriever,cache,manifest_path.parent / e['file'],
                             {k:v for k,v in e.items() if k!='file'},chunker) for e in entries]
