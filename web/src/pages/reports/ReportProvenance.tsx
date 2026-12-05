import styles from './Report.module.css'

const titles: Record<string, string> = {
  dataset_id: '数据集', version: '版本', as_of: '截至', symbols: '标的', bar_period: '周期', price_mode: '价格口径',
}
function Fields({ fields }: { fields: Record<string, unknown> }) {
  const entries = Object.entries(fields).filter(([, value]) => value != null)
  return entries.length ? <dl>{entries.map(([key, value]) =>
    <div key={key}><dt>{titles[key] ?? key}</dt><dd>{Array.isArray(value) ? value.join('、') : String(value)}</dd></div>
  )}</dl> : <p>未提供</p>
}

export function ReportProvenance({ data }: { data: Record<string, unknown> }) {
  const dataset = data.dataset as Record<string, unknown> | undefined
  const manifest = data.manifest as Record<string, unknown> | undefined
  const artifacts = Array.isArray(data.artifacts) ? data.artifacts : []
  return <div className={styles.provenance}>
    <details><summary>数据</summary><Fields fields={dataset ?? {}} /></details>
    <details><summary>哈希</summary><Fields fields={{
      参数哈希: data.params_hash, 数据哈希: data.data_hash, 引擎哈希: data.engine_hash,
    }} /></details>
    <details><summary>产物</summary>{artifacts.length ? <ul>{artifacts.map((item, index) =>
      <li key={item.id ?? index}><strong>{item.id ?? '—'}</strong><Fields fields={{
        字节数: item.bytes, 相对路径: item.path, SHA256: item.sha256,
      }} /></li>
    )}</ul> : <p>未提供</p>}</details>
    <details><summary>校验</summary><Fields fields={{
      清单校验和: data.manifest_checksum, 披露级别: manifest?.disclosure, 复现说明: manifest?.reproducibility,
    }} /></details>
  </div>
}
