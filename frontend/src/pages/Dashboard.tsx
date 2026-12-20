import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Loader2, RefreshCw, XCircle } from "lucide-react";

type Check = { ok: boolean; detail: string };
type Health = {
  ok: boolean;
  server_time: string;
  timezone: string;
  checks: Record<string, Check>;
};

const LABELS: Record<string, string> = {
  database: "Base de données",
  redis: "File de tâches (Redis)",
  ffmpeg: "FFmpeg",
  worker: "Worker (tâches longues)",
  scheduler: "Planificateur",
};

export default function Dashboard() {
  const [health, setHealth] = useState<Health | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [workerTest, setWorkerTest] = useState<Check | "running" | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const res = await fetch("/api/health");
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setHealth(await res.json());
    } catch (e) {
      setHealth(null);
      setError(`Le backend ne répond pas (${(e as Error).message}).`);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function runWorkerTest() {
    setWorkerTest("running");
    try {
      const res = await fetch("/api/health/worker-test", { method: "POST" });
      setWorkerTest(await res.json());
    } catch (e) {
      setWorkerTest({ ok: false, detail: (e as Error).message });
    }
  }

  return (
    <div className="animate-rise mx-auto max-w-5xl">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight">Tableau de bord</h1>
          <p className="mt-1 text-sm text-ink-500">
            Les statistiques des projets arriveront aux étapes suivantes. Pour l'instant : l'état du système.
          </p>
        </div>
        <button
          onClick={load}
          className="inline-flex items-center gap-2 rounded-lg border border-ink-700 bg-ink-850 px-3.5 py-2 text-sm font-medium hover:border-volt-500"
        >
          <RefreshCw className="size-4" /> Actualiser
        </button>
      </div>

      <section className="mt-6 rounded-xl border border-ink-800 bg-ink-900">
        <div className="flex items-center justify-between border-b border-ink-800 px-5 py-4">
          <h2 className="font-bold">État du système</h2>
          {health && (
            <span
              className={`rounded-full px-2.5 py-1 text-xs font-semibold ${
                health.ok ? "bg-emerald-500/15 text-emerald-300" : "bg-rose-500/15 text-rose-300"
              }`}
            >
              {health.ok ? "Tout fonctionne" : "Problème détecté"}
            </span>
          )}
        </div>

        {error && <p className="px-5 py-4 text-sm text-rose-300">{error}</p>}
        {!health && !error && (
          <p className="flex items-center gap-2 px-5 py-4 text-sm text-ink-300">
            <Loader2 className="size-4 animate-spin" /> Vérification…
          </p>
        )}

        {health && (
          <ul className="divide-y divide-ink-800">
            {Object.entries(health.checks).map(([key, c]) => (
              <li key={key} className="flex items-start gap-3 px-5 py-3.5">
                {c.ok ? (
                  <CheckCircle2 className="mt-0.5 size-5 shrink-0 text-emerald-400" />
                ) : (
                  <XCircle className="mt-0.5 size-5 shrink-0 text-rose-400" />
                )}
                <div className="min-w-0">
                  <div className="text-sm font-semibold">{LABELS[key] ?? key}</div>
                  <div className="truncate font-mono text-xs text-ink-500">{c.detail}</div>
                </div>
              </li>
            ))}
          </ul>
        )}

        {health && (
          <div className="flex flex-wrap items-center gap-3 border-t border-ink-800 px-5 py-4">
            <button
              onClick={runWorkerTest}
              disabled={workerTest === "running"}
              className="inline-flex items-center gap-2 rounded-lg bg-volt-600 px-3.5 py-2 text-sm font-semibold text-white hover:bg-volt-500 disabled:opacity-60"
            >
              {workerTest === "running" && <Loader2 className="size-4 animate-spin" />}
              Tester une tâche en arrière-plan
            </button>
            {workerTest && workerTest !== "running" && (
              <span className={`text-sm ${workerTest.ok ? "text-emerald-300" : "text-rose-300"}`}>
                {workerTest.detail}
              </span>
            )}
            <span className="ml-auto font-mono text-xs text-ink-500">
              Heure serveur : {new Date(health.server_time).toLocaleString("fr-BE", { timeZone: health.timezone })}
            </span>
          </div>
        )}
      </section>
    </div>
  );
}
