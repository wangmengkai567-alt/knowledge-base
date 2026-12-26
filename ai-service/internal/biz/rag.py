"""有预算的后端问答循环；同步和 SSE 使用同一次执行结果。"""

from __future__ import annotations

import asyncio
import json
from dataclasses import asdict, dataclass, replace
from time import monotonic
from typing import TYPE_CHECKING

import structlog

from internal.biz.answer_rendering import AnswerEvidenceError, render_answer
from internal.biz.answer_run import AnswerRun, RunEvent, RunLimits
from internal.biz.answer_stream import AnswerClaimStream, active_answer_delta
from internal.biz.constants import RAG_QUERY_CHAR_LIMIT
from internal.biz.entity import ChatResult
from internal.biz.evidence import EvidenceBindingError, bind_catalog
from internal.biz.materials import (
    AnswerSource,
    WebSource,
    evidence_coverage,
    pack_sources,
)
from internal.biz.query_plan import question_parts
from internal.biz.run_timing import active_run_timing, measure_latency
from internal.biz.tool_types import (
    ANSWER_CONTRACT_VERSION,
    AnswerPayload,
    ToolError,
    ToolFailure,
    ToolResult,
)
from internal.biz.tools import ToolScope, plan_initial_knowledge_search
from internal.biz.web_sources import unseen_web_ranges
from pkg.errors.base import APIError
from pkg.errors.diagnostics import unexpected_error_details

if TYPE_CHECKING:
    from collections.abc import Callable

    from internal.biz.entity import RetrievalResult
    from internal.biz.evidence import EvidenceFragment
    from internal.biz.token_budget import InputBudget
    from internal.biz.tool_model import ToolModel
    from internal.biz.tool_types import ToolCall
    from internal.biz.tools import ToolSession
    from internal.prompt.manager import PromptManager

logger = structlog.get_logger()
# 停止取证后提供给模型的原因说明；_final_control 将其写入 system 消息，实际停止由程序判断。
_STOP_DETAILS = {
    "model_call_limit": "必须为最终回答保留最后一次模型调用，不能继续取证。",
    "tool_call_limit": "工具调用次数已达到上限，不能继续取证。",
    "input_budget": "完整模型请求的输入空间不足，不能继续取证；不代表工具调用次数已用完。",
    "token_budget": "本次剩余总额度不足以同时支付继续取证和最终回答。",
    "no_new_evidence": "补查没有找到可加入回答的新正文、目录或定位信息。",
    "repeated_call": "检测到重复工具动作，本次停止继续取证。",
    "evidence_complete": "已显式选定足以回答的证据。",
    "evidence_insufficient": "已显式确认所查资料不足以完整回答。",
    "web_read_failed": "某个网页正文读取失败；只能依据已成功取得的资料回答，缺少必要依据时说明无法核实，不得声称读过失败网页或证明其内容不存在。",
}
# 发给模型的关键词匹配提示的固定开头；资料变化时，也用它定位并更新对应的 system 消息。
_COVERAGE_PREFIX = (
    "本次问题与资料的关键词匹配情况"
    "（匹配到关键词不代表资料足以回答问题）："
)
# 最终仍资料不足时，用这些原因区分“预算限制导致停止”和“正常取证后资料不足”。
_BUDGET_STOPS = frozenset({"model_call_limit", "tool_call_limit", "input_budget", "token_budget"})
# 网页读取发生这些错误时保留失败记录，允许在剩余预算内使用其他来源，并在最终答案附上提示。
_WEB_READ_FAILURES = frozenset({
    "TOOL_TIMEOUT", "TOOL_INVALID_RESPONSE", "TOOL_DEPENDENCY_FAILED", "WEB_CONTENT_EMPTY",
    "WEB_UNSUPPORTED_CONTENT", "WEB_REDIRECT_FAILED", "TOOL_RESPONSE_TOO_LARGE",
})


def _coverage_control(query: str, sources: list[AnswerSource | WebSource]) -> dict:
    """根据问题和已送模资料生成覆盖情况提示，提醒模型继续核实尚未覆盖的主题。"""
    return {"role": "system", "content": _COVERAGE_PREFIX + json.dumps(
        evidence_coverage(query, sources), ensure_ascii=False, separators=(",", ":"),
    ) + "逐项核对正文是否足够，缺什么查什么；候选命中不等于已回答。比较题逐份文档取证，资料足够立即 finish_research。"}


def _final_control(reason: str) -> dict:
    """根据真实取证停止原因生成收尾提示，要求模型停止调用工具并输出最终答案 JSON。"""
    return {
        "role": "system",
        "content": "现在只发布最终答案，不再调用工具。依据已有资料作答；资料不足时说明缺失信息。"
        "严格使用规定的 JSON 格式。程序记录的取证停止原因是 " + reason + "：" + _STOP_DETAILS[reason]
        + " 如需解释停止原因，只能使用该事实，不得改称其他上限，也不能据此声称原始资料不存在。",
    }



@dataclass(frozen=True)
class RequestBudgetPlan:
    """记录取证与最终回答的输入估算、输出额度和剩余额度，供调用前检查是否允许继续。"""

    exploration_input: int
    final_input: int
    output_tokens: int
    input_ceiling: int
    remaining_tokens: int

    @property
    def final_reservation(self) -> int:
        """生成最终答案所需的预留额度：最终输入估算加最大输出额度。"""
        return self.final_input + self.output_tokens

    def stop_reason(self, *, final: bool) -> str:
        """检查预算是否足够，返回 input_budget/token_budget；空字符串表示允许继续。

        final=False 时同时计入下一轮取证和最终回答，final=True 时只检查最终回答。
        """
        inputs = (self.final_input,) if final else (self.exploration_input, self.final_input)
        if max(inputs) > self.input_ceiling:
            return "input_budget"
        required = self.final_reservation
        if not final:
            required += self.exploration_input + self.output_tokens
        return "token_budget" if required > self.remaining_tokens else ""


def retrieval_results(run: AnswerRun) -> list[RetrievalResult]:
    """从本次已送模的知识库资料中提取检索命中，按 chunk_id 去重供响应列表展示。"""
    hits = {}
    for source in run.sources:
        if isinstance(source, AnswerSource):
            for hit in source.retrieval_hits:
                hits.setdefault(hit.chunk_id, hit)
    return list(hits.values())


class RAGBiz:
    """问答编排入口：固定权限、循环取证、预留收尾预算，最后校验并发布答案。"""

    def __init__(
        self,
        model: ToolModel,
        prompt_manager: PromptManager,
        budget: InputBudget,
        default_rag_template: str = "rag",
        limits: RunLimits | None = None,
    ) -> None:
        """配置问答模型、提示模板、输入预算和整次运行限制。"""
        self._model = model
        self._prompts = prompt_manager
        self._budget = budget
        self._template = default_rag_template
        self._limits = limits if limits is not None else RunLimits(total_tokens=budget.limits.total_tokens)
        if self._limits.total_tokens > budget.limits.total_tokens:
            raise ValueError("运行累计上限不能超过 Token 预算配置")

    async def query(
        self,
        query: str,
        knowledge_base_ids: list[int],
        top_k: int = 5,
        temperature: float | None = None,
        max_tokens: int | None = None,
        *,
        user_id: int,
        allow_web: bool = False,
        rerank: bool | None = None,
        user_urls: tuple[str, ...] = (),
        cancelled: asyncio.Event | None = None,
        on_event: Callable[[AnswerRun, RunEvent], None] | None = None,
        on_answer_chunk: Callable[[AnswerRun, str], None] | None = None,
    ) -> AnswerRun:
        """执行一次完整问答，返回包含答案、来源、用量、事件和终态的 AnswerRun。

        query 是问题，knowledge_base_ids 固定可检索范围，user_id 用于核对知识库所有权。
        allow_web 控制联网权限；user_urls 仅能在允许联网时登记为本次可读取的网页。
        纯知识库问答统一从程序首查开始，每轮取证后由模型独立审查。
        cancelled 用于外部取消，on_event 接收执行进度。已处理的错误记录在返回的终态中，
        任务自身被取消时仍向上传播取消异常，交由应用服务完成清理与快照保存。
        """
        # 建立本次问答的状态记录：答案、来源、用量和事件都汇总到 run。
        # 知识库 ID 去重并保留原顺序；ToolScope 固定本次允许访问的用户、知识库和联网范围。
        run = AnswerRun(
            ToolScope(user_id, tuple(dict.fromkeys(knowledge_base_ids)), allow_web),
            self._limits,
            self._budget.measurement,
            counting=self._budget.metadata,
            token_limits=asdict(self._budget.limits),
            model=self._budget.model,
            rerank=rerank,
            on_event=on_event,
        )
        # emit 会保存事件并调用 on_event，让流式接口可以立即展示“开始运行”。
        run.emit(
            "run_started",
            knowledge_base_ids=list(run.scope.knowledge_base_ids),
            allow_web=allow_web,
            rerank=rerank,
            initial_knowledge_search=not allow_web,
            counting=run.counting,
        )
        # 未指定最大输出量时使用配置上限；下方校验请求值不能超过这个上限。
        output_tokens = max_tokens if max_tokens is not None else self._budget.output_limit
        # 主流程负责准备会话与提示消息，具体的取证、生成和发布交给 _loop。
        # 下方 except 把流程抛出的错误转换为问答终态；finish 的三个参数依次为
        # 状态类别、具体停止原因、错误码。已经结束的 run 不会被重复 finish 覆盖。
        timing_token = active_run_timing.set(run.timing)
        try:
            if not 1 <= output_tokens <= self._budget.output_limit or not 1 <= top_k <= 10:
                raise ToolError("INVALID_RUN_ARGUMENTS", "回答或检索数量预算无效")
            # 校验知识库所有权和用户网址，建立本次工具会话。
            # 模型与工具共享取消信号和整次问答的截止时间，后续调用不会重新获得完整时限。
            session = await self._model.executor.create_session(
                user_id,
                knowledge_base_ids,
                allow_web,
                user_urls,
                cancelled=cancelled,
                deadline=run.started + run.limits.timeout,
            )
            # 保存检索数量上限和原问题，供工具执行、相关片段选择及覆盖情况提示使用。
            session.search_top_k = top_k
            session.rerank = rerank
            session.question = query
            # 这里只按问题里的分句列出待查主题，没有调用模型来判断资料是否足够。
            run.emit("evidence_needs_planned", questions=question_parts(query),
                     knowledge_base_ids=list(run.scope.knowledge_base_ids),
                     method="explicit_question_clauses")
            # 共享会话的目录与快照容器，后续工具新增网页或缓存正文时，run 也能记录到。
            run.web_directory, run.web_pages = session.web.entries, session.web.pages
            if run.web_directory:
                run.emit("web_directory_updated", directory=[asdict(entry) for entry in run.web_directory])
            if allow_web:
                messages = self._prompts.get_template(self._template).build_messages(
                    {"query": query, "context": "资料仅来自后续工具结果。"}
                )
                messages.append(_coverage_control(query, []))
                initial_search = None
            else:
                if not query.strip() or len(query) > RAG_QUERY_CHAR_LIMIT:
                    raise ToolError("INVALID_RUN_ARGUMENTS", "知识库问题为空或过长")
                messages = [{"role": "user", "content": query}]
                initial_search = plan_initial_knowledge_search(query, top_k)
            await self._loop(run, session, messages, output_tokens, temperature, initial_search, on_answer_chunk)
        except asyncio.CancelledError:
            # 用户取消或外层任务取消都先记为 cancelled，保留已经发生的用量和事件。
            run.finish("cancelled", "user_cancelled")
            # task.cancel() 会使 cancelling() 大于 0：继续抛出，让上层感知任务取消并清理。
            # 若只是检测到 cancelled 事件后主动抛出此异常，则返回带取消状态的 run。
            if asyncio.current_task().cancelling():
                raise
        except EvidenceBindingError as exc:
            # 最终证据目录与登记原文、来源范围或位置不一致，不能安全地绑定引用。
            # 将其归为资料处理失败并停止，不继续生成或发布基于这些证据的答案。
            run.finish("tool_failed", str(exc), "EVIDENCE_BINDING_INVALID")
        except ToolError as exc:
            # 工具会话校验或执行抛出的受控错误：超时单独标记 timeout，
            # 参数无效、越权等其他错误标记 tool_failed，并保留原始错误码供定位。
            run.finish(
                "timeout" if exc.code == "TOOL_TIMEOUT" else "tool_failed",
                "execution_timeout" if exc.code == "TOOL_TIMEOUT" else "tool_error",
                exc.code,
            )
        except APIError as exc:
            # APIError 是内部统一业务异常，也用于模型和资料处理；这里按 reason 分类，
            # 转换为问答结果中的状态，而不是在此直接构造 HTTP 错误响应。
            if exc.reason.startswith("SOURCE_"):
                # 文档版本、分块、原文范围等来源校验失败，属于资料处理问题。
                run.finish("tool_failed", exc.reason.lower(), exc.reason)
            elif exc.reason == "LLM_USAGE_UNKNOWN":
                # 模型没有返回完整实际用量，无法继续可靠扣减预算；标记未知并停止，
                # 不把未知消耗当成零，也不用本地估算冒充供应商实际用量。
                run.finish("usage_unknown", "usage_unknown", exc.reason)
            elif exc.reason in ("INPUT_BUDGET_EXCEEDED", "MATERIAL_BUDGET_EXCEEDED", "OUTPUT_BUDGET_EXCEEDED"):
                # 请求或资料无法放入输入预算，或要求的输出量超限，统一标记 budget_exhausted。
                # 用停止原因进一步区分输出超限与输入空间不足，避免混成模型故障。
                reason = "output_limit" if exc.reason == "OUTPUT_BUDGET_EXCEEDED" else "input_budget"
                run.finish("budget_exhausted", reason, exc.reason)
            else:
                # 其余统一业务异常在这里按模型调用失败处理；reason 以 TIMEOUT 结尾时，
                # 单独记录模型超时，其他情况记录 model_failed，并保留原始业务错误码。
                run.finish(
                    "timeout" if exc.reason.endswith("TIMEOUT") else "model_failed",
                    "model_timeout" if exc.reason.endswith("TIMEOUT") else "model_error",
                    exc.reason,
                )
        except Exception as exc:
            # 未被上面识别的异常视为内部错误，不能当作“资料不足”正常返回。
            # 日志只记录异常类型与代码位置；对外使用统一错误码，避免泄露内部异常内容。
            logger.error("answer_run_unexpected_error", run_id=run.run_id, **unexpected_error_details(exc))
            run.finish("internal_error", "internal_error", "RUN_INTERNAL_ERROR")
        finally:
            active_run_timing.reset(timing_token)
            # 正常结束、失败和取消都会执行这里，统一记录最终状态及已发生用量。
            # finally 只负责日志；取消后的清理和运行快照保存由上层 RAGService 负责。
            logger.info(
                "answer_run_finished",
                run_id=run.run_id,
                status=run.status,
                stop_reason=run.stop_reason,
                model_calls=run.usage.model_calls,
                tool_calls=run.usage.tool_calls,
                prompt_tokens=run.usage.prompt_tokens,
                completion_tokens=run.usage.completion_tokens,
                settled_tokens=run.usage.settled_tokens,
                actual_total_tokens=run.usage.actual_total_tokens,
            )
        # 返回统一结果，由调用方读取 status 区分成功、失败或取消；返回本身不表示问答成功。
        return run

    @staticmethod
    def _check_active(run: AnswerRun, session: ToolSession) -> None:
        """检查本次会话是否被取消或超过总时限；任一条件满足即抛异常，中断后续操作。"""
        if session.cancelled.is_set():
            raise asyncio.CancelledError
        if monotonic() >= session.deadline:
            raise ToolError("TOOL_TIMEOUT", "本次执行时限已到")

    def _budget_plan(
        self, messages: list[dict], session: ToolSession, run: AnswerRun, output_tokens: int,
    ) -> RequestBudgetPlan:
        """根据当前请求上下文，构建下一轮取证和最终回答的预算计划。

        分别估算两种请求的完整输入规模，并计算单次输入上限及剩余总额度。
        输入按固定模型 tokenizer 与显式请求余量估算，实际用量另行结算。
        本方法只返回计算结果，不发起模型请求，也不修改 run 中的用量或预留记录。
        """
        stop_reason = run.exploration_stop_reason
        return RequestBudgetPlan(
            # 取证请求的输入估算，包含提示消息、历史资料和可用工具定义。
            0 if stop_reason else self._model.estimate(messages, session),
            # 逐条计量允许的收尾原因，按最大 token 估算预留最终请求；最终请求不携带工具定义，但包含答案 Schema。
            # finished=True 只设置在会话副本上，不改变原会话的取证状态。
            (self._model.estimate([*messages, _final_control(stop_reason)],
                                  replace(session, finished=True), final=True)
             if stop_reason else self._model.estimate_final_reserve(
                 messages, replace(session, finished=True), [_final_control(reason) for reason in _STOP_DETAILS],
             )),
            output_tokens,
            # 结合配置输入限额和模型总上下文容量，计算本次允许的输入上限。
            self._budget.input_ceiling(output_tokens),
            # 总额度减去已结算的实际用量，作为后续预算判断的剩余额度。
            run.limits.total_tokens - run.usage.settled_tokens,
        )

    async def _loop(
        self,
        run: AnswerRun,
        session: ToolSession,
        messages: list[dict],
        output_tokens: int,
        temperature: float | None,
        initial_search: ToolCall | None,
        on_answer_chunk: Callable[[AnswerRun, str], None] | None,
    ) -> None:
        """驱动模型决策与工具执行，直到完成取证、发布答案或遇到运行限制。

        每轮先检查取消、时限和预算，再请求工具动作或最终回答；工具资料经去重和裁剪后，
        在下一次实际送模时登记。函数通过修改 run 和 session 保存进度，不返回答案字符串。
        """
        seen_calls: set[str] = set()  # 已执行动作的规范化参数键，用于拒绝重复工具动作。
        seen_ids: set[str] = set()    # 模型已使用的调用编号，防止同一编号绑定多份结果。
        seen_matches: set[tuple[str, int, int]] = set()  # 已返回的网页定位范围，用于判断是否获得新信息。
        # 工具取得的资料先暂存；只有随下一次模型请求发出时才加入 run.sources。
        pending_sources: list[AnswerSource | WebSource] = []
        no_progress = 0        # 连续没有新增正文、目录或定位结果的工具动作数。
        web_attempted = False  # 开启联网时，允许先尝试网页工具，再因连续空结果停止取证。
        knowledge_only = not session.scope.allow_web
        if knowledge_only and run.limits.tool_calls < 2:
            # 至少要能同时执行程序首查和模型选证。
            run.finish("budget_exhausted", "tool_call_limit")
            return
        while run.status == "running":
            self._check_active(run, session)
            usage, limits = run.usage, run.limits
            if knowledge_only and not session.review_limit and not run.exploration_stop_reason:
                # 最后一次审查只能选证，为它和独立生成保留两次模型调用。
                if usage.model_calls >= limits.model_calls - 2 and initial_search is None:
                    session.review_limit = "model_call_limit"
                elif usage.tool_calls >= limits.tool_calls - 1:
                    session.review_limit = "tool_call_limit"
            plan = self._budget_plan(messages, session, run, output_tokens)
            if not run.exploration_stop_reason:
                if usage.model_calls >= limits.model_calls - 1:
                    run.stop_exploration("model_call_limit")
                elif usage.tool_calls >= limits.tool_calls:
                    run.stop_exploration("tool_call_limit")
                elif reason := plan.stop_reason(final=False):
                    run.stop_exploration(reason)
            final = bool(run.exploration_stop_reason)
            if final:
                # 无论由 finish_research 还是程序限制结束取证，最终生成前都关闭工具会话。
                session.finished = True
                if not usage.tool_calls:
                    run.finish("budget_exhausted", run.exploration_stop_reason)
                    return
                if knowledge_only:
                    # 独立审查和选证不可跳过。finish_research 的结果已按最终预算装好。
                    if run.evidence_selection is None:
                        run.finish("budget_exhausted", run.exploration_stop_reason)
                        return
                else:
                    _, reason = self._fit_results(
                        [], run, messages, len(messages), session, output_tokens,
                        pending_sources=pending_sources,
                    )
                    if reason:
                        run.finish("budget_exhausted", reason)
                        return
                    pending_ids = {source.citation_id for source in pending_sources}
                    pending_sources = [source for source in session.active_sources
                                       if source.citation_id in pending_ids]
                    plan = self._budget_plan(messages, session, run, output_tokens)
            remaining = plan.remaining_tokens
            reserve = plan.final_reservation
            usage.final_reserved_tokens = reserve
            run.emit("budget_planned", settled_tokens=usage.settled_tokens,
                     remaining_tokens=remaining, final_reservation=reserve,
                     available_for_exploration=remaining - usage.reserved_tokens - reserve,
                     input_measurement=run.input_measurement)
            if initial_search is not None and not final:
                tool_calls = [initial_search]
                assistant = {"role": "assistant", "tool_calls": [initial_search.to_dict()]}
                initial_search = None
                origin = "program"
            else:
                result = await self._request_model_action(
                    run, session, messages, plan, temperature, pending_sources, on_answer_chunk,
                )
                if result is None:
                    return
                pending_sources = []
                self._check_active(run, session)
                if run.status != "running":
                    return
                if final:
                    if result.tool_calls:
                        run.finish("model_failed", "unexpected_tool_call", "INVALID_TOOL_RESPONSE")
                    else:
                        run.final_response = result.content
                        with measure_latency("citation_check"):
                            await self._model.executor.validate_sources(session, session.active_sources)
                            self._check_active(run, session)
                            run.emit("evidence_sources_verified", phase="before_publish", evidence_count=len(run.evidence_catalog))
                            self._publish(run, result)
                    return
                tool_calls = result.tool_calls
                assistant = result.to_message()
                origin = "model"
            if not tool_calls:
                run.finish("model_failed", "evidence_not_requested", "REQUIRED_TOOL_CALL_MISSING")
                return
            if knowledge_only and len(tool_calls) > 1:
                run.finish("model_failed", "invalid_tool_batch", "ONE_REVIEW_ACTION_REQUIRED")
                return
            if len(tool_calls) > 1 and any(call.name == "finish_research" for call in tool_calls):
                run.finish("model_failed", "invalid_tool_batch", "FINISH_MUST_BE_ALONE")
                return
            if len({call.id for call in tool_calls}) != len(tool_calls) or any(
                call.id in seen_ids for call in tool_calls
            ):
                run.finish("model_failed", "duplicate_call_id", "INVALID_TOOL_HISTORY")
                return
            seen_ids.update(call.id for call in tool_calls)
            assistant["content"] = ""  # 工具轮只保存动作，不保存解释或内部推理。
            before_action = len(messages)
            messages.append(assistant)
            start = len(messages)
            for call in tool_calls:
                messages.append(self._denied(call, "RUN_STOPPED").to_message())
            if origin == "model" and not knowledge_only:
                # 在执行新动作前，先检查占位工具结果是否仍可容纳。
                prepared_history, reason = self._fit_results([], run, messages, start, session, output_tokens)
                if prepared_history is None:
                    del messages[before_action:]
                    run.stop_exploration(reason)
                    run.emit("tool_rejected", reason=reason, count=len(tool_calls))
                    continue
            batch_results: list[ToolResult] = []
            for index, call in enumerate(tool_calls):
                self._check_active(run, session)
                if run.exploration_stop_reason:
                    break
                if usage.tool_calls >= limits.tool_calls:
                    run.stop_exploration("tool_call_limit")
                    break
                try:
                    key = self._model.executor.call_key(call, session.scope)
                except ToolError:
                    key = None  # 无效参数仍交唯一执行入口返回错误，计入次数。
                if key is not None and key in seen_calls and not session.review_limit:
                    if knowledge_only:
                        session.review_limit = "repeated_call"
                        run.emit("knowledge_reviewed", call=usage.model_calls, call_id=call.id,
                                 decision="repeated_call")
                    else:
                        run.stop_exploration("repeated_call")
                    messages[start + index] = self._denied(call, "REPEATED_CALL").to_message()
                    run.emit(
                        "tool_rejected", call_id=call.id, tool=call.name, reason="repeated_call"
                    )
                    break
                if key is not None:
                    seen_calls.add(key)
                usage.tool_calls += 1
                run.emit(
                    "tool_started",
                    call_id=call.id,
                    tool=call.name,
                    origin=origin,
                    arguments_summary=call.arguments[:256],
                    call_key=key,
                )
                # 程序首查和模型工具调用共用校验、取证和错误处理。
                with measure_latency("tool_execution"):
                    result_tool = await self._model.executor.execute(call, session)
                if call.name in ("web_search", "web_read"):
                    web_attempted = True
                run.tool_results.append(result_tool)
                if call.name in ("web_search", "web_read"):
                    run.emit("web_directory_updated", directory=[asdict(entry) for entry in run.web_directory])
                run.emit(
                    "tool_finished",
                    call_id=call.id,
                    tool=call.name,
                    origin=origin,
                    status=result_tool.status,
                    source_count=len(result_tool.sources),
                    errors=[error.code for error in result_tool.errors],
                    error_summaries=[asdict(error) for error in result_tool.errors],
                    web_diagnostics=[asdict(item) for item in result_tool.diagnostics],
                    directory=[asdict(entry) for entry in result_tool.directory],
                    matches=result_tool.matches,
                    selection=result_tool.selection,
                    **({"retrieval_document_ids": result_tool.retrieval_document_ids}
                       if origin == "program" and result_tool.retrieval_document_ids is not None else {}),
                )
                self._check_active(run, session)
                if result_tool.errors or result_tool.status in ("error", "partial"):
                    code = result_tool.errors[0].code if result_tool.errors else "TOOL_ERROR"
                    window_limited = call.name == "web_read" and code in (
                        "WEB_CODE_BLOCK_TOO_LARGE", "TOOL_RESULT_TOO_LARGE",
                    )
                    read_failed = (call.name == "web_read" and bool(result_tool.errors)
                                   and all(error.code in _WEB_READ_FAILURES for error in result_tool.errors))
                    # 单页失败保留错误，允许在原预算内继续核实缺失主题；不重复失败动作。
                    if not window_limited and not read_failed:
                        run.finish(
                            "timeout" if code == "TOOL_TIMEOUT" else "tool_failed",
                            "tool_timeout" if code == "TOOL_TIMEOUT" else "tool_error",
                            code,
                        )
                        return
                if result_tool.followup is not None:
                    run.emit("knowledge_reviewed", call=usage.model_calls, call_id=call.id,
                             decision="search", **result_tool.followup)
                if result_tool.selection is not None:
                    if knowledge_only:
                        selection = result_tool.selection
                        run.emit("knowledge_reviewed", call=usage.model_calls, call_id=call.id,
                                 decision=selection["outcome"], citation_ids=selection["citation_ids"],
                                 missing=selection["missing"], limit=session.review_limit)
                    run.evidence_selection = result_tool.selection
                    run.stop_exploration(session.review_limit or (
                        "evidence_complete" if result_tool.selection["outcome"] == "answered" else "evidence_insufficient"
                    ))
                batch_results.append(result_tool)
            bounded_results, reason = self._fit_results(
                batch_results, run, messages, start, session, output_tokens,
            )
            if bounded_results is None:
                if knowledge_only:
                    run.finish("budget_exhausted", reason)
                    return
                # 保留已经预留过的未送模占位结果，不增加错误说明挤掉收尾空间。
                run.stop_exploration(reason)
                run.emit("materials_rejected", call_ids=[item.call_id for item in batch_results], reason=reason)
                continue
            for index, bounded in enumerate(bounded_results):
                if bounded.errors:
                    run.emit("materials_limited", call_id=bounded.call_id,
                             errors=[error.code for error in bounded.errors])
                new_matches = {
                    (match["source_id"], match["start"], match["end"])
                    for match in bounded.matches
                } - seen_matches
                seen_matches.update(new_matches)
                no_progress = 0 if bounded.sources or bounded.directory or new_matches else no_progress + 1
                messages[start + index] = bounded.to_message()
                pending_sources.extend(bounded.sources)
                run.emit(
                    "materials_prepared",
                    call_id=bounded.call_id,
                    citation_ids=[source.citation_id for source in bounded.sources],
                    truncated=any(source.truncated for source in bounded.sources),
                )
            if no_progress >= 2 and not run.exploration_stop_reason:
                if knowledge_only:
                    session.review_limit = "no_new_evidence"
                elif web_attempted:
                    run.stop_exploration("no_new_evidence")

    async def _request_model_action(
        self,
        run: AnswerRun,
        session: ToolSession,
        messages: list[dict],
        plan: RequestBudgetPlan,
        temperature: float | None,
        pending_sources: list[AnswerSource | WebSource],
        on_answer_chunk: Callable[[AnswerRun, str], None] | None,
    ) -> ChatResult | None:
        """准备并发送一次真实模型请求，记入模型额度和送模原文。"""
        final = bool(run.exploration_stop_reason)
        usage, limits = run.usage, run.limits
        remaining, output_tokens = plan.remaining_tokens, plan.output_tokens
        request = [*messages, _final_control(run.exploration_stop_reason)] if final else messages
        prepared = self._model.prepare_request(request, session, final=final,
                                               max_tokens=output_tokens, temperature=temperature)
        estimate = prepared.estimate.estimated_input_tokens
        if (
            usage.model_calls >= limits.model_calls
            or estimate > plan.input_ceiling
            or estimate + output_tokens > remaining
        ):
            reason = ("model_call_limit" if usage.model_calls >= limits.model_calls else
                      "input_budget" if estimate > plan.input_ceiling else "token_budget")
            run.finish("budget_exhausted", reason)
            return None
        self._model.validate_request(prepared)
        # 最终请求只使用当前有效原文，并由程序建立证据编号到来源位置的映射。
        catalog = []
        if final:
            with measure_latency("citation_check"):
                await self._model.executor.validate_sources(session, session.active_sources)
                catalog = bind_catalog(request, session.active_sources, run.scope, run.run_id)
        self._check_active(run, session)
        details = {name: value for name, value in asdict(prepared.estimate).items() if name != "estimated_input_tokens"}
        # 发送前为本次输入和输出预留额度，并记录调用编号。
        call_number = run.reserve_model(estimate, output_tokens, final, details=details)
        run.model_requests.append({"model": self._budget.model, "call": call_number, "phase": "final" if final else "exploration",
                                   "messages": prepared.messages, "tools": prepared.tools,
                                   "response_format": prepared.response_format,
                                   "output_limit": prepared.output_limit,
                                   "tool_choice": None if final else "required",
                                   "estimate": asdict(prepared.estimate)})
        if pending_sources:
            run.sources.extend(pending_sources)
            run.emit("sources_updated", citation_ids=[s.citation_id for s in run.sources])
            run.emit("evidence_coverage_updated", **evidence_coverage(session.question, run.sources))
        session.delivered_citations = {source.citation_id: source for source in run.sources}
        if not final and not session.scope.allow_web:
            run.emit("knowledge_review_started", call=call_number, limit=session.review_limit,
                     citation_ids=[source.citation_id for source in session.active_sources])
        if final:
            run.sources = list(session.active_sources)
            run.evidence_catalog = catalog
            run.final_request = prepared.messages
            run.emit("evidence_catalog_prepared", evidence_ids=[item.evidence_id for item in catalog],
                     answer_contract_version=ANSWER_CONTRACT_VERSION)
        run.emit(
            "model_started",
            call=usage.model_calls,
            final=final,
            knowledge_review=not final and not session.scope.allow_web,
            request_mode="strict_answer" if final else "native_tools",
            tool_definition_count=len(prepared.tools),
            tool_choice=None if final else "required",
            exploration_stop_reason=run.exploration_stop_reason,
            estimated_input_tokens=estimate,
            **details,
            output_limit=output_tokens,
        )
        preview = None
        if final and on_answer_chunk is not None:
            preview = AnswerClaimStream(self._answer_evidence(run), lambda text: on_answer_chunk(run, text)).feed
        stream_context = active_answer_delta.set(preview)
        try:
            # 发送已准备的消息：取证阶段请求工具调用，最终阶段请求答案。
            phase = "final_model" if final else "exploration_model" if call_number > 1 else "initial_model"
            with measure_latency(phase):
                result = await self._model.request_action(prepared, session)
        except BaseException as exc:
            # 请求失败仍可能携带服务端用量；有报告则结算，无报告则记录未知，不计作零。
            reported = exc.metadata.get("reported_usage") if isinstance(exc, APIError) else None
            if reported is not None:
                self._account(run, ChatResult("", self._budget.model, **reported), call_number, check_response=False)
            else:
                run.unknown_model(call_number, getattr(exc, "reason", type(exc).__name__))
            raise
        finally:
            active_answer_delta.reset(stream_context)
        # 按模型返回的实际用量结算本次预留。
        self._account(run, result, call_number)
        return result

    @staticmethod
    def _new_sources(
        result: ToolResult, registry: list[AnswerSource | WebSource],
    ) -> list[AnswerSource | WebSource]:
        """去掉 registry 已登记的重复原文范围，为剩余新片段分配引用编号并返回副本。

        相同来源内容仅分数变化不算新资料；网页与知识库都按来源版本和字符范围核对。
        """
        # 只向后续模型发送尚未见过的原文范围；重排分变化不构成新证据。
        next_id = max((source.citation_id for source in registry), default=0) + 1
        sources = []
        for original in result.sources:
            source = replace(original)
            if isinstance(source, AnswerSource):
                segments = []
                for segment in source.segments:
                    portions = [segment]
                    for existing in [*registry, *sources]:
                        if not isinstance(existing, AnswerSource) or (
                            existing.document_id, existing.document_updated_at
                        ) != (source.document_id, source.document_updated_at):
                            continue
                        for old in existing.segments:
                            if old.chunk_id != segment.chunk_id:
                                continue
                            remaining = []
                            for part in portions:
                                start, end = max(part.start, old.start), min(part.end, old.end)
                                if start >= end or part.content[start-part.start:end-part.start] != old.content[start-old.start:end-old.start]:
                                    remaining.append(part)
                                    continue
                                if part.start < start:
                                    remaining.append(replace(part, end=start, content=part.content[:start-part.start]))
                                if end < part.end:
                                    remaining.append(replace(part, start=end, content=part.content[end-part.start:]))
                            portions = remaining
                    segments.extend(replace(part, code_ranges=[(a, b) for a, b in part.code_ranges
                                                               if part.start <= a < b <= part.end])
                                    for part in portions)
                if not segments:
                    continue
                ids = {part.chunk_id for part in segments}
                source = replace(source, segments=segments,
                                 retrieval_hits=[hit for hit in source.retrieval_hits if hit.chunk_id in ids])
            else:
                for part in unseen_web_ranges(source, [*registry, *sources]):
                    sources.append(replace(part, citation_id=next_id + len(sources)))
                continue
            if not source.content.strip():
                continue
            sources.append(replace(source, citation_id=next_id + len(sources)))
        return sources

    def _fit_results(
        self, results: list[ToolResult], run: AnswerRun, messages: list[dict], start: int,
        session: ToolSession, output_tokens: int, *,
        pending_sources: list[AnswerSource | WebSource] | None = None,
    ) -> tuple[list[ToolResult] | None, str]:
        """把历史资料与本轮工具结果一起装入完整请求预算，并更新当前上下文。

        results 是新工具结果，messages/start 指定对应的消息位置；pending_sources 是即将送模的资料。
        成功返回裁剪后的工具结果列表和空原因，同时更新历史消息、active_sources 与收尾预留。
        无法满足预算时返回 (None, 停止原因)；保留的原文范围通过事件记录供核对。
        """
        bounded = [replace(result, sources=[]) for result in results]
        candidates: list[AnswerSource | WebSource] = []
        # 引用编号对应的原消息位置：history 指历史消息下标，new 指本批工具结果下标。
        owners: dict[int, tuple[str, int]] = {}
        previous: dict[int, dict] = {}
        registry = {source.citation_id: source for source in [*run.sources, *(pending_sources or [])]}
        supplied = {event.data["call_id"]: event.data["citation_ids"]
                    for event in run.events if event.kind == "materials_prepared"}
        for index, message in enumerate(messages[:start]):
            if message["role"] != "tool":
                continue
            payload = json.loads(message["content"])
            previous[index] = payload
            for citation_id in supplied.get(message["tool_call_id"], []):
                if citation_id not in registry:
                    continue  # 仅允许已送模或即将随本次最终请求送模的片段。
                source = registry[citation_id]
                if run.exploration_stop_reason and isinstance(source, WebSource) and source.source_type == "web_search_summary":
                    # 最终请求不再携带工具定义，重新从本次实际取得的完整摘要分配空间。
                    original = next((item for result in run.tool_results for item in result.sources
                                     if isinstance(item, WebSource) and item.source_type == source.source_type
                                     and item.url == source.url and item.fetched_at == source.fetched_at), source)
                    source = replace(original, citation_id=source.citation_id)
                candidates.append(source)
                owners[source.citation_id] = ("history", index)
        for index, result in enumerate(results):
            sources = self._new_sources(result, [*run.sources, *candidates])
            owners.update((source.citation_id, ("new", index)) for source in sources)
            candidates.extend(sources)
        if run.evidence_selection is not None:
            selected = set(run.evidence_selection["citation_ids"])
            candidates = [source for source in candidates if source.citation_id in selected]
        final_only = (bool(run.exploration_stop_reason)
                      or run.usage.model_calls >= run.limits.model_calls - 1
                      or run.usage.tool_calls >= run.limits.tool_calls)

        # 每次试装都重建完整消息，再核算历史、工具定义和收尾额度，不能只算正文。
        def project(values):
            grouped: dict[tuple[str, int], list] = {}
            for source in values:
                grouped.setdefault(owners[source.citation_id], []).append(source)
            projected = [replace(item, sources=grouped.get(("new", i), []))
                         for i, item in enumerate(bounded)]
            trial = list(messages)
            for i, payload in previous.items():
                kept = grouped.get(("history", i), [])
                excerpts = ToolResult("", "", "success", sources=kept).source_values()
                if excerpts == payload["sources"]:
                    continue
                value = {**payload, "sources": excerpts, "context_compacted": True}
                trial[i] = {**messages[i], "content": json.dumps(value, ensure_ascii=False, separators=(",", ":"))}
            for i, item in enumerate(projected):
                trial[start + i] = item.to_message()
            for i, message in enumerate(trial):
                if message["role"] == "system" and message["content"].startswith(_COVERAGE_PREFIX):
                    trial[i] = _coverage_control(session.question, values)
            return projected, trial

        limit_reasons = set()

        def fits(values):
            """用候选来源重建完整历史，检查下一步请求及必要的最终回答预留是否可容纳。"""
            _, trial = project(values)
            # 引用编号和状态可能改变序列化长度，重新核验实际工具消息。
            for message in trial:
                if message["role"] == "tool":
                    if len(json.dumps(message, ensure_ascii=False).encode("utf-8")) > self._budget.limits.tool_result_max_bytes:
                        limit_reasons.add("tool_byte_limit")
                        return False
                    if self._budget.counter.count_text(message["content"]) > self._budget.limits.tool_result_max_tokens:
                        limit_reasons.add("tool_token_limit")
                        return False
            reason = self._budget_plan(trial, session, run, output_tokens).stop_reason(final=final_only)
            if reason:
                limit_reasons.add(reason)
            return not reason

        limited: set[int] = set()
        reuse_windows = not session.scope.allow_web
        while True:
            if reuse_windows and fits(candidates):
                # 完整保留已裁好的原文，避免重新按原问题排序时丢失多跳线索。
                packed = candidates
                break
            _, empty = project([])
            empty_plan = self._budget_plan(empty, session, run, output_tokens)
            reason = empty_plan.stop_reason(final=final_only)
            if reason and session.scope.allow_web and not final_only and not empty_plan.stop_reason(final=True):
                run.stop_exploration(reason)
                final_only = True
                reason = ""
            if reason:
                return None, reason
            with measure_latency("material_packing"):
                topics = [session.question, *(item.followup["query"] for item in results if item.followup)]
                packed = pack_sources(candidates, fits, query=" ".join(topics))
            present = {owners[source.citation_id][1] for source in packed
                       if owners[source.citation_id][0] == "new"}
            missing = {index for kind, index in owners.values() if kind == "new"} - limited - present
            if not missing:
                break
            for index in missing:
                if not bounded[index].directory and not bounded[index].matches:
                    bounded[index] = replace(bounded[index], status="error", errors=[ToolFailure(
                        "MATERIAL_WINDOW_TOO_LARGE",
                        "该正文窗口无法在完整请求预算内保留可用原文；此窗口未送模。请定位读取更相关的小段，不能引用未读取的内容或宣称原文不存在。",
                    )])
            limited.update(missing)
            candidates = [source for source in candidates
                          if owners[source.citation_id][0] != "new" or owners[source.citation_id][1] not in limited]
        if (not session.scope.allow_web and run.evidence_selection is not None
                and {source.citation_id for source in packed} != set(run.evidence_selection["citation_ids"])):
            # 不得静默丢掉审查确认的证据，再向生成模型传入与目录不符的选择。
            return None, "token_budget" if "token_budget" in limit_reasons else "input_budget"
        projected, trial = project(packed)
        plan = self._budget_plan(trial, session, run, output_tokens)
        if reason := plan.stop_reason(final=final_only):
            return None, reason
        # 只更新上下文投影，不改写历史 tool_results 或已送模原文登记。
        messages[:start] = trial[:start]
        session.active_sources = packed
        run.usage.final_reserved_tokens = plan.final_reservation
        run.emit("materials_budgeted", strategy="question_relevant_verbatim",
                 limit_reasons=sorted(limit_reasons),
                 candidate_chars=sum(len(source.content) for source in candidates),
                 candidate_bytes=sum(len(source.content.encode("utf-8")) for source in candidates),
                 retained_tokens=sum(self._budget.counter.count_text(source.content) for source in packed),
                 retained_bytes=sum(len(source.content.encode("utf-8")) for source in packed),
                 retained_chars=sum(len(source.content) for source in packed),
                 retained_citation_ids=[source.citation_id for source in packed],
                 active_ranges=[{
                     "citation_id": source.citation_id,
                     "segments": [{"chunk_id": part.chunk_id, "start": part.start, "end": part.end}
                                  for part in source.segments],
                 } if isinstance(source, AnswerSource) else {
                     "citation_id": source.citation_id, "start": source.start, "end": source.end,
                 } for source in packed],
                 remaining_tokens=plan.remaining_tokens,
                 exploration_input=plan.exploration_input, final_input=plan.final_input,
                 final_reservation=run.usage.final_reserved_tokens,
                 available_for_exploration=plan.remaining_tokens - run.usage.final_reserved_tokens)
        return projected, ""

    def _account(
        self,
        run: AnswerRun,
        result: ChatResult,
        call: int,
        *,
        check_response: bool = True,
    ) -> None:
        """结算第 call 次模型调用的真实用量，再检查总额度、用量一致性及响应是否完整。

        run 在请求前已有预留；这里结算后释放该预留。超限或响应异常时直接设置运行终态。
        check_response=False 用于供应商报错但携带用量的情况，仅结算并检查额度和用量。
        """
        usage = run.usage
        entry = usage.calls[call - 1]
        if not run.settle_model(call, result.prompt_tokens, result.completion_tokens, result.total_tokens):
            return
        run.model = result.model
        run.emit(
            "model_finished",
            call=call,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            provider_total_tokens=result.total_tokens,
            settled_tokens=usage.settled_tokens,
            released_reservation=entry.reservation,
            finish_reason=result.finish_reason,
        )
        if (
            result.prompt_tokens > self._budget.input_limit
            or result.completion_tokens > entry.output_limit
            or result.prompt_tokens + result.completion_tokens > self._budget.context_capacity
            or usage.settled_tokens > run.limits.total_tokens
        ):
            run.finish("budget_exhausted", "actual_usage_exceeded", "MODEL_USAGE_EXCEEDED")
        elif result.total_tokens != result.prompt_tokens + result.completion_tokens:
            run.finish("model_failed", "usage_inconsistent", "MODEL_USAGE_INCONSISTENT")
        elif not check_response:
            return
        elif result.finish_reason == "length":
            run.finish("budget_exhausted", "output_limit", "INCOMPLETE_MODEL_RESPONSE")
        elif result.finish_reason not in ("stop", "tool_calls"):
            run.finish("model_failed", "incomplete_response", "INCOMPLETE_MODEL_RESPONSE")

    @staticmethod
    def _denied(call: ToolCall, code: str) -> ToolResult:
        """为未执行的工具动作构造明确的错误结果，保持工具调用与结果一一对应。"""
        return ToolResult(
            call.id, call.name, "error", errors=[ToolFailure(code, "程序已停止新增工具动作")]
        )

    @staticmethod
    def _answer_evidence(run: AnswerRun) -> dict[str, EvidenceFragment]:
        allowed = {source.citation_id for source in run.sources}
        if run.evidence_selection is not None:
            allowed &= set(run.evidence_selection["citation_ids"])
        return {item.evidence_id: item for item in run.evidence_catalog
                if item.citation_id in allowed and item.run_id == run.run_id}

    @staticmethod
    def _publish(run: AnswerRun, result: ChatResult) -> None:
        """校验模型的最终 JSON、证据选择和引用绑定，通过后才写入 run.answer 并结束运行。

        失败时将 run 标记为 invalid_answer，原始响应仅保留用于本地核对，不作为答案发布。
        """
        # 模型返回结构化断言和证据编号；引用及代码由程序从原文目录中提取。
        # 校验全部通过后才写入对外可见的 run.answer。
        run.final_response = result.content
        run.emit("answer_check_started")
        try:
            value = AnswerPayload.model_validate_json(result.content)
            if run.evidence_selection is not None and value.status != run.evidence_selection["outcome"]:
                run.finish("invalid_answer", "evidence_selection_mismatch", "EVIDENCE_SELECTION_MISMATCH")
                return
            # 此处校验编号、来源、数值和格式；不等同于判断原文在语义上支持结论。
            rendered = render_answer(value, RAGBiz._answer_evidence(run))
        except AnswerEvidenceError as exc:
            run.finish("invalid_answer", exc.reason, exc.reason.upper())
            return
        except (ValueError, TypeError, KeyError):
            run.finish("invalid_answer", "invalid_citation_or_format", "INVALID_ANSWER")
            return
        run.answer = rendered.answer
        if any(result.name == "web_read" and any(error.code in _WEB_READ_FAILURES for error in result.errors)
               for result in run.tool_results):
            run.answer += "\n\n部分网页正文读取失败，本次回答仅依据已成功取得的资料；未读到的网页内容无法核实。"
        run.answer_claims = rendered.claims
        run.emit(
            "answer_validated",
            citation_ids=rendered.citation_ids,
            outcome=value.status,
            answer_contract_version=ANSWER_CONTRACT_VERSION,
            claim_count=len(rendered.claims),
            quote_binding="program_owned_final_evidence_slices",
            semantic_support="not_evaluated",
        )
        if value.status == "insufficient" and run.exploration_stop_reason in _BUDGET_STOPS:
            run.finish("budget_exhausted", run.exploration_stop_reason)
        else:
            run.finish(
                "completed" if value.status == "answered" else "insufficient",
                "answer_completed" if value.status == "answered" else "insufficient_material",
            )
