export default function SettingsPage() {
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold tracking-tight">Settings</h1>
      <div className="rounded-lg border border-surface-200 bg-white p-5">
        <p className="text-sm text-surface-700">
          Configuration is currently managed through environment variables. A settings
          interface will be introduced as features that require runtime configuration are added.
        </p>
      </div>
    </div>
  );
}
