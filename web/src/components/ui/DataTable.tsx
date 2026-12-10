import { useState } from 'react'
import {
  flexRender, getCoreRowModel, getPaginationRowModel, getSortedRowModel, useReactTable,
} from '@tanstack/react-table'
import type { ColumnDef, SortingState } from '@tanstack/react-table'
import { ArrowDown, ArrowUp, ArrowUpDown } from 'lucide-react'
import { Button } from './Button'
import { EmptyState } from './States'
import styles from './ui.module.css'

type Props<T, V> = {
  rows: T[]
  columns: ColumnDef<T, V>[]
  label: string
  numericColumns?: readonly string[]
  pageSize?: number
}

export function DataTable<T, V = unknown>({ rows, columns, label, numericColumns = [], pageSize = 25 }: Props<T, V>) {
  const [sorting, setSorting] = useState<SortingState>([])
  // oxlint-disable-next-line react/incompatible-library -- TanStack Table is used directly and its model is never memoized by React Compiler.
  const table = useReactTable({
    data: rows, columns, state: { sorting }, onSortingChange: setSorting,
    initialState: { pagination: { pageSize } }, enableMultiSort: false,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
  })
  if (!rows.length) return <EmptyState title="暂无记录" description={label} />

  return <div>
    <p className={styles.tableHint}>表格可左右滑动</p>
    <div className={styles.tableWrap} tabIndex={0} role="region" aria-label={label}>
      <table className={styles.table}>
        <caption className="sr-only">{label}</caption>
        <thead>{table.getHeaderGroups().map(group => <tr key={group.id}>
          {group.headers.map(header => {
            const order = header.column.getIsSorted()
            const SortIcon = order === 'asc' ? ArrowUp : order === 'desc' ? ArrowDown : ArrowUpDown
            const title = flexRender(header.column.columnDef.header, header.getContext())
            return <th key={header.id} colSpan={header.colSpan} scope={header.colSpan > 1 ? 'colgroup' : 'col'}
              aria-sort={order === 'asc' ? 'ascending' : order === 'desc' ? 'descending' : undefined}
              data-numeric={numericColumns.includes(header.column.id)}>
              {header.isPlaceholder ? null : header.column.getCanSort() ?
                <Button variant="ghost" className={styles.sortButton} onClick={header.column.getToggleSortingHandler()}>
                  {title}<SortIcon size={14} aria-hidden="true" />
                </Button> : title}
            </th>
          })}
        </tr>)}</thead>
        <tbody>{table.getRowModel().rows.map(row => <tr key={row.id}>
          {row.getVisibleCells().map(cell => <td key={cell.id} data-numeric={numericColumns.includes(cell.column.id)}>
            {flexRender(cell.column.columnDef.cell, cell.getContext()) ?? '—'}
          </td>)}
        </tr>)}</tbody>
      </table>
    </div>
    {table.getPageCount() > 1 && <div className={styles.tableFooter} aria-label="表格分页">
      <Button disabled={!table.getCanPreviousPage()} onClick={() => table.previousPage()}>上一页</Button>
      <span aria-live="polite">{table.getState().pagination.pageIndex + 1} / {table.getPageCount()} 页 · 共 {rows.length} 条</span>
      <Button disabled={!table.getCanNextPage()} onClick={() => table.nextPage()}>下一页</Button>
    </div>}
  </div>
}
