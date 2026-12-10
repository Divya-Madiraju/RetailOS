interface PlaceholderProps {
  title: string;
  description: string;
}

export function ModulePlaceholderPage({ title, description }: PlaceholderProps) {
  return (
    <div className="rounded-md border border-slate-200 bg-white p-6">
      <h1 className="text-lg font-semibold text-slate-900">{title}</h1>
      <p className="mt-1 text-sm text-slate-500">{description}</p>
    </div>
  );
}
