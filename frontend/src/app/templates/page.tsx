import { EmptyState } from "@/components/StateViews";

export default function TemplatesPage() {
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold tracking-tight">Report Templates</h1>
      <EmptyState
        title="No templates configured"
        hint="Template management is available via the API and will be surfaced here."
      />
    </div>
  );
}
