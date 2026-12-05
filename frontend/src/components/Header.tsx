export function Header() {
  return (
    <header className="sticky top-0 z-30 flex h-16 items-center border-b border-surface-200 bg-white px-6">
      <div className="flex flex-1 items-center justify-between">
        <div className="lg:hidden text-lg font-semibold">CTI Platform</div>
        <div className="hidden lg:block" />
        <div className="text-sm text-surface-700">Threat Intelligence</div>
      </div>
    </header>
  );
}
