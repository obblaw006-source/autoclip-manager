import { Hammer } from "lucide-react";

export default function Upcoming({ title, step }: { title: string; step: number }) {
  return (
    <div className="animate-rise mx-auto max-w-5xl">
      <h1 className="text-2xl font-extrabold tracking-tight">{title}</h1>
      <div className="mt-6 flex items-center gap-4 rounded-xl border border-dashed border-ink-700 bg-ink-900 p-6">
        <Hammer className="size-6 shrink-0 text-volt-400" />
        <p className="text-sm text-ink-300">
          Cette page sera développée à l'<strong className="text-ink-100">étape {step}</strong>.
        </p>
      </div>
    </div>
  );
}
