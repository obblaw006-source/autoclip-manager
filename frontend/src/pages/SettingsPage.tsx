import { useEffect, useState } from "react";
import { HardDrive, KeyRound, ListOrdered, Loader2, LogOut } from "lucide-react";
import type { AppSettings, Me } from "../api";
import { api, fmtBytes } from "../api";
import { Alert, Button, Card, Label, PageTitle, Toggle, inputCls } from "../components/ui";

export default function SettingsPage() {
  const [s, setS] = useState<AppSettings | null>(null);
  const [me, setMe] = useState<Me | null>(null);
  const [msg, setMsg] = useState<{ kind: "ok" | "error"; text: string } | null>(null);
  const [pw, setPw] = useState({ current: "", next: "" });
  const [cleaning, setCleaning] = useState(false);

  useEffect(() => {
    api.appSettings().then(setS).catch((e) => setMsg({ kind: "error", text: e.message }));
    api.me().then(setMe).catch(() => {});
  }, []);

  async function save(patch: Partial<AppSettings>) {
    try {
      setS(await api.saveAppSettings(patch));
      setMsg({ kind: "ok", text: "Enregistré." });
    } catch (e) {
      setMsg({ kind: "error", text: (e as Error).message });
    }
  }

  async function changePassword() {
    try {
      await api.changePassword(pw.current, pw.next);
      setPw({ current: "", next: "" });
      setMsg({ kind: "ok", text: "Mot de passe modifié." });
    } catch (e) {
      setMsg({ kind: "error", text: (e as Error).message });
    }
  }

  async function cleanup(deleteSources: boolean) {
    if (deleteSources && !confirm("Supprimer les vidéos ORIGINALES des dossiers déjà découpés ? Les clips sont conservés, mais tu ne pourras plus redécouper ces dossiers.")) return;
    setCleaning(true);
    try {
      const r = await api.cleanup(deleteSources);
      setMsg({ kind: "ok", text: `${fmtBytes(r.freed_bytes)} libérés${r.removed_sources ? ` (${r.removed_sources} vidéo(s) originale(s) supprimée(s))` : ""}.` });
      setS(await api.appSettings());
    } finally {
      setCleaning(false);
    }
  }

  if (!s) return <Loader2 className="size-6 animate-spin text-ink-500" />;

  return (
    <div className="animate-rise mx-auto max-w-3xl space-y-5">
      <PageTitle title="Paramètres" subtitle={`Fuseau horaire : ${s.timezone}`} />
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}

      <Card className="space-y-5 p-5">
        <h2 className="flex items-center gap-2 font-bold"><ListOrdered className="size-5 text-volt-400" /> File de publication</h2>
        <Toggle checked={s.queue_paused} onChange={(v) => save({ queue_paused: v })} label="Mettre toute la file en pause" hint="Aucune publication ne part tant que la pause est active." />
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <Label hint="Limite TikTok habituelle : ~15 par jour">Publications directes max. par 24 h</Label>
            <input type="number" min={1} max={50} className={inputCls} defaultValue={s.daily_limit} onBlur={(e) => save({ daily_limit: Number(e.target.value) })} />
          </div>
          <div>
            <Label hint="Jamais deux publications en même temps">Écart minimal entre deux publications (min)</Label>
            <input type="number" min={0} max={1440} className={inputCls} defaultValue={s.min_gap_minutes} onBlur={(e) => save({ min_gap_minutes: Number(e.target.value) })} />
          </div>
        </div>
        <div>
          <Label hint="Ajoutés à la légende si le clip n'a pas ses propres hashtags">Hashtags par défaut</Label>
          <input className={inputCls} defaultValue={s.default_hashtags} placeholder="#film #extrait" onBlur={(e) => save({ default_hashtags: e.target.value })} />
        </div>
        <Toggle
          checked={s.app_audited}
          onChange={(v) => save({ app_audited: v })}
          label="Mon application TikTok a passé l'audit"
          hint="À activer seulement quand TikTok t'a confirmé l'audit : les visibilités publiques deviennent alors disponibles. Sinon TikTok refuse et la publication échoue."
        />
      </Card>

      <Card className="space-y-4 p-5">
        <h2 className="flex items-center gap-2 font-bold"><KeyRound className="size-5 text-volt-400" /> Sécurité</h2>
        {me?.password_source === "env" ? (
          <p className="text-sm text-ink-500">Le mot de passe est défini dans le fichier .env (APP_PASSWORD).</p>
        ) : (
          <div className="grid gap-3 sm:grid-cols-[1fr_1fr_auto]">
            <input type="password" autoComplete="current-password" className={inputCls} placeholder="Mot de passe actuel" value={pw.current} onChange={(e) => setPw({ ...pw, current: e.target.value })} />
            <input type="password" autoComplete="new-password" className={inputCls} placeholder="Nouveau (8 caractères min.)" value={pw.next} onChange={(e) => setPw({ ...pw, next: e.target.value })} />
            <Button onClick={changePassword} disabled={!pw.current || pw.next.length < 8}>Changer</Button>
          </div>
        )}
        <Button variant="ghost" onClick={async () => { await api.logout(); window.location.reload(); }}>
          <LogOut className="size-4" /> Se déconnecter d'AutoClip
        </Button>
      </Card>

      <Card className="space-y-4 p-5">
        <h2 className="flex items-center gap-2 font-bold"><HardDrive className="size-5 text-volt-400" /> Stockage</h2>
        <p className="text-sm text-ink-300">Espace libre : {fmtBytes(s.disk.free)} sur {fmtBytes(s.disk.total)}</p>
        <div className="flex flex-wrap gap-2">
          <Button variant="ghost" onClick={() => cleanup(false)} disabled={cleaning}>Nettoyer les fichiers temporaires</Button>
          <Button variant="danger" onClick={() => cleanup(true)} disabled={cleaning}>Supprimer les vidéos originales déjà découpées</Button>
        </div>
      </Card>
    </div>
  );
}
