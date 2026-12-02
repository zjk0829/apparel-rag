# 服饰电商知识治理与 RAG 智能问答

面向服饰品牌客服的辅助查询项目。客服提交问题，系统返回商品规格、政策或洗护依据；缺少款号、尺码时保存任务并继续查询。消费者回复由客服确认。

本仓库使用 **虚构演示数据**。提供可离线运行的轻量演示，以及 MySQL / Redis / Milvus / BGE / Qwen 完整服务接入代码。完整模式需要另行准备基础服务和模型，本地演示不代表完整模型链路的效果。

![客服辅助查询工作台](docs/workbench-desktop.png)

## 快速开始（Windows）

已准备本地虚拟环境时，在本目录执行：

```powershell
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 18080
```

首次使用也可运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\start-demo.ps1
```

打开 http://127.0.0.1:18080 ，API 文档为 http://127.0.0.1:18080/docs 。首次安装依赖需要网络，之后 demo 查询不依赖外部模型。建议 Python 3.11/3.12。

跨平台手动启动：

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
python -m uvicorn app:app --host 127.0.0.1 --port 18080
```

Docker 演示：`docker compose up --build demo`。

## 可以直接演示的场景

| 提问 | 预期行为 |
|---|---|
| 退款一般需要多久 | 审核 FAQ 优先匹配 |
| A001 的面料是什么 | 查询商品档案，不要求无关尺码 |
| A001 的 M 码衣长多少 | 精确查 SKU，返回 cm 单位 |
| A001 的面料是什么，能机洗吗 | 参数 + 洗护文档联合查询 |
| 这件羊毛大衣的面料是什么 | 先追问款号，填 A001 后恢复原任务 |
| 退货需要满足什么条件 | 保留定制、贴身衣物等例外条款 |
| 我的退款已经到账了吗 | 超范围，提示在业务系统核实 |

演示含 3 个款号、18 个 SKU、5 份 Markdown 商品/政策文档、3 条 FAQ。示例政策不是实际商家的承诺。

## 两种运行模式

| 能力 | demo（已运行验证） | full（需外部服务联调） |
|---|---|---|
| 结构化数据 | SQLite | MySQL，SQLAlchemy 参数化查询 |
| FAQ 与待处理状态 | 单进程内存 TTL | Redis TTL，品牌/渠道/会话隔离 |
| 路由 | 可解释的词规则 | LangChain 调用 Qwen，一次抽取意图与槽位 |
| 文档检索 | 中文 BM25，原文证据展示 | BGE-M3 Dense + Sparse，Milvus FLAT / SPARSE_INVERTED_INDEX |
| 排序 | BM25 排序 | RRF Top10 → BGE-Reranker 子块 Top5 → 父块回填 |
| 答案 | 参数模板 + 原文摘录 | 基于证据的 Qwen 生成 |
| 切分 | 按字符近似 1200/300/50 | BGE tokenizer 按 Token 1200/300/50 |

详细配置见 [完整部署说明](docs/deployment.md)。demo 使用本地词法检索；full 使用 BGE 语义与稀疏混合检索。

## 查询链路

```mermaid
flowchart TD
  A[客服点击辅助查询] --> B{携带 query_id?}
  B -->|是| C[按品牌/渠道/会话恢复待处理状态]
  B -->|否| D[FAQ 精确匹配 / 保守 BM25 匹配]
  D -->|命中| E[读取有效版本 FAQ 缓存与 SQL 真源]
  D -->|未命中| F[Qwen 或演示规则提取四类路由与槽位]
  C --> G[Pydantic 和商品档案校验]
  F --> G
  G -->|缺参数| H[固定提示 + 保存待处理任务]
  G -->|sku| I[精确查询 SKU]
  G -->|knowledge| J[子块召回与精排 / 父块回填]
  G -->|sku_and_knowledge| K[规格与文档两路查询]
  G -->|other| L[超范围提示]
  I --> M[答案 / 引用 / 业务状态]
  J --> M
  K --> M
```

## API

`POST /api/query`

```json
{"query":"这件大衣的面料是什么？","session_id":"customer-service-session-01","brand":"DEMO","channel":"official"}
```

返回 `waiting_for_input` 与 `query_id` 后，继续提交：

```json
{"query":"A001","session_id":"customer-service-session-01","query_id":"替换为接口返回的32位ID","brand":"DEMO","channel":"official"}
```

可用 `slots` 显式传入 `product_code / size / color`。续查仅合并槽位，更改诉求应发起新查询。响应包含 `status、route、answer、citations、data、missing_fields、elapsed_ms、mode`。状态包括 `answered、waiting_for_input、out_of_scope、evidence_insufficient、expired`。

full 模式业务后端必须发送 `X-API-Key`。品牌/渠道/会话须由可信业务后端绑定；当前不是直接面向消费者的多租户认证平台。

## 数据治理与文档更新

- `python -m scripts.govern_products 商品表.csv 输出.json`：列名映射、空值校验、去重、单位归一；冲突 SKU 拒绝静默覆盖。
- `python -m scripts.ingest data/documents/manifest.json`：MD/TXT/PDF/DOCX 解析、章节与表头保留、父子块入库。
- 扫描或含无文本页 PDF 会明确报错，当前未接入 OCR。
- 发布遵循 SQL 暂存 → 索引写入并 flush → SQL 激活。SQL 活动版本作为检索真源；索引失败保持旧版可查。
- 已激活版本不可原地覆盖，修改内容必须增加版本号。FAQ 依赖文档版本不再有效时不返回，发布后清理 FAQ 缓存。
- demo 启动导入演示 SKU 和 FAQ，状态存于内存，重启后待补充任务丢失；单进程运行。

## 测试与评估

```bash
python -m pytest -q
python -m scripts.evaluate
# full 环境生成报告后才可运行，评估模型调用可能产生费用：
python -m scripts.ragas_evaluate docs/demo-evaluation.json
```

26 项自动化回归测试通过；浏览器已验证补参续查、联合查询与移动布局。详见 [验证记录](docs/verification.json)。

[本地回归报告](docs/demo-evaluation.json) 单独记录实际结果。Recall@5 统计最终子块、父块去重前的证据覆盖；报告中的耗时是串行服务层测量，不能当作生产 API P95。RAGAS 未运行时 `faithfulness=null`。

简历中的 3.2 万条商品/SKU、52.9 万块、600 条标注集及优化效果属于历史项目口径，本演示仓库不生成这些规模，也不把这些数字写成本次实测结果。

## 代码导航

- `app.py / service.py`：接口、查询编排、续查与拒答。
- `mysql_qa/`：商品/FAQ/父块存储、FAQ 匹配。
- `rag_qa/core/`：路由、解析切分、检索与父块回填。
- `rag_qa/ingest.py`：增量版本发布。
- `scripts/`：数据治理、导入、分阶段评估、RAGAS。
- `tests/`：缺参续查、版本失效、商品/会话隔离与 API 回归。
- `static/`：客服辅助查询工作台。

[业务流程与实现清单](docs/implementation-status.md) · [完整部署说明](docs/deployment.md) · [现场演示步骤](docs/demo-guide.md)
