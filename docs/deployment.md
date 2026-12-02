# 运行与完整服务接入

## 本地演示

执行根目录 `start-demo.ps1`，或使用已安装环境运行：

```powershell
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 18080
```

浏览器访问 `http://127.0.0.1:18080`。如端口占用，可将 `18080` 改成 `18081`。不要同时启动两个相同端口的服务。

demo 使用 `runtime/ecommerce.db` 和内存 TTL，无需 Docker、GPU、API Key。为保持演示稳定，启动时导入示例 SKU、FAQ；该模式不适合多人持久化工作台。

## 完整环境

完整链路代码已提供，尚未在本机运行 MySQL / Redis / Milvus / BGE / Qwen 集成验证。建议在 Linux/GPU 环境另建 Python 3.11 虚拟环境，避免影响本地演示依赖。模型下载与推理需要额外磁盘、内存和算力。

1. 复制 `.env.example` 到 `.env`，设置数据库密码并启动基础服务：

```bash
docker compose --profile full up -d mysql redis etcd minio milvus
```

Compose 中的密码默认值仅供本机演示。对外部署前设置 `MYSQL_ROOT_PASSWORD` 和 `MYSQL_PASSWORD`；MySQL、Redis、Milvus端口默认仅绑定本机。

2. 安装应用完整依赖：

```bash
python -m pip install -r requirements-full.txt
```

3. 在独立模型服务环境准备与 Qwen-7B-Chat 兼容的 vLLM 版本，并启动 OpenAI-compatible API。应用通过 `LLM_BASE_URL` 和 `LLM_MODEL` 连接；模型 ID 必须与服务实际 `served-model-name` 一致。vLLM 与旧版 Qwen 的兼容性需在目标 GPU 环境确认，本项目不自动安装或启动模型服务。

4. `.env` 至少修改：

```dotenv
APP_MODE=full
DATABASE_URL=mysql+pymysql://apparel:YOUR_PASSWORD@127.0.0.1:3306/apparel_rag?charset=utf8mb4
MYSQL_PASSWORD=YOUR_PASSWORD
MYSQL_ROOT_PASSWORD=YOUR_ROOT_PASSWORD
REDIS_URL=redis://127.0.0.1:6379/0
MILVUS_URI=http://127.0.0.1:19530
BGE_MODEL=BAAI/bge-m3
RERANK_MODEL=BAAI/bge-reranker-v2-m3
MODEL_DEVICE=cuda:0
LLM_BASE_URL=http://127.0.0.1:8000/v1
LLM_MODEL=Qwen-7B-Chat
LLM_API_KEY=YOUR_MODEL_SERVICE_KEY
SERVICE_API_KEY=YOUR_BACKEND_SERVICE_KEY
```

数据库密码含特殊字符时，须按 URL 规范编码。为本应用配置独立数据库、集合名称、Redis 命名空间与服务密钥。

5. 导入示例资料并启动应用：

```bash
python -m scripts.seed
python -m uvicorn app:app --host 127.0.0.1 --port 18080
```

业务后端用 `X-API-Key` 发送共享服务密钥。界面完整模式提供临时输入框，密钥仅保存在页面内存。正式客服工作台应由业务后端代理，不在前端配置服务密钥。API 接收到的品牌、渠道、session_id 必须来自可信后端的授权上下文。

## 发布与更新

文档 manifest 每条包含 `file, doc_id, version, brand, channel, product_code, effective_from, effective_to`。`doc_id` 全局唯一，可包含品牌与渠道前缀。通用政策 `product_code` 为空；商品说明填写明确款号。

- 每次变更使用新的版本号；已激活版本跳过。发布命令仅支持当前有效版本，未来生效版本应到生效日发布，防止提前替换当前政策。
- SQL 暂存不生效的父块，Milvus upsert/flush 成功后，在 SQL 事务内切换活动版本。
- 检索前从 SQL 获取有效父块白名单，并在 Milvus 两路检索中提前过滤。回填再次检查有效性。
- 旧向量保留但被过滤；当前未提供离线垃圾回收与分布式发布锁。大规模生产数据需改为版本清单/分区过滤，避免巨大的父块 `IN` 表达式。
- 发布失败可重试同一未激活版本。并发发布需要上游串行化；不支持同一文档多发布者竞争。
- FAQ 每次先核对权威元数据及依赖版本，再读取答案缓存。已失效依赖不会返回旧答案；当前以保守的 FAQ 缓存全量清理实现发布失效。
- 待续查只保存意图与槽位，执行时重新查最新有效资料。内存模式重启丢失，Redis模式按 TTL 过期。

## 接口与可靠性边界

`/health` 表示应用启动初始化完成，不持续探测所有外部服务。依赖调用失败时 API 返回 503；模型路由或生成失败返回可核实的业务状态。

状态过期与其他会话访问都返回 `expired`，不泄露任务详情。完成后删除任务，重复提交同一已完成 query_id 返回过期，尚未实现幂等结果复用。

当前同步推理由 FastAPI 的同步端点工作线程执行；生产并发、连接池、限流、请求日志和分布式队列须随实际负载继续配置。该仓库未验证简历所述历史规模。

## 适配参考

- [Milvus 2.5 hybrid_search API](https://milvus.io/api-reference/pymilvus/v2.5.x/MilvusClient/Vector/hybrid_search.md)
- [BGE Reranker 官方说明](https://bge-model.com/tutorial/5_Reranking/5.2.html)
- [FlagEmbedding 官方示例](https://github.com/FlagOpen/FlagEmbedding/blob/master/examples/inference/reranker/README.md)

依赖采用兼容范围；本机演示安装结果记录在 `requirements-demo.lock.txt`。完整模式应在目标环境验证后独立冻结依赖。
