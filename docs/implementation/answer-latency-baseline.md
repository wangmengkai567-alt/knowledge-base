# 问答延迟阶段一基准

浏览器计时从提交问题开始，覆盖首页跳转、请求、流式事件传输和 Vue 更新答案 DOM。浏览器的 Performance 面板与 `performance.getEntriesByName('rag-answer-rendered')` 可读取计时。详情包含运行编号、终态、知识库数量、服务端耗时和分段耗时，方便与问答运行对应。

服务端把分段数据写入 `run_finished.data.latency`。同步响应、流式事件和保存的运行记录使用同一份数据。每个阶段记录毫秒和调用次数，多个知识库在同一阶段并行时按区间并集计时。嵌入可与数据库读取并行，召回和工具阶段也包含子阶段，因此各阶段耗时不能相加作为总耗时。

| 阶段 | 计时范围 |
| --- | --- |
| `initial_model`、`exploration_model` | 首次模型请求和后续取证模型请求 |
| `database` | 知识库授权、检索时的文档和分块查询、PostgreSQL 向量查询 |
| `embedding`、`embedding_provider` | 含缓存检查的文本向量化，以及实际向量化供应商调用 |
| `recall`、`rerank` | 各库多路召回和候选重排 |
| `tool_execution` | 各工具动作的执行时间 |
| `final_model`、`citation_check` | 最终模型请求、来源复核和答案引用验证 |

## 实测结果

2026-11-28，在独立 PostgreSQL 和 Redis 环境中，通过 Chrome 向生产构建提交问题。对话模型为 `qwen3.8-flash`，向量模型为 `qwen3.7-text-embedding-flash`，重排模型为 `qwen3.7-text-rerank`。混合检索与重排开启，联网关闭。

| 浏览器计时 | 样本 | P50 | P95 | 超时率 |
| --- | ---: | ---: | ---: | ---: |
| 全部 | 8 | 18.12 秒 | 29.98 秒 | 0/8 |
| 冷缓存 | 4 | 18.12 秒 | 29.98 秒 | 0/4 |
| 重复请求 | 4 | 15.29 秒 | 24.65 秒 | 0/4 |

四次可答运行完成，四次资料不足运行均以 `insufficient` 结束。服务端整体 P50 为 17.13 秒，P95 为 28.45 秒。[分段数据与逐次样本](evidence/answer-latency-baseline.json) 可作为后续阶段的对照。

六库可答题冷缓存用了 29.98 秒，其中工具执行占 18.14 秒，两轮检索合计发起 12 次重排，重排区间并集为 14.80 秒。重复请求没有发出向量化供应商请求，端到端仍用了 24.65 秒，重排区间占 13.25 秒。整组样本里，数据库阶段 P95 为 14.66 秒，最终生成 P95 为 2.80 秒。数据库、召回和重排区间存在重叠，应结合逐次记录评估节省时间。

## 复现

1. 在独立环境中按 [固定题集](../../eval/latency_cases.json) 创建六个知识库，每库上传指定 Markdown，等待入库就绪。采用现有混合检索和重排配置，关闭联网。每题使用其指定的知识库范围。
2. 依次从首页提交四个场景。每题从空的查询向量缓存开始，先测首次提交，再用同一套后端进程重复提交。首次标记为 `cold`，重复标记为 `warm`。通过重启独立后端可获得空缓存。模型可能改写查询，实际是否再次访问向量化供应商以 `embedding_provider` 为准。
3. 每次终态后从浏览器控制台取最后一条计时记录。为样本填写场景编号、缓存组和必答词检查结果。全程每次只提交一个请求。

```js
const entry = performance.getEntriesByName('rag-answer-rendered').at(-1)
const terms = ['45'] // 按题集填写本题 expected_terms
const answer = document.querySelector('.rag-answer')?.textContent || ''
copy({
  case_id: 'single_answer', // 按题集填写
  cache: 'cold', // 首次 cold，重复 warm
  duration_ms: entry.duration,
  expected_terms_present: terms.every(term => answer.includes(term)),
  ...entry.detail,
})
```

将样本整理为一个 JSON 数组后，从仓库根目录汇总。脚本只保留报告需要的字段。

```bash
uv run --project ai-service --no-sync python eval/summarize_latency.py samples.json --out answer-latency-report.json
```

P50 和 P95 使用最近秩法，超时率的分母是全部已记录尝试，连接错误单列。各分段分位数只统计实际进入该阶段的运行。用于本次基准的六份文档均为短合成资料，分位数只代表这组样本。
