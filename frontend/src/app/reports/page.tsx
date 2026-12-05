import { EmptyState } from "@/components/StateViews";

export default function ReportsPage() {
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold tracking-tight">Reports</h1>
      <EmptyState
        title="No reports generated yet"
        hint="Automated DOCX report generation is a deferred milestone."
      />
    </div>
  );
}
