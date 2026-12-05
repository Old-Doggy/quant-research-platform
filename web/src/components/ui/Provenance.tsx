import styles from './ui.module.css'

type Fields = Record<string, unknown>
const sections = [
  ['run', '运行'], ['dataset', '数据'], ['parameters', '参数'], ['engine', '引擎'], ['artifacts', '产物'],
] as const
type Section = typeof sections[number][0]

function Value({ value }: { value: unknown }) {
  if (value == null) return '—'
  if (Array.isArray(value)) return <ul className={styles.provenanceList}>
    {value.map((item, index) => <li key={index}><Value value={item} /></li>)}
  </ul>
  if (typeof value === 'object') return <FieldsList fields={value as Fields} />
  if (typeof value === 'boolean') return value ? '是' : '否'
  return String(value)
}

function FieldsList({ fields }: { fields: Fields }) {
  return <dl>{Object.entries(fields).map(([name, value]) => <div key={name}>
    <dt>{name}</dt><dd><Value value={value} /></dd>
  </div>)}</dl>
}

export function Provenance({ sections: data }: { sections: Partial<Record<Section, Fields | Fields[]>> }) {
  return <div className={styles.provenance} aria-label="研究溯源">
    {sections.map(([key, label]) => {
      const value = data[key]
      const present = value && Object.keys(value).length > 0
      return <details key={key} open={key === 'run' ? true : undefined}>
        <summary>{label}</summary>
        {present ? <Value value={value} /> : <p className={styles.note}>未记录</p>}
      </details>
    })}
  </div>
}
