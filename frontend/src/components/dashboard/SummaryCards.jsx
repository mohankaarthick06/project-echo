import { BrainCircuit, Compass, FileText, Lightbulb } from "lucide-react";

export default function SummaryCards({
  totalDocuments,
  totalMemories,
  totalDecisions,
  totalConnections,
}) {
  const cards = [
    {
      label: "Total Documents",
      value: totalDocuments,
      icon: FileText,
      accent: "text-blue-400 bg-blue-500/10 border-blue-500/25",
    },
    {
      label: "Knowledge Records",
      value: totalMemories,
      icon: BrainCircuit,
      accent: "text-indigo-400 bg-indigo-500/10 border-indigo-500/25",
    },
    {
      label: "Decisions Extracted",
      value: totalDecisions,
      icon: Lightbulb,
      accent: "text-amber-400 bg-amber-500/10 border-amber-500/25",
    },
    {
      label: "Historical Connections",
      value: totalConnections,
      icon: Compass,
      accent: "text-emerald-400 bg-emerald-500/10 border-emerald-500/25",
    },
  ];

  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {cards.map(({ label, value, icon: Icon, accent }) => (
        <div key={label} className="echo-card p-5 transition hover:border-slate-700">
          <div className="flex items-center justify-between">
            <p className="text-xs font-medium text-slate-400">{label}</p>
            <div className={`flex h-9 w-9 items-center justify-center rounded-lg border ${accent}`}>
              <Icon className="h-4 w-4" />
            </div>
          </div>
          <p className="mt-3 text-2xl font-semibold tracking-tight text-slate-100">
            {value === null || value === undefined ? "—" : value}
          </p>
        </div>
      ))}
    </div>
  );
}
