# AI 知识库 · 前端

Vue 3 + TypeScript + Vite。[Compose 启动与迁移说明](../README.md#docker-运行与显式迁移)提供前端镜像的启动步骤，默认前端地址为 `http://127.0.0.1:8085`。

## 快速开始

本地开发时，先启动 [ai-service](../README.md)。

```bash
npm ci
npm run dev
```

访问 `http://localhost:5173`，注册后登录。

`VITE_USE_MOCK=true` 时使用本地假数据，不启动后端也可看页面；字段与真实 API 不完全一致。

```bash
npm run build
npm run typecheck
```

## 环境变量

| 变量 | 说明 | 仓库当前默认 |
|------|------|----------------|
| `VITE_API_BASE_URL` | 前端请求前缀 | `/api` |
| `VITE_API_TARGET` | Vite 代理目标 | `http://localhost:8084` |
| `VITE_USE_MOCK` | `true` 时用本地假数据 | `false` |

开发模式下，Vite 将 `/api/...` 转发到 `VITE_API_TARGET`。Compose 镜像在构建时固定使用真实 API，Nginx 将同源 `/api/...` 转发到容器网络中的 `ai-service:8084`。

## 与后端的约定

- 成功：直接返回资源 JSON（如文档对象、检索 `results`），**没有** `{ code, data }` 信封。
- 失败：`{ code, reason, message }`；Axios 拦截器按 `code` 或 HTTP 状态提示。
- 鉴权：`Authorization: Bearer <access_token>`。
- 流式 RAG：`POST /api/v1/knowledge/bases/{id}/rag/query/stream`，用 `fetch` 解析 SSE（不能用 EventSource）。响应/SSE 版本 6、工具契约 3、答案契约 4，实时展示过程事件，引用检查后一次发布最终回答；使用 status、stop_reason、error_code 区分资料不足、失败、超时、预算用尽和取消。用户开启联网后才允许网页工具。结论可引用多个互补片段，引用及原文由程序绑定；单一来源类型显示“知识库 / 网页正文 / 搜索摘要”，混合类型显示“多来源资料”，涉及摘要时标注“含搜索摘要”，不根据数量声称共识。

不要使用已废弃路径 `GET /api/v1/kbs`。知识库是：

- `GET/POST /api/v1/knowledge/bases`
- `GET/PATCH/DELETE /api/v1/knowledge/bases/{id}`

完整表见仓库根目录 [README.md](../README.md) 的 API 概览，或运行中的 `http://localhost:8084/docs`。

## 页面

| 路由 | 说明 |
|------|------|
| `/login` | 登录 / 去注册 |
| `/home` | 提问入口 |
| `/search` | 问答和参考资料。已完成的回答可用 `runId` 重新打开 |
| `/knowledge` | 知识库卡片；删除会级联后端文档 |
| `/knowledge/:kbId/documents` | 上传（pdf/md/txt，含进度）、列表、重解析/失败阶段重试、轮询状态 |
| `/knowledge/:kbId/documents/:docId` | 预览与分块 |
| `/history` | 当前账号的本地历史，可回看七天内已完成的答案或编辑后重新提问 |
| `/favorites` | 收藏（浏览器本地） |

问答模型、嵌入模型和分块参数由[服务端配置](../README.md#配置)管理。

上传不支持 Word（.docx）。

## 目录

```
web/
├── vite.config.ts          # /api 代理到 VITE_API_TARGET
├── index.html
├── public/
└── src/
    ├── api/                # request.ts、auth / knowledge / document / search / chat
    ├── views/              # Login、SearchHome、SearchResults、KnowledgeBase、Document…
    ├── components/
    │   ├── Search/
    │   ├── Knowledge/
    │   └── Common/
    ├── layout/             # AppLayout / Header / Sidebar
    ├── stores/             # user / knowledge / history / favorites / ui / settings
    ├── router/
    ├── hooks/
    ├── types/
    ├── utils/
    └── style/
```
