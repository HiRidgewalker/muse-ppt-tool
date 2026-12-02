# muse-ppt-tool — LLM 生成 PPT（结构化输出 + 固定链路）

用户给材料 + 页数（**3–30，代码强制**）+ 风格 → LLM 只做大纲与逐页内容生成 → 代码渲染 `.pptx` → 上传 MinIO → 更新数据库记录。控制流 100% 在代码里，没有 agent 循环，不存在漏掉上传/落库或死循环。

## 架构 Architecture

```text
POST /tasks ──(同事务: task行 + outbox行)──> dispatch
                                                │ EXECUTION_MODE=inline 同步 / celery 异步
                                                ▼
  parsing → outlining → generating → rendering → uploading → finalize
  材料简报    骨架+大纲     逐页生成     python-pptx   MinIO      DB置succeeded
                                                │
  DB: MySQL 8 (ppt_tasks 状态机)   Storage: MinIO/S3 (DB只存 object key)
  LLM: 云厂商 OpenAI Chat Completion 兼容协议 (openai SDK + base_url)
```

## 管线步骤 Pipeline

| 步骤 | 做什么 | 失败处置 |
|---|---|---|
| parsing | 材料分块，超阈值 Map-Reduce 成简报 | failed(parsing) |
| outlining | 代码先算版式骨架（页数=N），LLM 只填标题/意图，校验后程序化补/裁 | 校验错误回喂重试≤2 |
| generating | `range(N)` 逐页生成单个 SlideContent，可单页定位 | failed(generating) |
| rendering | python-pptx 按版式渲染，回读断言页数==N | failed(rendering) |
| uploading | 上传确定性 key `tasks/{task_id}/deck.pptx`，head 校验大小 | failed(uploading)，重试覆盖同 key 安全 |
| finalize | 单事务写 succeeded + file_key + sha256 + finished_at | — |

状态机：`pending→parsing→outlining→generating→rendering→uploading→succeeded/failed`，failed 记录 `error_step/error_msg/retry_count`，`POST /tasks/{id}/retry` 从失败重试。

页数四重保险：骨架配额（封面首、结尾末、N≥5 带目录、章节页随 N 缩放，3–30 全部精确）→ 大纲只填骨架槽 → 逐页循环计数 → 渲染后回读断言。

有限模板：风格 3 种（business/tech/minimal，`GET /styles`），版式 10 种（cover/agenda/section/bullets/two_column/image_text/table/chart/quote/closing），一版式一渲染函数，16:9。chart 用 python-pptx 原生图表；image_text 在 v1 是彩色占位块 + 文字，不做图片生成。

## 快速开始 Quickstart

### A. Docker Compose（完整栈：MySQL + Redis + MinIO + Celery）

```bash
cp .env.example .env   # 默认 LLM_MOCK=true，无 Key 可跑通
docker compose up --build
curl localhost:8000/health
```

### B. 本地 inline 模式（开发/测试，日均 <100 单足够）

```bash
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
# 测试用 SQLite + memory 存储 + mock LLM：
DATABASE_URL=sqlite:///./dev.db STORAGE_BACKEND=local LLM_MOCK=true EXECUTION_MODE=inline \
  .venv/bin/uvicorn app.main:app --port 8000
.venv/bin/pytest -q
```

## 使用示例

```bash
# 创建（页数 2 或 31 会被 422 拒绝）
curl -X POST localhost:8000/tasks -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: demo-001' \
  -d '{"page_count":8,"style_id":"business","title":"季度复盘","material_text":"本季度……"}'
# 轮询
curl localhost:8000/tasks/<task_id>
# 下载（未 succeeded 返回 409；成功返回预签名 URL）
curl localhost:8000/tasks/<task_id>/download
# 失败重试
curl -X POST localhost:8000/tasks/<task_id>/retry
```

## 环境变量 Env

| 变量 | 说明 |
|---|---|
| DATABASE_URL | 默认 MySQL 8 `mysql+pymysql://…`，测试可换 SQLite |
| REDIS_URL / CELERY_BROKER_URL | Celery broker（后者默认取前者） |
| MINIO_ENDPOINT / ACCESS_KEY / SECRET_KEY / BUCKET / SECURE | MinIO（S3 兼容，boto3） |
| LLM_BASE_URL / LLM_API_KEY / LLM_MODEL | 云厂商 OpenAI 兼容接口三项 |
| LLM_MOCK | `true`=确定性假生成器，不发网络请求 |
| EXECUTION_MODE | `inline` 同步执行 / `celery` 异步 |
| STORAGE_BACKEND | `s3` / `local` / `memory`（测试） |
| MATERIAL_BRIEF_THRESHOLD | 材料超过该字符数才做摘要简报 |

## 接真实云厂商 Plugging a real LLM

只改三项环境变量，不改代码（协议统一为 OpenAI Chat Completion）：

```bash
LLM_MOCK=false
# 示例（模式示例，无真实 Key）：通义千问 DashScope 兼容模式
LLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1  LLM_MODEL=qwen-plus
# 或 DeepSeek: LLM_BASE_URL=https://api.deepseek.com  LLM_MODEL=deepseek-chat
# 或 OpenAI:   LLM_BASE_URL=https://api.openai.com/v1 LLM_MODEL=gpt-4o-mini
LLM_API_KEY=<你的Key，只放 .env，不要提交>
```

结构化输出策略：`response_format=json_object` → Pydantic 校验 → 校验错误回喂模型重试 ≤2 → 仍失败则该步 failed（大纲另有程序化补/裁兜底页数）。
