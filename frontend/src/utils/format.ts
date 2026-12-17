/** 通用格式化工具 */

/** ISO 时间字符串 → "YYYY-MM-DD HH:mm"（本地时区）；空值返回 "—" */
export function formatDateTime(iso?: string | null): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const p = (n: number) => n.toString().padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}

/** 秒数 → "1:05" */
export function formatDuration(sec?: number | null): string {
  const s = Number(sec ?? 0)
  if (!Number.isFinite(s) || s <= 0) return '0:00'
  const m = Math.floor(s / 60)
  const r = Math.floor(s % 60)
  return `${m}:${r.toString().padStart(2, '0')}`
}

/** 字节数 → "1.2 MB" */
export function formatBytes(bytes?: number | null): string {
  const b = Number(bytes ?? 0)
  if (!Number.isFinite(b) || b <= 0) return '—'
  if (b < 1024) return `${b} B`
  if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)} KB`
  return `${(b / 1024 / 1024).toFixed(2)} MB`
}

/** 去掉路由查询串，便于比较 */
export function pathOnly(fullPath: string): string {
  const i = fullPath.indexOf('?')
  return i === -1 ? fullPath : fullPath.slice(0, i)
}
