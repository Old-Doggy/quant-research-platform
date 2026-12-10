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
