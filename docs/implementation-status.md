# 服饰客服辅助查询：业务流程与实现清单

## 系统定位

服饰品牌客服在工作台提交消费者问题，FastAPI 返回商品参数、知识依据、补充提示或人工核实状态。客服确认后回复消费者。个人订单、物流状态、退款执行属于业务系统范围。

本仓库包含可运行的本地演示模式和需外部服务联调的完整模式。下表区分业务逻辑、适配代码与实际验证，不能将三者等同。

## 需求逐项核对

| 项目要求 | 对应代码 | 实现与验证情况 |
|---|---|---|
| 客服工作台 → 业务后端 → FastAPI | `static/index.html`、`app.py` | 提供参考工作台和服务API；演示页面直接请求API，未连接真实企业业务后端 |
| SKU字段映射、空值与重复数据处理、单位归一 | `scripts/govern_products.py` | Pandas/NumPy实现；CSV治理回归通过，真实商品中心同步未实现 |
| 款号与SKU分离，按所查字段决定变体补充 | `service.py`、`mysql_qa/store.py` | 逻辑及SQLite回归通过；MySQL适配未联调 |
| PDF/DOCX正文、标题、表头解析 | `rag_qa/core/document_processor.py` | 解析代码存在；MD表头测试通过，复杂PDF跨页表格与OCR未实现 |
| 父块1200、子块300、重叠50 Token | `Chunker`、`scripts/ingest.py` | full使用BGE tokenizer，demo使用字符；按章节后再按长度切分，超长条款仍可能跨块 |
| 父块存MySQL，子块存Milvus | `mysql_qa/store.py`、`VectorStore` | 完整适配代码存在，外部存储未联调；demo父子块均存在SQLite |
| FAQ精确匹配 → BM25 → FAQ ID → Redis/SQL | `mysql_qa/faq.py` | 有效版本检查、精确/别名、保守BM25与答案缓存已实现；演示用内存TTL；当前先读SQL权威元数据再读缓存 |
| Qwen一次调用提取四类路由与商品字段 | `QwenRouter.route` | LangChain模型调用和Pydantic校验已实现，尚未实际调用Qwen；demo走规则路由 |
| sku / knowledge / sku_and_knowledge / other | `service.py` | 四类业务分支回归通过；明确的个人交易问题有前置规则拦截 |
| 缺参固定提示、query_id续查 | `service.py`、`base/cache.py` | 保存原问题、路由、槽位、缺失字段、状态；会话/品牌/渠道隔离与TTL回归通过；Redis未联调 |
| 自由文本补充同时变更诉求 | `service.py` | 当前只合并商品槽位，变更诉求需新查询；不自动重新路由合并问题 |
| BGE-M3稠密与稀疏表示 | `VectorStore` | FlagEmbedding适配代码存在，模型未加载验证 |
| Milvus FLAT + SPARSE_INVERTED_INDEX | `VectorStore.__init__` | 索引定义存在，尚未实际建库验证 |
| RRF Top10 → 子块Reranker → 阈值 → Top5 | `VectorStore.search` | 代码顺序与配置相符；未执行真实模型检索；demo只有BM25 |
| 精排之后按parent_id回填并去重 | `fill_parents` | 共用回填逻辑已在demo执行；full检索上游未验证 |
| 引用携带来源、版本、命中块 | `Citation`、`fill_parents` | 已实现，页面展示引用与版本；SKU参数另有结构化来源 |
| 超范围提示、证据不足返回人工核实 | `service.py` | 业务状态及空召回处理已实现；full生成内容的逐项事实验证未实现 |
| 增量更新、旧版失效、FAQ缓存失效 | `rag_qa/ingest.py`、`Store` | 暂存→索引→激活，FAQ依赖版本校验；本地失败/过期回归通过；缓存采用全量FAQ失效，无分布式发布锁 |
| Recall@K、路由、Faithfulness、P95评测 | `scripts/evaluate.py`、`scripts/ragas_evaluate.py` | 本地13题/4题证据标注集已跑；RAGAS未跑；耗时是服务层串行测量，非API并发P95 |
| 历史规模与优化结果 | 外部原始数据与实验记录 | 仓库不含600题原始标注集、历史生产数据及前后对照实验，因此不能复现历史指标 |

## 当前可以得出的结论

业务主流程按服饰客服辅助查询设计，完整模式代码覆盖主要技术组件。当前不能认定为“文档全部细节完全实现并验证”，也不能认定为已部署的企业生产系统。

完成严格对齐还需要：真实环境联调、PDF/DOCX样本验证、超长条款边界处理、真实后端对接、自由文本变更诉求策略、完整测试集与API负载测试。若要验证历史效果，还需原始数据、标注和实验配置。

## 资料与测试

样例商品、政策和FAQ为虚构数据，便于复现流程。`verification.json`记录本地验证范围；`demo-evaluation.json`保留实际评估输出。代码与说明不将样例结果表述为生产业绩。
