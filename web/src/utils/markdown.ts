import MarkdownIt from 'markdown-it'
import DOMPurify from 'dompurify'

// 关闭 html：禁止解析原始 HTML 标签，避免文档内容中的脚本造成 XSS。
const md = new MarkdownIt({
  html: false,
  linkify: true,
  breaks: false,
  typographer: false,
})

export interface TocItem {
  id: string
  text: string
  level: number
}

export interface RenderResult {
  html: string
  toc: TocItem[]
}

/**
 * 把完整 Markdown 文本整体渲染为 HTML，并抽取标题生成目录。
 *
 * 要点：
 * - 统一基于"完整文档"渲染（而非拼接各 chunk），避免切块 overlap 造成的重复/断行乱码。
 * - 给每个标题注入 id（sec-0、sec-1…），目录点击即可定位；id 由渲染后的真实标题顺序生成，保证一致。
 * - 最终 HTML 经 DOMPurify 清洗，阻断 <script> 等 XSS。
 */
export function renderDoc(src: string): RenderResult {
  const raw = md.render(src || '')
  const toc: TocItem[] = []

  const html = raw.replace(
    /<(h[1-6])>([\s\S]*?)<\/(h[1-6])>/g,
    (match, open: string, inner: string, close: string) => {
      // 开闭标签层级必须一致（markdown-it 保证一致，此处防御性判断）
      if (open !== close) return match
      const level = Number(open[1])
      const text = inner.replace(/<[^>]+>/g, '').trim()
      const id = `sec-${toc.length}`
      toc.push({ id, text, level })
      return `<${open} id="${id}">${inner}</${close}>`
    },
  )

  const clean = DOMPurify.sanitize(_withNoReferrer(html), {
    ADD_ATTR: ['id', 'target', 'rel', 'referrerpolicy', 'loading'],
  })
  return { html: clean, toc }
}

const excerptMd = new MarkdownIt({ ...md.options, breaks: true })

// 引用预览展示图片替代文字，打开弹窗时无需加载文档中的外链图片。
excerptMd.renderer.rules.image = (tokens, idx) => excerptMd.utils.escapeHtml(tokens[idx].content)

/** 渲染引用片段中的 Markdown，并清洗生成的 HTML。 */
export function renderMarkdown(src: string): string {
  return DOMPurify.sanitize(excerptMd.render(src))
}

const shellLanguages = new Set(['bash', 'sh', 'shell', 'zsh'])
const shellStepLabel = /^([ \t]*)(#[ \t]+)(\S.*)$/
// 仅为单行命令示例排版，避免把 heredoc 或多行字符串中的内容当作步骤说明。
const singleLineShell = /^(?:[^"'`\\<]|\\.|'[^']*'|"(?:[^"\\]|\\.)*"|<(?!<))*$/

function highlightAnswerCode(code: string, language: string): string {
  const escape = md.utils.escapeHtml
  if (!shellLanguages.has(language.toLowerCase())) return escape(code)

  const lines = code.split('\n')
  if (!lines.every(line => shellStepLabel.test(line) || singleLineShell.test(line))) return escape(code)

  return lines.map(line => escape(line).replace(shellStepLabel,
    '$1<span class="answer-code-comment"><span class="answer-code-comment-marker" aria-hidden="true">$2</span>$3</span>',
  )).join('\n')
}

const answerMd = new MarkdownIt({ html: false, linkify: true, highlight: highlightAnswerCode })
answerMd.renderer.rules.text = (tokens, index, _options, env) => {
  const text = tokens[index].content
  const escape = answerMd.utils.escapeHtml
  const inLink = tokens.slice(0, index).reduce((depth, token) =>
    depth + (token.type === 'link_open' ? 1 : token.type === 'link_close' ? -1 : 0), 0)
  if (inLink) return escape(text)
  return text.split(/(\[来源\s*[1-9]\d*\s*\])/g).map(part => {
    const match = /^\[来源\s*([1-9]\d*)\s*\]$/.exec(part)
    if (!match || !env.citations.has(Number(match[1]))) return escape(part)
    return '<a href="#source-' + env.runId + '-' + match[1] + '" data-citation-id="' + match[1] + '">' + escape(part) + '</a>'
  }).join('')
}

/** 引用只在普通文本中变为链接，代码块和无效引用保持原样。 */
export function renderAnswer(src: string, runId: string, citationIds: number[]): string {
  const html = answerMd.render(src, { runId: runId.replace(/[^a-zA-Z0-9-]/g, ''), citations: new Set(citationIds) })
  return DOMPurify.sanitize(_withNoReferrer(html), { ADD_ATTR: ['data-citation-id'] })
}

/**
 * 给所有 <img> 加上 referrerpolicy="no-referrer"，规避外链图床（CSDN 等）
 * 的 Referer 防盗链（实测带跨站 Referer 会被 403，不带则 200）。
 * 页面级 <meta name="referrer" content="no-referrer"> 已做全局保底，此处为
 * 显式双保险，也保证被复制出去的 HTML 片段同样生效。
 */
function _withNoReferrer(html: string): string {
  return html.replace(/<img(?=[\s>])/g, '<img referrerpolicy="no-referrer" loading="lazy"')
}

/** 去除 Markdown 标记，得到适合目录 / 摘要展示的纯文本。 */
export function stripMarkdown(src: string): string {
  return (src || '')
    .replace(/`([^`]+)`/g, '$1') // 行内代码
    .replace(/\*\*([^*]+)\*\*/g, '$1') // 粗体 **x**
    .replace(/__([^_]+)__/g, '$1') // 粗体 __x__
    .replace(/\*([^*]+)\*/g, '$1') // 斜体 *x*
    .replace(/_([^_]+)_/g, '$1') // 斜体 _x_
    .replace(/!\[[^\]]*\]\([^)]*\)/g, '') // 图片
    .replace(/\[([^\]]*)\]\([^)]*\)/g, '$1') // 链接
    .replace(/^#{1,6}\s+/gm, '') // 标题 #
    .replace(/^\s*[-*+]\s+/gm, '') // 无序列表
    .replace(/^\s*\d+\.\s+/gm, '') // 有序列表
    .replace(/^\s*>\s?/gm, '') // 引用
    .replace(/---+/g, ' ') // 分隔线
    .replace(/\n{2,}/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
}
