import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { get } from '../../app/api'
import { Drawer } from '../run/Drawer'
import { Button } from '../../components/ui/Button'
import styles from './Data.module.css'

export type ImportPreview = {
  filename: string; fields: string[]; rows: Record<string, unknown>[]; symbols: string[]
  quality: Record<string, unknown>; can_import: boolean; reason: string | null; raw_rows: number
  manifest: { start_date: string | null; end_date: string | null; row_count: number; symbol_count: number }
}
type Ticket = ImportPreview & { token: string }
type Registered = { dataset_id: string; version: string; rows: number; symbols: number }
const formats = /\.(csv|xlsx|xls|parquet)$/i
const issues: Record<string, string> = {
  missing_session_cells: '缺失标的日', duplicate_key_rows: '重复主键行', missing_required_value_rows: '必需值缺失',
  invalid_activity_rows: '异常量额', invalid_ohlc_rows: 'OHLC 异常', non_monotonic_rows: '日期次序异常',
  non_positive_close_rows: '非正收盘价', invalid_price_rows: '无效价格', missing_columns: '缺少字段',
}

export async function datasetPost<T>(path: string, body: object): Promise<T> {
  const upload = body instanceof FormData
  const response = await fetch(`/api/datasets${path}`, {
    method: 'POST', headers: upload ? undefined : { 'Content-Type': 'application/json' },
    body: upload ? body : JSON.stringify(body),
  })
  const result = await response.json()
  if (!response.ok) throw new Error(result.error?.message ?? '数据请求失败。')
  return result as T
}

export function ImportRows({ preview }: { preview: ImportPreview }) {
  return <>
    <p>{preview.manifest.start_date ?? '—'} 至 {preview.manifest.end_date ?? '—'} · {preview.manifest.row_count.toLocaleString('zh-CN')} 行 · {preview.manifest.symbol_count} 标的</p>
    <p className={styles.importWrap}>字段 {preview.fields.join('、') || '—'}</p>
    {preview.symbols.length > 0 && <p className={styles.importWrap}>标的 {preview.symbols.slice(0, 20).join('、')}{preview.symbols.length > 20 && ' 等'}</p>}
    <p>质量 {String(preview.quality.status ?? '未生成')}</p>
    {Object.entries(issues).map(([key, label]) => {
      const value = preview.quality[key]
      return typeof value === 'number' && value > 0 ? <p key={key}>{label} {value}</p> :
        Array.isArray(value) && value.length ? <p key={key}>{label} {value.join('、')}</p> : null
    })}
    {preview.reason && <p role="alert">{preview.reason}</p>}
    {preview.rows.length > 0 && <div className={styles.importTable} role="region" aria-label="预览表格滚动区" tabIndex={0}>
      <table aria-label="行情预览"><caption>前 {preview.rows.length} 行</caption>
        <thead><tr>{preview.fields.map(field => <th key={field} scope="col">{field}</th>)}</tr></thead>
        <tbody>{preview.rows.map((row, index) => <tr key={index}>
          {preview.fields.map(field => <td key={field} title={row[field] == null ? undefined : String(row[field])}>{row[field] == null ? '—' : String(row[field])}</td>)}
        </tr>)}</tbody>
      </table>
    </div>}
  </>
}

export function DataImport({ onSelect }: { onSelect: (id: string, version: string) => void }) {
  const [step, setStep] = useState<'upload' | 'preview' | 'register' | 'success' | null>(null)
  const [file, setFile] = useState<File | null>(null)
  const [fileError, setFileError] = useState('')
  const [datasetId, setDatasetId] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [license, setLicense] = useState('')
  const cache = useQueryClient()
  const capability = useQuery({ queryKey: ['data-import-status'], queryFn: () => get<{enabled: boolean; max_bytes: number}>('/datasets/import/status') })
  const preview = useMutation({
    mutationFn: (upload: File) => {
      const body = new FormData()
      body.set('file', upload)
      return datasetPost<Ticket>('/import/preview', body)
    },
    onSuccess: ticket => {
      const name = ticket.filename.replace(formats, '')
      setDatasetId(name.replace(/[^a-zA-Z0-9._-]+/g, '-').replace(/^[^a-zA-Z0-9]+|\.+$/g, '').slice(0, 128))
      setDisplayName(name.slice(0, 128))
      setStep('preview')
    },
  })
  const register = useMutation({
    mutationFn: () => datasetPost<Registered>('/import/register', {
      token: preview.data?.token, dataset_id: datasetId, display_name: displayName, license_note: license,
    }),
    onSuccess: async () => {
      setStep('success')
      await Promise.all([cache.invalidateQueries({ queryKey: ['datasets'] }), cache.invalidateQueries({ queryKey: ['dataset-versions'] })])
    },
  })
  const busy = preview.isPending || register.isPending
  const choose = (selected?: File) => {
    preview.reset()
    setFile(null)
    setFileError('')
    if (!selected) return
    if (!formats.test(selected.name)) setFileError('请选择 CSV、XLSX、XLS 或 Parquet 文件。')
    else if (selected.size > (capability.data?.max_bytes ?? 0)) setFileError('文件不能超过 100 MB。')
    else setFile(selected)
  }
  return <>
    <Button disabled={!capability.data?.enabled}
      title={capability.data?.enabled === false ? '当前模式禁止导入' : undefined}
      onClick={() => { choose(); register.reset(); setLicense(''); setStep('upload') }}>导入数据</Button>
    <Drawer title={step ? '导入数据' : null} description="上传本地日线行情，检查质量后登记新版本。"
      onClose={() => { if (!busy) setStep(null) }}>
      <div className={styles.importFlow}>
        {step === 'upload' && <>
          <h3>1 / 3 上传文件</h3>
          <label className={styles.importDrop} onDragOver={event => event.preventDefault()} onDrop={event => {
            event.preventDefault()
            if (!busy) choose(event.dataTransfer.files[0])
          }}>选择行情文件或拖到此处
            <input type="file" accept=".csv,.xlsx,.xls,.parquet" disabled={busy}
              onChange={event => choose(event.target.files?.[0])} />
          </label>
          <p>CSV、Excel 或 Parquet · 最大 100 MB</p>
          {file && <p className={styles.importWrap}>{file.name} · {file.size.toLocaleString('zh-CN')} 字节</p>}
          <div className={styles.importActions}><Button disabled={!file || busy}
            onClick={() => file && preview.mutate(file)}>{busy ? '正在预览…' : '上传并预览'}</Button></div>
        </>}
        {step === 'preview' && preview.data && <>
          <h3>2 / 3 预览与质量</h3>
          <ImportRows preview={preview.data} />
          <div className={styles.importActions}>
            <Button onClick={() => { choose(); setStep('upload') }}>更换文件</Button>
            <Button disabled={!preview.data.can_import} onClick={() => setStep('register')}>下一步</Button>
          </div>
        </>}
        {step === 'register' && <form className={styles.importFlow} onSubmit={event => { event.preventDefault(); register.mutate() }}>
          <h3>3 / 3 登记版本</h3>
          <label>数据集 ID<input required pattern="[A-Za-z0-9][A-Za-z0-9._\x2d]{0,127}" maxLength={128} value={datasetId}
            disabled={busy} onChange={event => setDatasetId(event.target.value)} /></label>
          <label>显示名称<input required maxLength={128} value={displayName} disabled={busy} onChange={event => setDisplayName(event.target.value)} /></label>
          <label>许可说明<textarea required maxLength={512} value={license} disabled={busy} onChange={event => setLicense(event.target.value)} /></label>
          <div className={styles.importActions}>
            <Button disabled={busy} onClick={() => { register.reset(); setStep('preview') }}>返回预览</Button>
            <Button variant="primary" type="submit" disabled={busy}>{busy ? '正在登记…' : '登记数据版本'}</Button>
          </div>
        </form>}
        {step === 'success' && register.data && <>
          <h3>版本已登记</h3>
          <p className={styles.importWrap}>{register.data.dataset_id} / {register.data.version}</p>
          <p>{register.data.rows} 行 · {register.data.symbols} 标的</p>
          <div className={styles.importActions}><Button onClick={() => {
            if (!register.data) return
            onSelect(register.data.dataset_id, register.data.version)
            setStep(null)
          }}>查看数据</Button></div>
        </>}
        {(fileError || preview.error || register.error) && <p role="alert">{fileError || preview.error?.message || register.error?.message}</p>}
      </div>
    </Drawer>
  </>
}
