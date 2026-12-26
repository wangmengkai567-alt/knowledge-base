# AI 知识库

Python FastAPI + Vue 3 个人知识库。后端在一次有预算的运行中选择知识库检索、网页搜索和正文读取，浏览器展示过程、终态和实际使用的来源。

## 纯知识库问答的 Agentic RAG 循环

关闭联网时，同步与流式问答都先按原问题查库，再由当前账号的聊天模型独立审查原文。模型按以下步骤行动。

1. 有值得核实的缺口时，调用 `knowledge_base_search`，给出缺失事实、子查询和作为线索的已读来源编号。服务端只在本次授权的库内执行，去掉已见原文后重新审查。
2. 依据齐全或确认无法补齐时，调用 `finish_research` 选择证据，并登记仍缺的主题。服务端检查来源是否已经送给模型。重复查询或连续两次检索没有新增原文时，只允许收尾选证。
3. 单独发起一次不带工具的生成请求。只提供所选原文，逐条检查证据编号、原文位置、数值和代码。预算不足以完成审查和生成时，返回明确的预算终态。

首查足够时共调用两次聊天模型。每轮成功补查后多一次审查。默认最多四轮补查，最后保留一次审查和一次生成。页面展示每轮补查的目标、线索、实际新增送模的资料数量、选定来源和停止原因。审查和生成使用同一账号的模型，语义正确性仍需另行评测。[离线演示与验收](DEMO.md#独立审查与多跳补查)

## 问答与入库

- 知识库检索复用现有向量、BM25、RRF 和重排；保留真实分数类型，不按顺序制造相关性分数。
- 用户开启联网后才允许 Tavily Search / Extract；只外发必要公开关键词。搜索摘要与网页正文分别标记，网页保留 URL、获取时间和实际文字。
- 后端持有资料、工具调用、预算和引用映射。流式问答逐条展示通过引用格式检查的内容，完整校验后发布并保存终答。引用语义是否支持结论另由评测核对。
- 每题最多 6 次模型调用、10 次工具调用、120 秒；单次输入保守估算上限 16000，单次输出 2048，累计扣减上限 64000。保守估算与模型返回 token 分开记录。
- `completed`、`insufficient`、`tool_failed`、`model_failed`、`timeout`、`cancelled`、`budget_exhausted`、`repeated_call`、`invalid_answer` 是不同终态。资料不足允许说明缺失信息，不要求固定输出某句话。
- 解析、分块、向量索引和关键词索引分别记录状态、错误和更新时间。只有当前配置所需步骤全部完成才是 `ready`；从失败阶段重试，关键词重试不重新嵌入。
- 运行记录与实际资料保存在 `ai-service/data/answer-runs/user-*/`，本机保留七天。账号可回看自己已完成的答案和引用，不支持断线重连或重启后续跑。页面取消会传到后端请求，但不能保证供应商停止计算或计费。

## 配置

从项目根目录复制环境变量模板。Compose 读取根目录 `.env`，本机直启后端读取 `ai-service/.env`。

```powershell
if (-not (Test-Path -LiteralPath .env)) { Copy-Item ai-service/.env.example .env }
```

首次登录后，从右上角账号菜单进入「模型设置」，填写聊天、Embedding 和可选的 Rerank 配置。每个账号仅使用自己的配置。API Key 加密保存在数据库中，解密密钥保存在上传卷的 `.model-settings.key`，备份数据库时同时保留上传卷。

更换 Embedding 服务商、地址、模型或维度时，系统用原有分块重建向量，完成后启用新配置。聊天模型使用支持工具调用、流式结构化输出和实际用量返回的 OpenAI 兼容接口。Embedding 兼容 OpenAI 格式，Rerank 支持千问和智谱，页面配置的接口使用公网 HTTPS。

环境变量保留给 PostgreSQL、Redis、Tavily 等部署参数，见 [环境变量模板](ai-service/.env.example)。

`AI_SERVER__WORKERS` 必须为 **1**，关键词索引和知识库锁作用于单个后端进程。保留既有向量与上传文件，不为启用工具问答重新上传全部资料。

登录使用用户名和密码。升级时，已有账号自动获得基于邮箱前缀的用户名，重名时附加用户 ID。注册时指定唯一用户名，并填写账号邮箱。

## Docker 运行与显式迁移

用 Git 克隆项目，让 `.gitattributes` 保留固定 tokenizer 资源的原始行尾。使用 Docker Compose V2，在项目根目录执行命令。先按上文填写根目录 `.env`，包括 `POSTGRES_PASSWORD`。Compose 提供前端、FastAPI、PostgreSQL 和 Redis。前端镜像构建时执行 `npm ci` 与 `npm run build`，运行时由 Nginx 提供页面并把同源 `/api` 转发给后端。流式问答事件收到后立即转发。

宿主机通过 `web` 访问页面与 API。FastAPI、PostgreSQL 和 Redis 使用容器网络。Redis 使用 `noeviction`，达到 256 MB 内存上限时会拒绝需要增加内存的写入，保留未过期的会话和限流记录。详见 [Redis 淘汰策略](https://redis.io/docs/latest/develop/reference/eviction/)。

### 首次启动

先构建镜像并等待 PostgreSQL 和 Redis 健康：

```bash
docker compose -f deployments/docker/docker-compose.yaml --env-file .env build ai-service web
docker compose -f deployments/docker/docker-compose.yaml --env-file .env up -d --wait postgres redis
```

执行一次迁移，成功后启动后端和前端。前端等待后端就绪：

```bash
docker compose -f deployments/docker/docker-compose.yaml --env-file .env run --rm --no-deps ai-service uv run --no-sync python -m cmd.migrate
docker compose -f deployments/docker/docker-compose.yaml --env-file .env up -d --wait ai-service web
```

打开 [知识库前端](http://127.0.0.1:8085)。可在根目录 `.env` 用 `WEB_PORT` 切换宿主机端口，用 `WEB_BIND_HOST` 设置监听地址。默认是 `127.0.0.1:8085`。

### 第一次提问

1. 注册并登录，在右上角账号菜单的「模型设置」保存 Chat 和 Embedding 配置。
2. 打开「知识库」，点击「新建知识库」。进入该库后上传 Markdown、TXT 或 PDF，等待文档显示「已入库」。
3. 回到问答首页，选择刚建的库，输入文档能回答的问题。在来源面板选择对应的编号，核对引用片段，并用「打开原文分块」查看文档原文。

用公开资料复现、查看八库对照和验收命令见 [项目演示](DEMO.md)。

### 迁移已有账号的模型配置

在第一次启动新版本前，将部署时正在使用的模型配置保留在根目录 `.env`，并把 `AI_MODEL_SETTINGS_IMPORT_EMAIL` 设为需要接收配置的**已有账号**的邮箱。后端启动时只为该账号导入旧配置，保留它的现有向量，并在该账号已经有页面配置时跳过导入。登录确认页面中的配置后，可移除导入变量和旧模型凭据。首次部署的站点直接在页面配置模型。

### 日常启动与升级

完成首次迁移后，日常启动和构建使用：

```bash
docker compose -f deployments/docker/docker-compose.yaml --env-file .env up -d --build --wait ai-service web
```

数据库结构更新前先备份数据库和上传卷。构建新版镜像后停止前端和后端，等待 PostgreSQL 与 Redis 就绪，再从新版 AI 服务镜像执行迁移。迁移成功后启动服务。 [备份与恢复](DEMO.md#备份与恢复)

```bash
docker compose -f deployments/docker/docker-compose.yaml --env-file .env build ai-service web
docker compose -f deployments/docker/docker-compose.yaml --env-file .env stop web ai-service
docker compose -f deployments/docker/docker-compose.yaml --env-file .env up -d --wait postgres redis
docker compose -f deployments/docker/docker-compose.yaml --env-file .env run --rm --no-deps ai-service uv run --no-sync python -m cmd.migrate
docker compose -f deployments/docker/docker-compose.yaml --env-file .env up -d --wait ai-service web
```

迁移幂等，不覆盖已有阶段错误或把旧解析标记复制为全部就绪。启动时核实真实向量并重建关键词索引，不自动重新嵌入。上传卷为 `docker_ai-uploads`，数据库卷为 `docker_ai-postgres-data`（默认 Compose 项目名 `docker`）。不要用 `down -v` 删除已有数据。

### 验证服务

```bash
docker compose -f deployments/docker/docker-compose.yaml --env-file .env ps web ai-service postgres redis
curl -fsS http://127.0.0.1:8085/health/ready
```

`web` 的健康检查访问前端首页，后端的健康检查访问 `/health/ready`。从前端端口查询 `/health/ready` 可同时验证 API 代理与后端的数据库、Redis 就绪状态。可在后端容器日志中确认关键词索引重建，并逐文档核对入库状态。容器网络内可访问后端的 `/health/live` 和 `/metrics`。

## 本机后端与前端

Python 环境和依赖统一由 uv 管理。本机直启后端时，复制 `ai-service/.env.example` 到 `ai-service/.env`，配置本机可访问的数据库、Redis 和上传目录。后端默认监听 `8084`，接口文档在本机直启后端时访问。 [本机后端接口文档](http://127.0.0.1:8084/docs)

```bash
cd ai-service
uv sync --locked --extra dev
uv run --no-sync --env-file .env python -m cmd.migrate
uv run --no-sync python -m cmd.main
```

另一个终端：

```bash
cd web
npm ci
npm run dev
```

Vite 默认把 `/api` 和 `/health/ready` 转发到本机 `127.0.0.1:8084`，可用 `VITE_API_TARGET` 修改。前端构建执行 `npm run build`，包含 Vue/TypeScript 检查。 [开发前端](http://localhost:5173) · [代理就绪检查](http://localhost:5173/health/ready) · [前端说明](web/README.md)

## API 约定

成功返回资源 JSON；HTTP 错误返回 `{code, reason, message}`，问答运行失败则由响应内 `status`、`stop_reason`、`error_code` 表达。鉴权使用 `Authorization: Bearer <access_token>`。

| 方法 | 路径 | 用途 |
|---|---|---|
| POST | `/api/v1/users/register`、`/api/v1/users/login` | 注册、用用户名登录 |
| GET/POST | `/api/v1/knowledge/bases` | 列表、创建知识库 |
| GET/PATCH/DELETE | `/api/v1/knowledge/bases/{id}` | 知识库详情、更新、删除 |
| POST/GET | `/api/v1/knowledge/bases/{kb_id}/documents` | 上传、文档列表 |
| GET/DELETE | `/api/v1/knowledge/bases/{kb_id}/documents/{doc_id}` | 文档详情、删除 |
| POST | `/api/v1/knowledge/bases/{kb_id}/documents/{doc_id}/parse` | 重新解析；已解析资料使用 `force=true` |
| POST | `/api/v1/knowledge/bases/{kb_id}/documents/{doc_id}/retry` | `{}` 从失败步骤继续，或指定 `stage: parse/chunk/vector/keyword` |
| GET | `/api/v1/knowledge/bases/{kb_id}/documents/{doc_id}/chunks` | 当前分块 |
| POST | `/api/v1/knowledge/bases/{kb_id}/retrieve` | 独立检索，不是问答必经请求 |
| POST | `/api/v1/knowledge/bases/{kb_id}/rag/query` | 同步问答 |
| POST | `/api/v1/knowledge/bases/{kb_id}/rag/query/stream` | SSE 过程和最终结果，同一次执行 |
| GET | `/api/v1/rag/runs/{run_id}` | 回看当前账号已完成且尚未过期的问答 |

问答请求示例：

```json
{"query":"Docker 镜像和容器有什么区别？","knowledge_base_ids":[3],"top_k":8,"allow_web":false}
```

`user_urls` 可提供最多三个公开网址，要求开启联网。请求不接受旧的 `chunk_ids`。SSE/同步响应协议版本为 6，工具契约版本为 3，答案契约版本为 4；SSE 依次发送 `type=event` 过程、`type=result` 结果和 `[DONE]`；回答不是逐字流式输出。每条结论使用 `text/evidence_ids/code_evidence_id`，可引用一个或多个互补证据；程序绑定原文和引用，不按来源数量拒绝。标签按实际来源类型显示“知识库”“网页正文”“搜索摘要”，混合类型显示“多来源资料”，含摘要时明确标注；标签不表示共识。来源包含实际送模 `content`，知识库有分块位置、片段范围和文档版本时间，网页有 URL 与抓取时间。

## 项目记录

- [分阶段交付记录](DEMO.md#分阶段交付)
- [评测说明](eval/README.md)
- [术语表](GLOSSARY.md)
- [只读工具问答设计](DEMO.md#只读工具问答设计)

提交和推送由用户决定。

### 已知局限

- 前端退出只清除浏览器登录状态，服务端已签发的令牌仍按原有效期生效。
- BM25 索引与库级锁作用于单个后端进程，Compose 的后端使用一个 worker。
- Uvicorn 未配置信任容器内的 Nginx 转发地址时，未登录请求可能按 Nginx 的 IP 共用限流桶。已登录请求按账号限流。

### 问答 Token 预算

使用随部署提供的固定 Qwen tokenizer；完整请求按模型模板、工具定义或答案 Schema 计数后，加 10% 与 256 token 的显式余量，标记为 `model_tokenizer_estimate`。实际结算仅采用供应商 usage。单次输入 16000、输出 2048、整次累计 64000；模型/工具次数与 120 秒时限保持。

`token_budget` 配置集中管理额度：工具完整 content 3000 token、完整消息 12000 字节；摘要 512 token、网页窗口 2000 token、定位预览 64 token。`web_read.max_tokens` 控制网页窗口，`start/end` 和 `total_chars` 始终为原文字符坐标，下一页使用实际返回的 `end`。原网页接收与缓存字节上限保持。

旧 `AI_WEB_READER__PAGE_CHARS`、`AI_TAVILY__SUMMARY_CHARS`、`TAVILY_SUMMARY_CHARS` 必须迁移到 `AI_TOKEN_BUDGET__PAGE_TOKENS/SUMMARY_TOKENS`，不得机械换算旧字符数。聊天模型为 `qwen3.8-flash` 时校验固定资源。其他 OpenAI 兼容模型采用完整请求的 UTF-8 字节数做保守估算；问答的实际结算仍使用服务商返回的用量。资源与许可位于 `ai-service/resources/qwen38-flash/`；重新构建镜像会一并打包。

运行与快照保存计数资源、投影版本、余量以及逐次请求估算明细。旧快照保留原计量标识；评测按计量方法与资源版本分组，不混加新旧输入估算。
