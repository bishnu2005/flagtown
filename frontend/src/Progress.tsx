export function Progress({ done, total }: { done: number; total: number }) {
  const share = total > 0 ? Math.min(1, done / total) : 0;
  return (
    <div className="progress" role="progressbar" aria-valuemin={0} aria-valuemax={total} aria-valuenow={done}>
      <div className="progress-bar">
        <span style={{ width: `${Math.round(share * 100)}%` }} />
      </div>
      <span className="progress-text">
        {done} of {total} citizens have visited
      </span>
    </div>
  );
}
