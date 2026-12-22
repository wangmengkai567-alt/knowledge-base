# AI 知识库 · 前端

Vue 3 + TypeScript + Vite。[Compose 启动与迁移说明](../README.md#docker-运行与显式迁移)提供前端镜像的启动步骤，默认前端地址为 `http://127.0.0.1:8085`。

## 快速开始

本地开发时，先直启后端，再启动 Vite。 [本机后端与前端](../README.md#本机后端与前端)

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
| `VITE_API_TARGET` | Vite 开发代理的本机后端地址 | `http://127.0.0.1:8084` |
| `VITE_USE_MOCK` | `true` 时用本地假数据 | `false` |

浏览器通过同源 `/api/...` 访问后端。Vite 将 API 请求和 `/health/ready` 转发到同一个代理目标。Compose 镜像使用真实 API，Nginx 将两者转发到容器网络中的 `ai-service:8084`。

## 与后端的约定

- 成功：直接返回资源 JSON（如文档对象、检索 `results`），**没有** `{ code, data }` 信封。
- 失败：`{ code, reason, message }`；Axios 拦截器按 `code` 或 HTTP 状态提示。
- 鉴权：`Authorization: Bearer <access_token>`。
- 流式 RAG：`POST /api/v1/knowledge/bases/{id}/rag/query/stream`，用 `fetch` 解析 SSE（不能用 EventSource）。响应/SSE 版本 6、工具契约 3、答案契约 4，实时展示过程事件和通过引用检查的 `answer_chunk`。使用 `result` 替换临时条目并展示终态。取消、断流或最终校验失败时清除临时条目。使用 status、stop_reason、error_code 区分资料不足、失败、超时、预算用尽和取消。用户开启联网后才允许网页工具。结论可引用多个互补片段，引用及原文由程序绑定；单一来源类型显示“知识库 / 网页正文 / 搜索摘要”，混合类型显示“多来源资料”，涉及摘要时标注“含搜索摘要”，不根据数量声称共识。

知识库目录接口包括以下路径。

- `GET/POST /api/v1/knowledge/bases`
- `GET/PATCH/DELETE /api/v1/knowledge/bases/{id}`

完整列表见仓库的 API 约定。本机直启后端时可打开 FastAPI 的接口文档。 [API 约定](../README.md#api-约定) · [本机后端接口文档](http://127.0.0.1:8084/docs)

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
