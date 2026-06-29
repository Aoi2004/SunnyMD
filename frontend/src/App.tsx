import { ChangeEvent, DragEvent, useEffect, useMemo, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

type Options = {
  enable_plugins: boolean
  use_llm: boolean
  use_docintel: boolean
  use_cu: boolean
  llm_model: string
  llm_prompt: string
  cu_analyzer_id: string
  output_filename: string
}

type Result = {
  markdown: string
  original_filename: string
  output_filename: string
  elapsed_seconds: number
  warnings: string[]
}

type ServerCapabilities = {
  plugins_enabled: boolean
  plugin_count: number
  llm_configured: boolean
  azure_configured: boolean
  hackmd_configured: boolean
}

type ApiNoticeKey = 'llm' | 'azure' | 'hackmd'

type HackMDResponse = {
  note_url: string
}

const initialOptions: Options = {
  enable_plugins: false,
  use_llm: false,
  use_docintel: false,
  use_cu: false,
  llm_model: 'gpt-4o',
  llm_prompt: '',
  cu_analyzer_id: '',
  output_filename: '',
}

function formatBytes(bytes: number) {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 ** 2) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 ** 2).toFixed(1)} MB`
}

function extensionOf(name: string) {
  const dot = name.lastIndexOf('.')
  return dot >= 0 ? name.slice(dot).toUpperCase() : '拡張子なし'
}

async function errorMessage(response: Response) {
  try {
    const body = await response.json()
    return typeof body.detail === 'string' ? body.detail : 'リクエストを処理できませんでした。'
  } catch {
    return 'サーバーから正しい応答を受け取れませんでした。'
  }
}

function defaultTitle(filename: string) {
  return filename.replace(/\.[^.]+$/, '') || '変換ノート'
}

function noteTemplate(title: string, filename: string, markdown: string) {
  return `---
source_file: ${JSON.stringify(filename)}
converted_at: ${JSON.stringify(new Date().toISOString())}
tool: SunnyMD
---

# ${title}

## 概要

## メモ

## 変換本文

${markdown}`
}

export default function App() {
  const inputRef = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [options, setOptions] = useState<Options>(initialOptions)
  const [result, setResult] = useState<Result | null>(null)
  const [editableMarkdown, setEditableMarkdown] = useState('')
  const [activeTab, setActiveTab] = useState<'source' | 'preview'>('source')
  const [dragging, setDragging] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [capabilities, setCapabilities] = useState<ServerCapabilities | null>(null)
  const [dismissedApiNotices, setDismissedApiNotices] = useState<ApiNoticeKey[]>([])
  const [showHackmd, setShowHackmd] = useState(false)
  const [hackmdTitle, setHackmdTitle] = useState('')
  const [hackmdTags, setHackmdTags] = useState('')
  const [hackmdMarkdown, setHackmdMarkdown] = useState('')
  const [useTemplate, setUseTemplate] = useState(true)
  const [hackmdLoading, setHackmdLoading] = useState(false)
  const [hackmdUrl, setHackmdUrl] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    fetch('/api/health', { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error('health check failed')
        return response.json() as Promise<ServerCapabilities>
      })
      .then(setCapabilities)
      .catch((reason) => {
        if (reason instanceof DOMException && reason.name === 'AbortError') return
        setCapabilities(null)
      })
    return () => controller.abort()
  }, [])

  const canConvert = !!file && !loading
  const pluginHelp = options.enable_plugins
    ? capabilities === null
      ? 'プラグインの利用状態をサーバーから確認できませんでした。'
      : !capabilities.plugins_enabled
        ? 'プラグインはサーバー設定で無効です。利用するには ENABLE_PLUGINS=true を設定してサーバーを再起動してください。'
        : capabilities.plugin_count === 0
          ? '導入済みのMarkItDownプラグインがありません。ONにしても追加機能は使われません。'
          : ''
    : ''
  const fileSummary = useMemo(() => file && {
    name: file.name,
    extension: extensionOf(file.name),
    size: formatBytes(file.size),
  }, [file])
  const apiNotices = capabilities ? [
    { key: 'llm' as const, configured: capabilities.llm_configured, name: 'OpenAI API', setting: 'ENABLE_LLM=true と OPENAI_API_KEY' },
    { key: 'azure' as const, configured: capabilities.azure_configured, name: 'Azure API', setting: 'ENABLE_AZURE=true と Azure endpoint' },
    { key: 'hackmd' as const, configured: capabilities.hackmd_configured, name: 'HackMD API', setting: 'HACKMD_API_TOKEN' },
  ].filter((notice) => !notice.configured && !dismissedApiNotices.includes(notice.key)) : []

  const chooseFile = (selected?: File) => {
    if (!selected) return
    setFile(selected)
    setResult(null)
    setEditableMarkdown('')
    setShowHackmd(false)
    setHackmdUrl('')
    setError('')
    setNotice('')
  }

  const onFileInput = (event: ChangeEvent<HTMLInputElement>) => chooseFile(event.target.files?.[0])
  const onDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    setDragging(false)
    chooseFile(event.dataTransfer.files?.[0])
  }

  const update = <K extends keyof Options>(key: K, value: Options[K]) => {
    setOptions((current) => ({ ...current, [key]: value }))
  }

  const convert = async () => {
    if (!file) return
    setLoading(true)
    setError('')
    setNotice('')
    const body = new FormData()
    body.append('file', file)
    body.append('options', JSON.stringify(options))
    try {
      const response = await fetch('/api/convert', { method: 'POST', body })
      if (!response.ok) throw new Error(await errorMessage(response))
      const converted: Result = await response.json()
      setResult(converted)
      setEditableMarkdown(converted.markdown)
      setShowHackmd(false)
      setHackmdUrl('')
      setActiveTab('source')
      setNotice(`変換が完了しました（${converted.elapsed_seconds.toFixed(2)}秒）`)
    } catch (reason) {
      setResult(null)
      setError(reason instanceof Error ? reason.message : '変換中に予期しないエラーが発生しました。')
    } finally {
      setLoading(false)
    }
  }

  const copy = async () => {
    if (!result) return
    try {
      await navigator.clipboard.writeText(editableMarkdown)
      setNotice('Markdownをクリップボードにコピーしました。')
    } catch {
      setError('クリップボードへコピーできませんでした。ブラウザの権限を確認してください。')
    }
  }

  const download = () => {
    if (!result) return
    const url = URL.createObjectURL(new Blob([editableMarkdown], { type: 'text/markdown;charset=utf-8' }))
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = result.output_filename
    anchor.click()
    URL.revokeObjectURL(url)
  }

  const openHackmd = () => {
    if (!result) return
    const title = defaultTitle(result.original_filename)
    setHackmdTitle(title)
    setHackmdTags('')
    setUseTemplate(true)
    setHackmdMarkdown(noteTemplate(title, result.original_filename, editableMarkdown))
    setHackmdUrl('')
    setShowHackmd(true)
    setError('')
    setNotice('')
  }

  const toggleTemplate = (enabled: boolean) => {
    if (!result) return
    setUseTemplate(enabled)
    setHackmdMarkdown(enabled
      ? noteTemplate(hackmdTitle || defaultTitle(result.original_filename), result.original_filename, editableMarkdown)
      : editableMarkdown)
  }

  const sendToHackmd = async () => {
    if (!result || !hackmdTitle.trim() || !hackmdMarkdown.trim()) return
    const confirmed = window.confirm(`「${hackmdTitle.trim()}」を非公開ノートとしてHackMDのpersonal workspaceに作成します。よろしいですか？`)
    if (!confirmed) return

    setHackmdLoading(true)
    setHackmdUrl('')
    setError('')
    setNotice('')
    try {
      const response = await fetch('/api/hackmd/create-note', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          title: hackmdTitle.trim(),
          markdown: hackmdMarkdown,
          tags: hackmdTags.split(',').map((tag) => tag.trim()).filter(Boolean),
        }),
      })
      if (!response.ok) throw new Error(await errorMessage(response))
      const created: HackMDResponse = await response.json()
      setHackmdUrl(created.note_url)
      setNotice('HackMDに非公開ノートを作成しました。')
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'HackMDへの送信中に予期しないエラーが発生しました。')
    } finally {
      setHackmdLoading(false)
    }
  }

  return (
    <main className="app-shell">
      <header className="masthead">
        <h1>Sunny<span>MD</span></h1>
        <div className="local-badge"><i /> ローカルで安全に変換</div>
      </header>

      {apiNotices.length > 0 && (
        <section className="api-notices" aria-label="API設定のお知らせ">
          {apiNotices.map((apiNotice) => (
            <div className="api-notice" key={apiNotice.key} role="status">
              <span aria-hidden="true">i</span>
              <p><strong>{apiNotice.name}は未設定です。</strong> 利用する場合は `.env` に {apiNotice.setting} を設定し、バックエンドを再起動してください。</p>
              <button
                type="button"
                aria-label={`${apiNotice.name}のお知らせを閉じる`}
                onClick={() => setDismissedApiNotices((current) => [...current, apiNotice.key])}
              >×</button>
            </div>
          ))}
        </section>
      )}

      <div className="workspace">
        <aside className="control-panel">
          <section>
            <div className="section-heading"><span>01</span><h2>ファイル</h2></div>
            <div
              className={`drop-zone ${dragging ? 'dragging' : ''}`}
              onDragEnter={(event) => { event.preventDefault(); setDragging(true) }}
              onDragOver={(event) => event.preventDefault()}
              onDragLeave={() => setDragging(false)}
              onDrop={onDrop}
              onClick={() => inputRef.current?.click()}
              role="button"
              tabIndex={0}
              onKeyDown={(event) => { if (event.key === 'Enter' || event.key === ' ') inputRef.current?.click() }}
            >
              <input ref={inputRef} type="file" hidden onChange={onFileInput} />
              <div className="upload-icon">↑</div>
              <strong>{dragging ? 'ここにドロップ' : 'ファイルを選択'}</strong>
              <p>またはドラッグ＆ドロップ</p>
              <small>PDF, Office, CSV, JSON, HTML, 画像, ZIP ほか · 最大100MB</small>
            </div>
            {fileSummary && (
              <div className="file-card">
                <div className="file-type">{fileSummary.extension.replace('.', '').slice(0, 4)}</div>
                <div><strong title={fileSummary.name}>{fileSummary.name}</strong><span>{fileSummary.extension} · {fileSummary.size}</span></div>
                <button aria-label="ファイルを解除" onClick={() => { setFile(null); setResult(null) }}>×</button>
              </div>
            )}
          </section>

          <section>
            <div className="section-heading"><span>02</span><h2>変換オプション</h2></div>
            <div className="option-row">
              <div><label>プラグイン</label><p>導入済み拡張機能を利用</p></div>
              <button className={`switch ${options.enable_plugins ? 'on' : ''}`} onClick={() => update('enable_plugins', !options.enable_plugins)} aria-label="プラグインを切り替え"><i /></button>
            </div>
            {pluginHelp && (
              <div className="option-help" role="status">
                <span aria-hidden="true">?</span>
                <p>{pluginHelp}</p>
              </div>
            )}
            <div className="option-row">
              <div><label>LLM画像説明</label><p>外部APIを利用します</p></div>
              <button className={`switch ${options.use_llm ? 'on' : ''}`} onClick={() => update('use_llm', !options.use_llm)} aria-label="LLM画像説明を切り替え"><i /></button>
            </div>
            {options.use_llm && (
              <div className="nested-fields">
                <label>LLMモデル<input value={options.llm_model} onChange={(e) => update('llm_model', e.target.value)} placeholder="gpt-4o" /></label>
                <label>カスタムプロンプト<textarea value={options.llm_prompt} onChange={(e) => update('llm_prompt', e.target.value)} placeholder="画像を日本語で詳しく説明してください" rows={3} /></label>
                <p className="hint">APIキーはサーバーの.envからのみ読み込みます。</p>
              </div>
            )}
            <details>
              <summary>Azure連携（任意）</summary>
              <div className="nested-fields">
                <div className="option-row"><div><label>Document Intelligence</label><p>サーバー設定のendpointを利用</p></div><button className={`switch ${options.use_docintel ? 'on' : ''}`} onClick={() => update('use_docintel', !options.use_docintel)} aria-label="Document Intelligenceを切り替え"><i /></button></div>
                <div className="option-row"><div><label>Content Understanding</label><p>サーバー設定のendpointを利用</p></div><button className={`switch ${options.use_cu ? 'on' : ''}`} onClick={() => update('use_cu', !options.use_cu)} aria-label="Content Understandingを切り替え"><i /></button></div>
                <label>Analyzer ID<input value={options.cu_analyzer_id} onChange={(e) => update('cu_analyzer_id', e.target.value)} placeholder="任意のAnalyzer ID" /></label>
                <p className="hint">endpointと認証情報はサーバーの.envからのみ読み込みます。</p>
              </div>
            </details>
            <label className="standalone-label">出力ファイル名<input value={options.output_filename} onChange={(e) => update('output_filename', e.target.value)} placeholder="未入力なら元ファイル名.md" /></label>
          </section>

          <button className="convert-button" disabled={!canConvert} onClick={convert}>
            {loading ? <><i className="spinner" /> 変換しています…</> : <>Markdownへ変換 <span>→</span></>}
          </button>
          <p className="privacy-note">ファイルは変換後、サーバーの一時領域から自動削除されます。</p>
        </aside>

        <section className="result-panel">
          <div className="result-toolbar">
            <div className="tabs">
              <button className={activeTab === 'source' ? 'active' : ''} onClick={() => setActiveTab('source')}>Markdown</button>
              <button className={activeTab === 'preview' ? 'active' : ''} onClick={() => setActiveTab('preview')}>プレビュー</button>
            </div>
            <div className="actions">
              <button disabled={!result} onClick={copy}>コピー</button>
              <button disabled={!result} onClick={download}>↓ .md</button>
              <button disabled={!result} onClick={openHackmd}>HackMDに送る</button>
            </div>
          </div>

          {(error || notice) && <div className={`message ${error ? 'error' : 'success'}`}><span>{error ? '!' : '✓'}</span>{error || notice}</div>}
          {result?.warnings.map((warning, index) => <div className="message warning" key={index}><span>!</span>{warning}</div>)}

          {result && showHackmd && (
            <section className="hackmd-panel" aria-label="HackMD送信設定">
              <div className="hackmd-heading">
                <div><p>HACKMD EXPORT</p><h2>新規ノートを作成</h2></div>
                <button className="close-button" onClick={() => setShowHackmd(false)} aria-label="HackMD送信設定を閉じる">×</button>
              </div>
              <div className="hackmd-grid">
                <label>タイトル
                  <input value={hackmdTitle} maxLength={250} onChange={(event) => setHackmdTitle(event.target.value)} />
                </label>
                <label>タグ（カンマ区切り）
                  <input value={hackmdTags} onChange={(event) => setHackmdTags(event.target.value)} placeholder="議事録, プロジェクト" />
                </label>
                <label>送信先
                  <select value="personal" disabled><option value="personal">personal workspace</option><option value="team">team workspace（今後対応）</option></select>
                </label>
                <label className="template-option">
                  <input type="checkbox" checked={useTemplate} onChange={(event) => toggleTemplate(event.target.checked)} />
                  ノートテンプレートを自動挿入
                </label>
              </div>
              <label className="editor-label">送信するMarkdown（送信前に編集できます）
                <textarea className="hackmd-editor" value={hackmdMarkdown} onChange={(event) => setHackmdMarkdown(event.target.value)} spellCheck={false} />
              </label>
              <div className="hackmd-submit-row">
                <p>閲覧・編集は所有者のみに固定され、公開・パーマリンク設定は行いません。</p>
                <button disabled={hackmdLoading || !hackmdTitle.trim() || !hackmdMarkdown.trim()} onClick={sendToHackmd}>
                  {hackmdLoading ? '送信しています…' : '確認してHackMDに作成'}
                </button>
              </div>
              {hackmdUrl && (
                <div className="hackmd-result">
                  <a href={hackmdUrl} target="_blank" rel="noopener noreferrer">{hackmdUrl}</a>
                  <a className="open-hackmd" href={hackmdUrl} target="_blank" rel="noopener noreferrer">HackMDで開く ↗</a>
                </div>
              )}
            </section>
          )}

          <div className={`result-content ${!result ? 'empty' : ''}`}>
            {loading ? (
              <div className="empty-state"><i className="large-spinner" /><h3>ドキュメントを読み取っています</h3><p>大きなファイルは少し時間がかかります。</p></div>
            ) : !result ? (
              <div className="empty-state">
                <div className="document-illustration"><i /><i /><i /></div>
                <h3>変換結果がここに表示されます</h3>
                <p>左側でファイルを選び、変換を開始してください。</p>
              </div>
            ) : activeTab === 'source' ? (
              <textarea className="result-editor" value={editableMarkdown} onChange={(event) => setEditableMarkdown(event.target.value)} spellCheck={false} aria-label="変換後のMarkdown" />
            ) : (
              <article className="markdown-body">
                <ReactMarkdown
                  remarkPlugins={[remarkGfm]}
                  components={{
                    // プレビュー表示だけで外部画像へ通信しない。
                    img: ({ alt }) => <span>[画像: {alt || '説明なし'}]</span>,
                    a: ({ href, children }) => <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>,
                  }}
                >{editableMarkdown}</ReactMarkdown>
              </article>
            )}
          </div>
          <footer className="result-footer">
            <span>{result ? result.original_filename : '待機中'}</span>
            <span>{result ? `${editableMarkdown.length.toLocaleString()} 文字` : 'ローカル変換モード'}</span>
          </footer>
        </section>
      </div>
    </main>
  )
}
