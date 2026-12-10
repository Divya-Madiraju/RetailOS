interface KpiCardProps {
  label: string;
  value: string | number;
  subtext?: string;
  tone?: "default" | "teal" | "amber" | "rose";
}

const TONE_MAP = {
  default: "border-slate-200 bg-white",
  teal: "border-teal-200 bg-white",
  amber: "border-amber-200 bg-amber-50/40",
  rose: "border-rose-200 bg-rose-50/40",
};

export function KpiCard({ label, value, subtext, tone = "default" }: KpiCardProps) {
  return (
    <div className={`rounded-md border px-4 py-3.5 ${TONE_MAP[tone]}`}>
      <div className="text-xs font-medium uppercase tracking-wider text-slate-500">{label}</div>
      <div className="mt-1.5 text-2xl font-semibold tracking-tight text-slate-900 tabular-nums">
        {value}
      </div>
      {subtext && <div className="mt-1 text-xs text-slate-500">{subtext}</div>}
    </div>
  );
}
