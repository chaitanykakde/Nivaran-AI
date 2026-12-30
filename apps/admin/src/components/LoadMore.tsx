export default function LoadMore({ shown, total, loading, more, error }: {
  shown: number; total?: number; loading: boolean; more?: () => void; error?: string
}) {
  if (total == null || total === 0) return null
  return <div className="flex flex-wrap items-center justify-center gap-3 py-4 text-sm">
    <span role="status" className="opacity-75">Showing {shown} of {total}</span>
    {more && <button type="button" className="btn-ghost" disabled={loading} onClick={more}>
      {loading ? 'Loading…' : error ? 'Retry load more' : 'Load more'}
    </button>}
    {error && <span role="alert">{error}</span>}
  </div>
}
