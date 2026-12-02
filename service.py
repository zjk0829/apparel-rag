import time
import uuid
from base.schemas import Route, QueryResponse
from mysql_qa.faq import FAQSearch
from rag_qa.core.router import outside, extract_slots

class QueryService:
    def __init__(self, store, cache, router, retriever, settings):
        self.store, self.cache, self.router, self.retriever, self.settings = store,cache,router,retriever,settings
        self.faq = FAQSearch(store, cache, settings.faq_ttl)

    def query(self, request):
        started = time.perf_counter()
        def result(status, answer, route, **kw):
            return QueryResponse(status=status, answer=answer, route=route, session_id=request.session_id,
                                 mode=self.settings.app_mode, elapsed_ms=round((time.perf_counter()-started)*1000,2), **kw)
        query, query_id = request.query, request.query_id
        key = f'pending_query:{request.brand}:{request.channel}:{request.session_id}:{query_id}'
        if query_id:
            pending = self.cache.get(key)
            if not pending:
                return result('expired','该待处理查询已过期或不属于当前会话，请重新提交完整问题。','other')
            query = pending['original_query']
            route = Route.model_validate(pending['route'])
            # 续查只合并槽位，诉求变更应通过界面的“新查询”独立发起。
            additions = extract_slots(request.query).model_dump(exclude_none=True)
            additions.update(request.slots.model_dump(exclude_none=True))
            route.slots = route.slots.model_copy(update=additions)
        else:
            if outside(query):
                return result('out_of_scope','个人订单、物流及退款状态请前往业务系统查询；本工具仅提供商品资料与通用政策辅助。','other')
            faq = self.faq.search(query, request.brand, request.channel)
            if faq:
                return result('answered',faq['answer'],'faq', citations=[dict(source='审核FAQ',doc_id=faq['id'],version=faq['version'],text=faq['answer'])], trace={'faq_match':faq['match_method']})
            try:
                route = self.router.route(query)
            except Exception:
                return result('evidence_insufficient','路由服务暂不可用或输出不符合结构要求，请人工核实。','other')
            route.slots = route.slots.model_copy(update=request.slots.model_dump(exclude_none=True))
        if route.intent == 'other':
            return result('out_of_scope','当前仅支持服饰商品参数、洗护说明和通用售后政策，请人工核实其他问题。','other')
        missing, rows = [], []
        code = route.slots.product_code
        needs_product = route.product_required or route.intent in ('sku','sku_and_knowledge')
        if needs_product and not code:
            missing.append('product_code')
        elif code:
            rows = self.store.sku(request.brand, code)
            if not rows:
                missing.append('product_code')
            else:
                if route.slots.size:
                    rows = [r for r in rows if r['size']==route.slots.size]
                if route.slots.color:
                    rows = [r for r in rows if r['color']==route.slots.color]
                if not rows:
                    missing += ['size','color']
                elif route.intent in ('sku','sku_and_knowledge'):
                    # 只有所查字段在SKU之间不同，才要求补充变体。
                    for field in route.fields:
                        if len({str(r.get(field)) for r in rows}) > 1:
                            if field in ('length_cm','chest_cm') and not route.slots.size:
                                missing.append('size')
                            elif field not in ('size','color') and not route.slots.color:
                                missing.append('color')
        if missing:
            query_id = query_id or uuid.uuid4().hex
            key = f'pending_query:{request.brand}:{request.channel}:{request.session_id}:{query_id}'
            missing = sorted(set(missing))
            self.cache.put(key, {'query_id':query_id, 'original_query':query, 'route':route.model_dump(), 'missing_fields':missing, 'status':'waiting_for_input'}, self.settings.pending_ttl)
            labels = {'product_code':'商品款号（例如 A001，未知款号请核对）','size':'尺码（例如 M）','color':'颜色（例如 黑色）'}
            return result('waiting_for_input','请补充或核对：'+'、'.join(labels[f] for f in missing)+'。',route.intent,query_id=query_id,missing_fields=missing)
        citations, data, answer_parts, trace = [], [], [], {}
        if route.intent in ('sku','sku_and_knowledge'):
            if not route.fields:
                return result('evidence_insufficient','请明确需要查询的商品参数。',route.intent)
            fields = route.fields
            if any(any(r.get(f) is None for f in fields) for r in rows):
                return result('evidence_insufficient','商品档案未提供所需字段，请人工核实。',route.intent)
            data = [{k:r[k] for k in ['sku_id','product_code','size','color']+fields} for r in rows]
            names={'material':'面料成分','length_cm':'衣长(cm)','chest_cm':'胸围(cm)','color':'颜色','size':'尺码'}
            for field in fields:
                values = list(dict.fromkeys(str(r[field]) for r in rows))
                answer_parts.append(f'{code} {names[field]}：'+ '、'.join(values))
            citations.append(dict(source='商品SKU档案',doc_id=code,version=rows[0]['version'],text='；'.join(answer_parts)))
        if route.intent in ('knowledge','sku_and_knowledge'):
            docs, trace = self.retriever.search(query + (' '+code if code else ''),request.brand,request.channel,code)
            citations.extend(docs)
            if not docs:
                return result('evidence_insufficient','\n'.join(answer_parts+['现有资料不足以确认文档部分，请客服人工核实。']),route.intent,citations=citations,data=data,trace=trace)
            context='\n\n'.join(f'[{i+1}] {c["text"]}' for i,c in enumerate(citations))
            if self.settings.app_mode=='full':
                try:
                    answer_parts.append(self.router.answer(query,context))
                except Exception:
                    return result('evidence_insufficient','生成服务不可用，请结合引用人工核实。',route.intent,citations=citations,data=data,trace=trace)
            else:
                answer_parts.append('以下为演示资料原文，请客服核对适用条件：\n'+'\n\n'.join(f'[{i+1}] {c["text"]}' for i,c in enumerate(citations) if c.get('parent_id')))
        if query_id:
            self.cache.delete(key)
        return result('answered','\n'.join(answer_parts),route.intent,citations=citations,data=data,trace=trace)
