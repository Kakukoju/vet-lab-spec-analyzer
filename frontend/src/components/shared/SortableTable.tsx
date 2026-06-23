import { useState, useMemo } from 'react';
import type { SortOrder } from '../../types';

// =============================================================================
// Types
// =============================================================================

export interface ColumnDef<T> {
  /** Unique key for the column */
  key: string;
  /** Display header text */
  header: string;
  /** Whether this column is sortable */
  sortable?: boolean;
  /** Custom cell renderer */
  render?: (row: T) => React.ReactNode;
  /** Accessor function to get the raw value for sorting */
  accessor?: (row: T) => string | number | null;
  /** Text alignment */
  align?: 'left' | 'center' | 'right';
}

interface SortableTableProps<T> {
  /** Column definitions */
  columns: ColumnDef<T>[];
  /** Row data */
  data: T[];
  /** Unique key extractor for each row */
  getRowKey: (row: T, index: number) => string | number;
  /** Optional external sort control */
  onSort?: (key: string, order: SortOrder) => void;
  /** Optional: disable client-side sorting (when server handles it) */
  serverSideSort?: boolean;
  /** Optional caption for accessibility */
  caption?: string;
  /** Optional className */
  className?: string;
}

// =============================================================================
// Component
// =============================================================================

/**
 * A generic sortable table component with accessible column headers.
 * Supports both client-side and server-side sorting.
 */
export function SortableTable<T>({
  columns,
  data,
  getRowKey,
  onSort,
  serverSideSort = false,
  caption,
  className,
}: SortableTableProps<T>) {
  const [sortKey, setSortKey] = useState<string | null>(null);
  const [sortOrder, setSortOrder] = useState<SortOrder>('asc');

  const handleSort = (key: string) => {
    const newOrder: SortOrder =
      sortKey === key && sortOrder === 'asc' ? 'desc' : 'asc';
    setSortKey(key);
    setSortOrder(newOrder);

    if (onSort) {
      onSort(key, newOrder);
    }
  };

  const sortedData = useMemo(() => {
    if (serverSideSort || !sortKey) {
      return data;
    }

    const col = columns.find((c) => c.key === sortKey);
    if (!col?.accessor) {
      return data;
    }

    return [...data].sort((a, b) => {
      const aVal = col.accessor!(a);
      const bVal = col.accessor!(b);

      if (aVal === null && bVal === null) return 0;
      if (aVal === null) return 1;
      if (bVal === null) return -1;

      let comparison: number;
      if (typeof aVal === 'number' && typeof bVal === 'number') {
        comparison = aVal - bVal;
      } else {
        comparison = String(aVal).localeCompare(String(bVal));
      }

      return sortOrder === 'asc' ? comparison : -comparison;
    });
  }, [data, sortKey, sortOrder, serverSideSort, columns]);

  return (
    <div className={`sortable-table-wrapper ${className || ''}`} style={{ overflowX: 'auto' }}>
      <table className="skyla-table">
        {caption && <caption style={{ textAlign: 'left', marginBottom: '0.5rem', fontWeight: 600 }}>{caption}</caption>}
        <thead>
          <tr>
            {columns.map((col) => (
              <th
                key={col.key}
                scope="col"
                aria-sort={
                  sortKey === col.key
                    ? sortOrder === 'asc'
                      ? 'ascending'
                      : 'descending'
                    : undefined
                }
                onClick={col.sortable ? () => handleSort(col.key) : undefined}
                style={{
                  textAlign: (col.align || 'left') as React.CSSProperties['textAlign'],
                  cursor: col.sortable ? 'pointer' : 'default',
                  userSelect: col.sortable ? 'none' : undefined,
                  whiteSpace: 'nowrap',
                }}
              >
                {col.header}
                {col.sortable && (
                  <span
                    aria-hidden="true"
                    style={{ marginLeft: '0.375rem', opacity: sortKey === col.key ? 1 : 0.3 }}
                  >
                    {sortKey === col.key
                      ? sortOrder === 'asc'
                        ? '▲'
                        : '▼'
                      : '⇅'}
                  </span>
                )}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {sortedData.map((row, idx) => (
            <tr key={getRowKey(row, idx)}>
              {columns.map((col) => (
                <td
                  key={col.key}
                  style={{
                    textAlign: (col.align || 'left') as React.CSSProperties['textAlign'],
                  }}
                >
                  {col.render
                    ? col.render(row)
                    : col.accessor
                      ? String(col.accessor(row) ?? '—')
                      : '—'}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default SortableTable;
