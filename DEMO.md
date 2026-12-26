# AI 知识库演示与验收

## 演示路径

1. 用 Compose 启动前后端、PostgreSQL 和 Redis。打开 `http://127.0.0.1:8085`，注册一个演示账号，在「模型设置」中配置支持工具调用和用量返回的 Chat 模型，以及兼容 OpenAI 格式的 Embedding 模型。 [启动与迁移](README.md#docker-运行与显式迁移)
2. 新建一个名为 `Atlas` 的知识库。将公开题集中 `atlas-cutover.md` 的 `content` 保存为 UTF-8 Markdown 后上传，等文档显示「已入库」。 [公开资料和试题](eval/part_coverage_cases.json)
3. 在问答首页选择 `Atlas`，保持联网关闭，输入「Atlas A17 的主备切换时限是多少秒？」。检查答案中的 **45 秒**，打开引用并核对来源文本和 `atlas-cutover.md` 的原文。
4. 跑八库案例时，用回放脚本的 `--seed` 导入完整公开资料，并运行题集中的 `eight_library_competition`。它同时问 Atlas A17 的切换时限和 Orion O91 的审计日志保留期，预期引用两份不同文档，结论为 **45 秒**和 **90 天**。 [回放命令](eval/README.md#首查分项覆盖回放)

## 独立审查与多跳补查

在项目根目录运行以下离线案例。模型决策和检索命中由测试指定，实际执行问答循环、原文核对、预算结算、接口处理和快照保存。

~~~powershell
uv run --project ai-service --no-sync python -m unittest discover -s ai-service/tests -p test_rag_grounded_answer.py -k KnowledgeReviewTest
~~~

以「蓝桥项目使用的预案要求多久切换？」为例。第一份文档仅说明「蓝桥采用 R17 预案」，第二份文档仅说明「R17 要求 45 秒内切换」。每轮只取一个命中。首轮审查应根据来源 1 提供的 R17 查切换时限，第二轮审查选择两份来源，第三次模型调用生成答案。同步结果与流式结果均应能从各自的快照核对。

在页面上，展开「Agent 执行轨迹」查看补查目标和选定来源。只有实际送入后续模型请求的新片段才计入新增依据。真实检索如果首查已取得两份文档，直接选证即可。判断补查是否有用，应对比首查证据、补查新增证据和最终引用，并同时记录总耗时和模型调用次数。

## 前后对照

使用基线 `a3be09f` 和实现版 `79b95dc` 对同一公开题集各做一次冷查询缓存回放。两版使用相同账号、数据卷、模型和请求参数，模型为 `qwen3.8-flash` 与 `qwen3.7-text-embedding-flash`（1024 维），关闭联网和重排，`temperature=0`。八库题显式传 `top_k=8`。基线仅增加上游 token 记录，以同一口径保存供应商实际用量。

| 场景 | 首查证据覆盖 | 最终资料覆盖 | 首查耗时 | 首查 Embedding 输入条数 | 上游 Embedding token |
|---|---|---|---|---|---|
| 单库多问 | 2/2 → 2/2 | 2/2 → 2/2 | 410 → 370 ms | 3 → 3 | 94 → 94 |
| 八库竞争 | 1/2 → 2/2 | 1/2 → 2/2 | 484 → 501 ms | 3 → 3 | 96 → 96 |
| 603 字三问 | 3/3 → 3/3 | 3/3 → 3/3 | 257 → 271 ms | 3 → 4 | 445 → 423 |
| 中英混合编号 | 1/1 → 1/1 | 1/1 → 1/1 | 241 → 242 ms | 3 → 3 | 94 → 94 |
| 资料不足 | 0/1 → 0/1 | 0/1 → 0/1 | 250 → 269 ms | 3 → 3 | 78 → 78 |

八库题从首查快照定位到第二份证据遗漏。原分配先给每库一个名额，两个分项需要的文档却都在 Atlas。改为先保留各分项向量分数最高的一条，再给尚未覆盖的库分配位置。修改版在原有 8 个候选名额和 3 条 Embedding 输入内覆盖了两份证据，结果从资料不足变成完整作答。

两轮已发布的引用均通过文档版本和分块原文核对，资料不足题在两轮均返回 `insufficient`。表中耗时为单次观测值。分项覆盖和引用核对的口径见 [评测说明](eval/README.md#首查分项覆盖回放)。

## 分阶段交付

| 阶段 | 交付内容 |
|---|---|
| 第一阶段 | 显式建库和账号隔离，上传与删库的库级互斥，登记失败时清理文件，Compose 统一入口。 |
| 第二阶段 | 保留首查的单库与跨库分项证据，限制长题查询变体，加入公开题集和同题回放。 |
| 第三阶段 | 以公开资料走通演示，整理启动与验收说明，在线评测显式要求密码。 |

## 只读工具问答设计

后端为一次问答固定账号、知识库范围和联网开关。程序执行工具并控制模型调用次数、工具次数、用量和时限。只使用知识库时，程序先对原问题发起一次检索。启用联网后，模型可以选择网页搜索和正文读取，网页工具受本次会话的授权范围约束。

最终答案使用实际送模的证据编号。程序检查引用对应的来源、正文范围和文档版本，校验通过后发布答案并保存快照。 [工具权限与执行](ai-service/internal/biz/tools.py) · [问答响应契约](ai-service/api/openapi/schemas/rag.py)

## 备份与恢复

升级前停止 `web` 和 `ai-service`，让数据库与上传文件处于同一写入边界。保持 PostgreSQL 运行，用 `pg_dump -Fc` 导出 `ai_kb` 数据库，并复制整个上传卷，包括保存模型配置解密密钥的 `.model-settings.key`。需要保留最近的问答记录时，再保存 `ai-service/data/answer-runs`。将备份和部署配置存放在受控目录。

恢复时使用版本兼容且已安装 pgvector 的新数据库，通过 `pg_restore` 导入数据库备份，再将同批文件恢复到上传卷。确认解密密钥与数据库备份配对后执行显式迁移，启动后检查 `/health/ready`、文档入库状态和引用。 [PostgreSQL 16 备份格式](https://www.postgresql.org/docs/16/backup-dump.html) · [Docker 卷的备份与恢复](https://docs.docker.com/engine/storage/volumes/#back-up-restore-or-migrate-data-volumes)

## 验收命令

在仓库根目录安装锁定的 Python 依赖后执行后端和评测测试。测试使用临时数据库、文件及确定性模型数据，可在未设置外部 API Key 和评测密码的环境中运行。

```powershell
uv sync --project ai-service --locked
uv run --project ai-service --no-sync python -m unittest discover -s ai-service/tests
uv run --project ai-service --no-sync python -m unittest discover -s eval
uv run --project ai-service --no-sync python eval/run_eval.py --help
git diff --check
```

在 `web/` 执行以下命令，检查类型并生成生产构建。

```bash
npm ci
npm run typecheck
npm run build
```

### 干净环境验证结果

在隔离 Compose 项目中从空的 PostgreSQL、Redis 和上传卷启动，完成显式迁移。四个服务均通过就绪检查。通过 `127.0.0.1:8085` 注册新账号并确认空目录，显式创建 `Atlas`，上传公开的 `atlas-cutover.md` 并确认已入库。

同一入口的 SSE 问答完整结束，答案给出 **45 秒**。保存后的答案可回看，来源 1 的文档版本和原始分块字符范围均与返回的引用一致。使用 `qwen3.8-flash` 和 1024 维 `qwen3.7-text-embedding-flash`，关闭联网和重排，`top_k=5`、`temperature=0`。

后端 92 项在无网络容器中通过，评测 32 项在无外部 API Key 和评测密码的干净源码目录中通过。前端类型检查、生产构建及相对文档链接检查通过。
