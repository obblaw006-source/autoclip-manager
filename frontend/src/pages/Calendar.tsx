import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router";
import { ChevronLeft, ChevronRight, Loader2 } from "lucide-react";
import type { Publication } from "../api";
import { api, brusselsInput, PUB_STATUS_LABEL } from "../api";
import { Alert, Button, PageTitle, PubStatusBadge } from "../components/ui";
import { EditPublicationModal } from "./Publications";

const WEEK = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"];
const DOT: Record<string, string> = {
  scheduled: "bg-amber-400",
  publishing: "bg-fuchsia-400",
  processing: "bg-fuchsia-400",
  published: "bg-emerald-400",
  inbox: "bg-teal-400",
  failed: "bg-rose-400",
};

const pad = (n: number) => String(n).padStart(2, "0");
const iso = (y: number, m: number, d: number) => `${y}-${pad(m + 1)}-${pad(d)}`;

export default function Calendar() {
  const todayStr = brusselsInput(new Date()).slice(0, 10);
  const [month, setMonth] = useState(() => ({ y: Number(todayStr.slice(0, 4)), m: Number(todayStr.slice(5, 7)) - 1 }));
  const [items, setItems] = useState<Publication[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [day, setDay] = useState<string>(todayStr);
  const [editing, setEditing] = useState<Publication | null>(null);

  const days = useMemo(() => {
    const first = new Date(Date.UTC(month.y, month.m, 1));
    const offset = (first.getUTCDay() + 6) % 7; // lundi = 0
    const count = new Date(Date.UTC(month.y, month.m + 1, 0)).getUTCDate();
    return { offset, count };
  }, [month]);

  const load = useCallback(async () => {
    try {
      const list = await api.publications({ start: iso(month.y, month.m, 1), end: iso(month.y, month.m, days.count) });
      setItems(list.filter((p) => p.status !== "canceled"));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [month, days.count]);

  useEffect(() => {
    load();
    const t = setInterval(load, 10000);
    return () => clearInterval(t);
  }, [load]);

  const byDay = useMemo(() => {
    const map: Record<string, Publication[]> = {};
    for (const p of items ?? []) (map[p.scheduled_local.slice(0, 10)] ??= []).push(p);
    return map;
  }, [items]);

  const move = (delta: number) =>
    setMonth(({ y, m }) => {
      const d = new Date(Date.UTC(y, m + delta, 1));
      return { y: d.getUTCFullYear(), m: d.getUTCMonth() };
    });

  const title = new Date(Date.UTC(month.y, month.m, 1)).toLocaleDateString("fr-BE", { month: "long", year: "numeric", timeZone: "UTC" });
  const list = byDay[day] ?? [];

  return (
    <div className="animate-rise mx-auto max-w-6xl space-y-5">
      <PageTitle title="Calendrier" subtitle="Heure de Bruxelles. Pour programmer : bouton « Planifier » sur un clip, ou sélection de plusieurs clips dans Mes clips.">
        <Link to="/clips" className="inline-flex items-center rounded-lg bg-volt-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-volt-500">Programmer des clips</Link>
      </PageTitle>
      {error && <Alert>{error}</Alert>}

      <div className="grid gap-5 lg:grid-cols-[1fr_340px]">
        <div className="rounded-xl border border-ink-800 bg-ink-900 p-4">
          <div className="mb-3 flex items-center justify-between">
            <Button small variant="ghost" onClick={() => move(-1)} title="Mois précédent"><ChevronLeft className="size-4" /></Button>
            <div className="font-bold capitalize">{title}</div>
            <Button small variant="ghost" onClick={() => move(1)} title="Mois suivant"><ChevronRight className="size-4" /></Button>
          </div>
          <div className="grid grid-cols-7 gap-1 text-center text-xs font-semibold text-ink-500">
            {WEEK.map((w) => <div key={w} className="py-1">{w}</div>)}
          </div>
          <div className="grid grid-cols-7 gap-1">
            {Array.from({ length: days.offset }, (_, i) => <div key={`e${i}`} />)}
            {Array.from({ length: days.count }, (_, i) => {
              const d = iso(month.y, month.m, i + 1);
              const pubs = byDay[d] ?? [];
              return (
                <button
                  key={d}
                  onClick={() => setDay(d)}
                  className={`flex min-h-20 flex-col rounded-lg border p-1.5 text-left transition-colors ${
                    d === day ? "border-volt-500 bg-volt-600/10" : "border-ink-800 hover:border-ink-700"
                  } ${d < todayStr ? "opacity-60" : ""}`}
                >
                  <span className={`text-xs font-semibold ${d === todayStr ? "text-volt-300" : ""}`}>{i + 1}</span>
                  <span className="mt-1 space-y-0.5">
                    {pubs.slice(0, 3).map((p) => (
                      <span key={p.id} className="flex items-center gap-1 truncate text-[10px] text-ink-300">
                        <span className={`size-1.5 shrink-0 rounded-full ${DOT[p.status]}`} />
                        {p.scheduled_local.slice(11)} {p.clip.name}
                      </span>
                    ))}
                    {pubs.length > 3 && <span className="text-[10px] text-ink-500">+{pubs.length - 3}</span>}
                  </span>
                </button>
              );
            })}
          </div>
          <div className="mt-3 flex flex-wrap gap-3 text-xs text-ink-500">
            {(["scheduled", "processing", "published", "inbox", "failed"] as const).map((s) => (
              <span key={s} className="inline-flex items-center gap-1"><span className={`size-2 rounded-full ${DOT[s]}`} /> {PUB_STATUS_LABEL[s]}</span>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-ink-800 bg-ink-900 p-4">
          <div className="mb-3 font-bold">
            {new Date(`${day}T12:00:00Z`).toLocaleDateString("fr-BE", { weekday: "long", day: "numeric", month: "long", timeZone: "UTC" })}
          </div>
          {!items && <Loader2 className="size-5 animate-spin text-ink-500" />}
          {items && list.length === 0 && <p className="text-sm text-ink-500">Aucune publication ce jour-là.</p>}
          <ul className="space-y-2">
            {list.map((p) => (
              <li key={p.id} className="rounded-lg border border-ink-800 p-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-sm">{p.scheduled_local.slice(11)}</span>
                  <PubStatusBadge status={p.status} />
                </div>
                <div className="truncate text-sm font-semibold">{p.clip.name}</div>
                <div className="truncate text-xs text-ink-500">{p.folder.name}</div>
                {p.error && <p className="mt-1 text-xs text-rose-300">{p.error}</p>}
                {p.status === "scheduled" && (
                  <div className="mt-2 flex gap-1.5">
                    <Button small variant="ghost" onClick={() => setEditing(p)}>Modifier l'horaire</Button>
                    <Button
                      small
                      variant="danger"
                      onClick={async () => {
                        if (!confirm(`Annuler la publication de « ${p.clip.name} » ?`)) return;
                        try {
                          await api.cancelPublication(p.id);
                        } catch (e) {
                          setError((e as Error).message);
                        }
                        load();
                      }}
                    >
                      Annuler
                    </Button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </div>
      </div>
      {editing && <EditPublicationModal p={editing} onClose={() => setEditing(null)} onSaved={load} />}
    </div>
  );
}
