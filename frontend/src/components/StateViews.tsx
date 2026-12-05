export function LoadingView({ label = "Loading..." }: { label?: string }) {
  return (
    <div className="flex items-center justify-center p-12 text-sm text-surface-700">
      <div className="flex items-center gap-3">
        <span className="h-4 w-4 animate-spin rounded-full border-2 border-surface-300 border-t-surface-900" />
        {label}
      </div>
    </div>
  );
}

export function EmptyState({ title, hint }: { title: string; hint?: string }) {
  return (
    <div className="rounded-lg border border-dashed border-surface-300 bg-white p-12 text-center">
      <p className="font-medium text-surface-900">{title}</p>
      {hint ? <p className="mt-1 text-sm text-surface-700">{hint}</p> : null}
    </div>
  );
}

export function ErrorState({ message }: { message: string }) {
  return (
    <div className="rounded-lg border border-red-200 bg-red-50 p-6">
      <p className="font-medium text-red-800">Something went wrong</p>
      <p className="mt-1 text-sm text-red-700">{message}</p>
    </div>
  );
}
