"""从原问题生成查询变体、关键词查询和重排查询。

使用固定术语表补充中英对译；本模块只生成文本，不执行检索或调用模型。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# 英文和数字查询词的提取规则。
_EN_WORD = re.compile(r"[a-zA-Z0-9]+")
# 中文查询片段的提取规则。
_ZH_RUN = re.compile(r"[\u4e00-\u9fff]+")
_QUESTION_CLAUSE = re.compile(r"([^；;？?。\r\n]+)([；;？?。\r\n]*)")
_QUESTION_WORD = re.compile(
    r"如何|怎么|怎样|什么|哪个|哪些|多少|多久|多长|何时|是否|能否|周几|哪[天年周月]|几[个次天秒]"
    r"|\b(?:what|which|how|when|where|why|who)\b", re.IGNORECASE,
)
_MAX_FOCUSED_PARTS = 4

# 清理查询两端的空白和标点。
_PUNCT_EDGE = re.compile(r"^[\s，,。.!！？?、；;：:]+|[\s，,。.!！？?、；;：:]+$")

# 按较长前缀优先匹配；不单独移除“请”，避免截断以“请求”开头的正文。
_WRAPPER_PREFIXES = (
    "请你给我讲一下",
    "请你给我讲讲",
    "请给我讲一下",
    "请帮我讲一下",
    "请你介绍一下",
    "请帮我介绍一下",
    "能不能给我讲一下",
    "能不能讲一下",
    "可以给我讲一下",
    "请你帮我",
    "请帮我",
    "请给我",
    "请你",
    "请问",
    "帮我",
    "麻烦你",
    "我想知道",
    "我想了解",
    "告诉我",
    "给我讲一下",
    "给我讲讲",
    "讲一下",
    "介绍一下",
    "说明一下",
    "解释一下",
    "如何",
    "怎么",
    "怎样",
    "什么是",
    "使用",
)
# 提取检索主题时去除的问句后缀。
_WRAPPER_SUFFIXES = (
    "的具体流程",
    "具体流程",
    "的流程",
    "是什么意思",
    "什么意思",
    "是什么",
    "怎么办",
    "怎么样",
    "怎么做",
    "有哪些",
    "为什么",
    "如何",
    "怎样",
    "吗",
    "呢",
)

# 英文查询停用词。
_EN_STOP = frozenset(
    {
        "a",
        "an",
        "the",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "being",
        "do",
        "does",
        "did",
        "how",
        "what",
        "why",
        "which",
        "who",
        "whom",
        "please",
        "tell",
        "me",
        "about",
        "of",
        "for",
        "to",
        "in",
        "on",
        "at",
        "by",
        "with",
        "from",
        "as",
        "that",
        "this",
        "these",
        "those",
        "can",
        "could",
        "would",
        "should",
        "i",
        "you",
        "we",
        "they",
        "it",
        "and",
        "or",
        "if",
    }
)
# 中文查询中逐字去除的停用字。
_ZH_STOP_CHARS = frozenset("的了吗呢啊吧呀着过就都也还很最更在有没不个与及等")
# 中文查询中按词去除的停用词。
_ZH_STOP_WORDS = (
    "如何",
    "怎么",
    "怎样",
    "什么",
    "哪些",
    "哪个",
    "为什么",
    "是否",
    "能否",
    "可以",
    "请问",
    "介绍",
    "说明",
    "讲讲",
    "说说",
    "告诉",
)

# 每组定义同一术语的中英写法；匹配后只补另一语言的主词，不展开所有词形。
_SYNONYM_GROUPS: tuple[tuple[str, ...], ...] = (
    ("sandbox", "沙箱"),
    ("prompt injection", "提示词注入", "提示注入"),
    ("observability", "可观测性"),
    ("embedding", "向量嵌入"),
    ("retrieval", "检索"),
    ("rerank", "重排序"),
    ("chunk", "分块"),
    ("prompt", "提示词"),
    ("agent", "智能体"),
    ("push", "推送", "上传"),
    ("clone", "克隆"),
    ("commit", "提交"),
    ("pull", "拉取"),
    ("repository", "仓库"),
)


@dataclass(frozen=True)
class QueryPlan:
    """由用户原句得到的检索计划。"""

    original: str
    lexical: str
    variants: tuple[str, ...]
    rerank_query: str = ""
    synonym_terms: tuple[str, ...] = ()
    focused_variants: tuple[str, ...] = ()

    @property
    def embed_texts(self) -> list[str]:
        """将只读的查询变体元组转为列表，供嵌入服务批量生成向量。"""
        return list(self.variants)


def question_parts(query: str) -> list[str]:
    """按显式分隔符提取有顺序的子问题。"""
    return list(dict.fromkeys(
        part.strip() for part in re.split(r"[；;？?。\n]+|以及|(?<=\s)和(?=\s)", query) if part.strip()
    ))


def _focused_questions(query: str) -> tuple[str, ...]:
    """在折叠换行前识别独立问句，排除陈述背景和共用一个谓语的专名列表。"""
    parts: dict[str, None] = {}
    for clause, ending in _QUESTION_CLAUSE.findall(query):
        explicit_question = "?" in ending or "？" in ending
        if "。" in ending and not explicit_question:
            continue
        split = question_parts(clause)
        if len(split) > 1 and all(_QUESTION_WORD.search(part) for part in split):
            questions = split
        elif explicit_question or _QUESTION_WORD.search(clause):
            questions = [clause]
        else:
            continue
        for part in questions:
            normalized = " ".join(part.casefold().split())
            if normalized:
                parts.setdefault(normalized, None)
            if len(parts) == _MAX_FOCUSED_PARTS:
                return tuple(parts)
    return tuple(parts) if len(parts) > 1 else ()


def plan_query(
    query: str, *, expand: bool = True, max_variants: int = 3, prioritize_parts: bool = False,
) -> QueryPlan:
    """生成去重的查询变体、BM25 关键词和重排查询，不执行模型调用。

    多分项首查使用原句和各分项原文，分项的关键词仅从自身提取。
    普通查询按 max_variants 扩展，固定术语表用于补充关键词和重排查询。
    """
    focus = _focused_questions(query or "") if expand and prioritize_parts else ()
    normalized = " ".join((query or "").casefold().split())
    if not normalized:
        return QueryPlan(original="", lexical="", variants=())

    stripped = _strip_question_wrappers(normalized)
    core = stripped or normalized
    lexical = extract_keywords(core) or core
    synonym_terms = synonym_counterparts(core)
    if synonym_terms:
        lexical = _join_unique(lexical, synonym_terms)

    english_core = _to_english_terms(core)
    variants = (normalized, *focus)
    if expand and not focus:
        variants = tuple(dict.fromkeys((normalized, english_core, core, lexical)))[:max(1, min(max_variants, 5))]

    rerank_query = english_core
    if synonym_terms:
        rerank_query = _join_unique(rerank_query, synonym_terms)

    return QueryPlan(
        original=normalized,
        lexical=lexical,
        variants=variants,
        rerank_query=rerank_query,
        synonym_terms=synonym_terms,
        focused_variants=focus,
    )


def extract_keywords(text: str) -> str:
    """去掉问句套话和停用词，保留英文主题词与连续中文片段。"""
    if not text:
        return ""
    stripped = _strip_question_wrappers(text.casefold())
    parts: list[str] = []
    for word in _EN_WORD.findall(stripped):
        if word not in _EN_STOP:
            parts.append(word)
    for run in _ZH_RUN.findall(stripped):
        cleaned = _clean_zh_run(run)
        if cleaned:
            parts.append(cleaned)
    return " ".join(parts)


def lexical_query(text: str) -> str:
    """给 BM25 / 关键词精排用的文本：主题词，抽不出则回退原句。"""
    keywords = extract_keywords(text)
    return keywords or " ".join((text or "").strip().split()).casefold()


def synonym_counterparts(text: str) -> tuple[str, ...]:
    """从固定术语表取得问题中已有词的中英对译主词，去重后返回，不加入已出现在原问题中的词。"""
    if not text:
        return ()
    lowered = text.casefold()
    extras: list[str] = []
    seen: set[str] = set()
    for group in _SYNONYM_GROUPS:
        hits = [term for term in group if _contains_term(lowered, term)]
        if not hits:
            continue
        has_zh = any(not term.isascii() for term in hits)
        has_en = any(term.isascii() for term in hits)
        primary_en = next((term for term in group if term.isascii()), None)
        primary_zh = next((term for term in group if not term.isascii()), None)
        to_add: list[str] = []
        if has_zh and primary_en:
            to_add.append(primary_en)
        if has_en and primary_zh:
            to_add.append(primary_zh)
        for term in to_add:
            key = term.casefold()
            if key in seen or _contains_term(lowered, term):
                continue
            seen.add(key)
            extras.append(term)
    return tuple(extras)


def _to_english_terms(text: str) -> str:
    """把查询里的中文术语换成组内的英文主词。"""
    result = text
    for group in _SYNONYM_GROUPS:
        english = next((term for term in group if term.isascii()), None)
        if not english:
            continue
        chinese = sorted(
            (term for term in group if not term.isascii()),
            key=len,
            reverse=True,
        )
        for term in chinese:
            if term in result:
                result = result.replace(term, f" {english} ")
                break
    return " ".join(result.split())


def _contains_term(text: str, term: str) -> bool:
    """在已转为小写的 text 中匹配术语：中文按子串，英文/数字限制两侧词边界。"""
    needle = term.casefold()
    if not needle:
        return False
    if any("\u4e00" <= ch <= "\u9fff" for ch in needle):
        return needle in text
    pattern = rf"(?<![a-z0-9]){re.escape(needle)}(?![a-z0-9])"
    return re.search(pattern, text) is not None


def _join_unique(base: str, extras: tuple[str, ...] | list[str]) -> str:
    """按 extras 的顺序把非空、尚未出现的词追加到 base，空格分隔。"""
    parts = [base] if base else []
    seen = set(base.split()) if base else set()
    for extra in extras:
        token = extra.strip()
        if not token or token in seen:
            continue
        seen.add(token)
        parts.append(token)
    return " ".join(parts)


def query_english_terms(text: str) -> tuple[str, ...]:
    """提取原问题中的英文或数字词，转小写、去重并移除停用词；不加入自动扩展的对译词。"""
    lowered = " ".join((text or "").strip().split()).casefold()
    extras: list[str] = []
    seen: set[str] = set()
    for word in _EN_WORD.findall(lowered):
        if word in _EN_STOP or len(word) < 2:
            continue
        if word not in seen:
            seen.add(word)
            extras.append(word)
    return tuple(extras)


def text_has_term(text: str, term: str) -> bool:
    """文件名或正文是否包含该术语（英文按词边界，中文按子串）。"""
    return _contains_term((text or "").casefold(), (term or "").casefold())


def distinctive_terms(plan: QueryPlan) -> tuple[str, ...]:
    """返回原问题的英文或数字关键词及查询计划补充的对译词，并按小写形式去重。"""
    extras: list[str] = []
    seen: set[str] = set()
    for word in _EN_WORD.findall(plan.original or ""):
        token = word.casefold()
        if token in _EN_STOP or len(token) < 2:
            continue
        if token not in seen:
            seen.add(token)
            extras.append(token)
    for term in plan.synonym_terms:
        key = term.casefold()
        if not key or key in seen:
            continue
        seen.add(key)
        extras.append(term)
    return tuple(extras)


# 去掉提问中的礼貌用语和问句套话，保留适合检索的主题内容。
def _strip_question_wrappers(text: str) -> str:
    current = " ".join((text or "").split())
    changed = True
    while current and changed:
        changed = False
        lowered = current.casefold()
        for prefix in _WRAPPER_PREFIXES:
            if lowered.startswith(prefix):
                current = current[len(prefix) :]
                changed = True
                break
        lowered = current.casefold()
        for suffix in _WRAPPER_SUFFIXES:
            if lowered.endswith(suffix):
                current = current[: len(current) - len(suffix)]
                changed = True
                break
        current = _PUNCT_EDGE.sub("", current)
        current = " ".join(current.split())
    return current


def _clean_zh_run(run: str) -> str:
    """先删除中文停用单字，再删除固定问句词，返回用于关键词提取的片段。"""
    cleaned = "".join(ch for ch in run if ch not in _ZH_STOP_CHARS)
    for word in _ZH_STOP_WORDS:
        cleaned = cleaned.replace(word, "")
    return cleaned
