import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router";
import { CalendarClock, CheckCircle2, Clapperboard, Film, Loader2, RefreshCw, Send, UploadCloud, UserCircle2, XCircle } from "lucide-react";
import type { DashboardData } from "../api";
import { api, fmtWhen } from "../api";
import { Alert, Card, PubStatusBadge } from "../components/ui";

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

function SystemHealth() {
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
    <div>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <h2 className="text-lg font-bold">État du système</h2>
        <button
          onClick={load}
          className="inline-flex items-center gap-2 rounded-lg border border-ink-700 bg-ink-850 px-3.5 py-2 text-sm font-medium hover:border-volt-500"
        >
          <RefreshCw className="size-4" /> Actualiser
        </button>
      </div>

      <section className="mt-3 rounded-xl border border-ink-800 bg-ink-900">
        <div className="flex items-center justify-between border-b border-ink-800 px-5 py-4">
          <h3 className="font-bold">Services</h3>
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

function Stat({ icon: Icon, label, value, to }: { icon: typeof Film; label: string; value: number; to: string }) {
  return (
    <Link to={to} className="rounded-xl border border-ink-800 bg-ink-900 p-4 transition-colors hover:border-volt-500">
      <Icon className="size-5 text-volt-400" />
      <div className="mt-2 text-3xl font-extrabold">{value}</div>
      <div className="text-xs text-ink-500">{label}</div>
    </Link>
  );
}

export default function Dashboard() {
  const [d, setD] = useState<DashboardData | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const load = () => api.dashboard().then(setD).catch((e) => setError(e.message));
    load();
    const t = setInterval(load, 10000);
    return () => clearInterval(t);
  }, []);
  const next = d?.next[0];

  return (
    <div className="animate-rise mx-auto max-w-5xl space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight">Tableau de bord</h1>
        <p className="mt-1 text-sm text-ink-500">Vue d'ensemble de tes vidéos, clips et publications TikTok.</p>
      </div>
      {error && <Alert>{error}</Alert>}
      {!d && !error && <Loader2 className="size-6 animate-spin text-ink-500" />}
      {d && (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
            <Stat icon={UploadCloud} label="Vidéos importées" value={d.videos_imported} to="/dossiers" />
            <Stat icon={Film} label="Clips générés" value={d.clips_total} to="/clips" />
            <Stat icon={CheckCircle2} label="Clips publiés" value={d.clips_published} to="/publications" />
            <Stat icon={CalendarClock} label="Clips programmés" value={d.clips_scheduled} to="/calendrier" />
            <Stat icon={XCircle} label="Échecs de publication" value={d.publications_failed} to="/publications" />
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <Card className="p-5">
              <h2 className="flex items-center gap-2 font-bold"><Send className="size-5 text-volt-400" /> Prochaine publication</h2>
              {d.queue_paused && <div className="mt-2"><Alert kind="warn">La file de publication est en pause.</Alert></div>}
              {d.in_flight.map((p) => (
                <div key={p.id} className="mt-3 flex items-center justify-between gap-2 text-sm">
                  <span className="truncate font-semibold">{p.clip.name}</span>
                  <PubStatusBadge status={p.status} />
                </div>
              ))}
              {next ? (
                <div className="mt-3 flex items-center gap-3">
                  {next.clip.thumb_url && <img src={next.clip.thumb_url} alt="" className="h-16 w-9 rounded bg-black object-contain" />}
                  <div className="min-w-0">
                    <div className="truncate font-semibold">{next.clip.name}</div>
                    <div className="truncate text-xs text-ink-500">{next.folder.name}</div>
                    <div className="text-sm text-volt-300">{fmtWhen(next.scheduled_at)}</div>
                  </div>
                </div>
              ) : (
                <p className="mt-3 text-sm text-ink-500">Aucune publication programmée.</p>
              )}
              {d.next.length > 1 && (
                <ul className="mt-3 space-y-1 border-t border-ink-800 pt-3 text-xs text-ink-300">
                  {d.next.slice(1).map((p) => (
                    <li key={p.id} className="flex justify-between gap-2"><span className="truncate">{p.clip.name}</span><span>{fmtWhen(p.scheduled_at)}</span></li>
                  ))}
                </ul>
              )}
            </Card>

            <Card className="p-5">
              <h2 className="flex items-center gap-2 font-bold"><UserCircle2 className="size-5 text-volt-400" /> Connexion TikTok</h2>
              {d.tiktok.connected ? (
                <div className="mt-3 flex items-center gap-3">
                  {d.tiktok.avatar_url && <img src={d.tiktok.avatar_url} alt="" className="size-10 rounded-full" />}
                  <div>
                    <div className="font-semibold">{d.tiktok.display_name}</div>
                    <div className="text-xs text-emerald-300">Connecté · @{d.tiktok.username}</div>
                  </div>
                </div>
              ) : (
                <p className="mt-3 text-sm text-ink-300">Non connecté. <Link to="/tiktok" className="text-volt-300 underline">Connecter mon compte</Link></p>
              )}
              {d.tiktok.last_error && <div className="mt-3"><Alert kind="warn">{d.tiktok.last_error}</Alert></div>}
              {d.recent.length > 0 && (
                <ul className="mt-4 space-y-1.5 border-t border-ink-800 pt-3 text-xs">
                  {d.recent.map((p) => (
                    <li key={p.id} className="flex items-center justify-between gap-2"><span className="truncate">{p.clip.name}</span><PubStatusBadge status={p.status} /></li>
                  ))}
                </ul>
              )}
            </Card>
          </div>

          {d.videos_processing > 0 && (
            <Alert kind="info">
              <Clapperboard className="mr-1 inline size-4" /> {d.videos_processing} vidéo(s) en cours de découpage. <Link to="/clips" className="underline">Voir</Link>
            </Alert>
          )}
        </>
      )}
      <SystemHealth />
    </div>
  );
}
