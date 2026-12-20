import { useEffect, useState } from "react";
import { AlertTriangle, ImagePlus } from "lucide-react";
import type { Folder, Plan, Settings } from "../api";
import { api, fmtTimecode } from "../api";
import { Chip, Label, inputCls } from "./ui";

const DURATIONS = [30, 45, 60, 90];
const POSITIONS: [Settings["watermark_position"], string][] = [
  ["top-left", "Haut gauche"],
  ["top-right", "Haut droite"],
  ["bottom-left", "Bas gauche"],
  ["bottom-right", "Bas droite"],
];

export default function SettingsForm({
  folder,
  settings,
  onChange,
  onFolderChange,
}: {
  folder: Folder;
  settings: Settings;
  onChange: (s: Settings) => void;
  onFolderChange: (f: Folder) => void;
}) {
  const [plan, setPlan] = useState<Plan | null>(null);
  const [planError, setPlanError] = useState<string | null>(null);
  const [wmError, setWmError] = useState<string | null>(null);
  const custom = !DURATIONS.includes(settings.clip_seconds);
  const set = (patch: Partial<Settings>) => onChange({ ...settings, ...patch });

  // Aperçu du découpage, recalculé quand les paramètres changent
  useEffect(() => {
    if (!folder.source_meta) return;
    const t = setTimeout(() => {
      api
        .previewPlan(folder.id, settings)
        .then((p) => {
          setPlan(p);
          setPlanError(null);
        })
        .catch((e) => setPlanError(e.message));
    }, 250);
    return () => clearTimeout(t);
  }, [folder.id, folder.source_meta, settings]);

  async function onWatermarkFile(file: File | undefined) {
    if (!file) return;
    setWmError(null);
    try {
      const f = await api.uploadWatermark(folder.id, file);
      onFolderChange(f);
      set({ watermark_image: true });
    } catch (e) {
      setWmError((e as Error).message);
    }
  }

  const last = plan?.segments.at(-1);
  const lastShort = plan && plan.count > 1 && last && last.end_ms - last.start_ms < 3000;

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_300px]">
      <div className="space-y-6">
        <div>
          <Label hint="Toute la vidéo est toujours découpée, de 00:00 jusqu'à la dernière seconde : aucun passage n'est retiré.">
            Découpage
          </Label>
          <div className="flex flex-wrap gap-2">
            <Chip active={settings.mode === "smart"} onClick={() => set({ mode: "smart", clip_seconds: 90, min_seconds: 74 })}>
              Intégral 1:14 → 1:30 (recommandé)
            </Chip>
            <Chip active={settings.mode === "exact"} onClick={() => set({ mode: "exact", clip_seconds: Math.min(settings.clip_seconds, 90) })}>
              Durée fixe
            </Chip>
            <Chip active={settings.mode === "balanced"} onClick={() => set({ mode: "balanced" })}>
              Durées égales
            </Chip>
          </div>
          <p className="mt-2 text-xs text-ink-500">
            {settings.mode === "smart"
              ? "Clips successifs de durée variable entre le minimum et le maximum. Les coupures sont placées de préférence dans les pauses (fin de phrase) ou aux changements de scène — elles ne suppriment jamais rien."
              : settings.mode === "exact"
                ? "Tous les clips ont la même durée ; le dernier peut être plus court."
                : "Même nombre de clips qu'en durée fixe, mais durée répartie également."}
          </p>
        </div>

        {settings.mode === "smart" ? (
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <Label hint="1:14 = 74 secondes">Durée minimale (secondes)</Label>
              <input
                type="number"
                min={5}
                max={settings.clip_seconds}
                value={settings.min_seconds}
                onChange={(e) => set({ min_seconds: Math.min(settings.clip_seconds, Math.max(5, Number(e.target.value) || 5)) })}
                className={inputCls}
              />
            </div>
            <div>
              <Label hint="1:30 = 90 secondes (maximum)">Durée maximale (secondes)</Label>
              <input
                type="number"
                min={settings.min_seconds}
                max={90}
                value={settings.clip_seconds}
                onChange={(e) => set({ clip_seconds: Math.min(90, Math.max(settings.min_seconds, Number(e.target.value) || 90)) })}
                className={inputCls}
              />
            </div>
          </div>
        ) : (
          <div>
            <Label hint="Maximum 90 secondes.">Durée des clips</Label>
            <div className="flex flex-wrap items-center gap-2">
              {DURATIONS.map((d) => (
                <Chip key={d} active={settings.clip_seconds === d} onClick={() => set({ clip_seconds: d })}>
                  {d} s
                </Chip>
              ))}
              <Chip active={custom} onClick={() => !custom && set({ clip_seconds: 75 })}>
                Personnalisée
              </Chip>
              {custom && (
                <div className="flex items-center gap-2">
                  <input
                    type="number"
                    min={5}
                    max={90}
                    value={settings.clip_seconds}
                    onChange={(e) => set({ clip_seconds: Math.min(90, Math.max(5, Number(e.target.value) || 5)) })}
                    className={`${inputCls} w-24`}
                  />
                  <span className="text-sm text-ink-500">secondes</span>
                </div>
              )}
            </div>
          </div>
        )}

        <div>
          <Label>Format vidéo</Label>
          <div className="flex flex-wrap gap-2">
            <Chip active={settings.format === "original"} onClick={() => set({ format: "original" })}>
              Original
            </Chip>
            <Chip active={settings.format === "9:16"} onClick={() => set({ format: "9:16" })}>
              Vertical 9:16
            </Chip>
            <Chip active={settings.format === "1:1"} onClick={() => set({ format: "1:1" })}>
              Carré 1:1
            </Chip>
          </div>
          {settings.format !== "original" && (
            <div className="mt-3 flex flex-wrap gap-2">
              <Chip active={settings.fit === "blur"} onClick={() => set({ fit: "blur" })}>
                Fond flouté (rien n'est coupé)
              </Chip>
              <Chip active={settings.fit === "crop"} onClick={() => set({ fit: "crop" })}>
                Recadrer au centre
              </Chip>
            </div>
          )}
        </div>

        <div>
          <Label hint="Les choix proposés dépendent de la qualité du fichier original.">Résolution</Label>
          <div className="flex flex-wrap gap-2">
            <Chip active={settings.resolution === null} onClick={() => set({ resolution: null })}>
              Maximale
            </Chip>
            {folder.available_resolutions.map((r) => (
              <Chip key={r} active={settings.resolution === r} onClick={() => set({ resolution: r })}>
                {r}p
              </Chip>
            ))}
          </div>
        </div>

        <div>
          <Label hint="Facultatif. Texte, image (logo), ou les deux.">Filigrane</Label>
          <div className="grid gap-3 sm:grid-cols-2">
            <input
              className={inputCls}
              placeholder="Ex. @moncompte"
              maxLength={80}
              value={settings.watermark_text}
              onChange={(e) => set({ watermark_text: e.target.value })}
            />
            <div className="flex items-center gap-2">
              <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-ink-700 bg-ink-850 px-3 py-2.5 text-sm font-medium hover:border-volt-500">
                <ImagePlus className="size-4" />
                {folder.settings.watermark_image ? "Changer le logo" : "Ajouter un logo"}
                <input type="file" accept="image/*" className="hidden" onChange={(e) => onWatermarkFile(e.target.files?.[0])} />
              </label>
              {folder.settings.watermark_image && (
                <label className="flex items-center gap-2 text-sm text-ink-300">
                  <input
                    type="checkbox"
                    className="accent-volt-500"
                    checked={settings.watermark_image}
                    onChange={(e) => set({ watermark_image: e.target.checked })}
                  />
                  Utiliser
                </label>
              )}
            </div>
          </div>
          {wmError && <p className="mt-2 text-sm text-rose-300">{wmError}</p>}
          {(settings.watermark_text || settings.watermark_image) && (
            <div className="mt-3 flex flex-wrap items-center gap-2">
              {POSITIONS.map(([v, l]) => (
                <Chip key={v} active={settings.watermark_position === v} onClick={() => set({ watermark_position: v })}>
                  {l}
                </Chip>
              ))}
              <label className="ml-2 flex items-center gap-2 text-sm text-ink-300">
                Opacité
                <input
                  type="range"
                  min={0.1}
                  max={1}
                  step={0.05}
                  value={settings.watermark_opacity}
                  onChange={(e) => set({ watermark_opacity: Number(e.target.value) })}
                  className="accent-volt-500"
                />
              </label>
            </div>
          )}
        </div>

        <div>
          <Label hint="CLIP {n} donne CLIP 1, CLIP 2… · {projet} = nom du projet · {nnn} = numéro sur 3 chiffres · {total} = nombre de clips">
            Nom des clips
          </Label>
          <input
            className={inputCls}
            value={settings.name_pattern}
            maxLength={120}
            onChange={(e) => set({ name_pattern: e.target.value })}
          />
        </div>
      </div>

      {/* Aperçu du découpage */}
      <aside className="h-fit rounded-xl border border-ink-800 bg-ink-850 p-4 lg:sticky lg:top-4">
        <div className="text-xs font-semibold uppercase tracking-wider text-ink-500">Aperçu du découpage</div>
        {planError && <p className="mt-2 text-sm text-rose-300">{planError}</p>}
        {plan && (
          <>
            <div className="mt-2 text-3xl font-extrabold text-volt-300">
              {plan.estimate ? "≈ " : ""}
              {plan.count} clips
            </div>
            <div className="text-xs text-ink-500">
              {plan.output_size[0]} × {plan.output_size[1]} px · 100 % de la vidéo, de 00:00 à{" "}
              {fmtTimecode(plan.segments.at(-1)?.end_ms ?? 0)}
            </div>
            {plan.estimate && (
              <p className="mt-2 text-xs text-ink-500">
                Estimation : les coupures exactes seront placées dans les pauses lors du découpage (le nombre de clips peut varier de ±1).
              </p>
            )}
            {plan.min_relaxed && (
              <div className="mt-3 flex gap-2 rounded-lg bg-amber-500/10 p-2.5 text-xs text-amber-200">
                <AlertTriangle className="size-4 shrink-0" />
                Avec cette durée de vidéo, impossible que tous les clips fassent au moins {settings.min_seconds} s sans dépasser{" "}
                {settings.clip_seconds} s : les durées sont réparties au mieux (rien n'est coupé). Dès 6 min 10, c'est toujours possible.
              </div>
            )}
            {lastShort && (
              <div className="mt-3 flex gap-2 rounded-lg bg-amber-500/10 p-2.5 text-xs text-amber-200">
                <AlertTriangle className="size-4 shrink-0" />
                Le dernier clip ne dure que {((last!.end_ms - last!.start_ms) / 1000).toFixed(1)} s. TikTok peut refuser
                les vidéos trop courtes : choisis « Équilibré ».
              </div>
            )}
            <ol className="mt-3 max-h-72 space-y-1 overflow-y-auto pr-1 font-mono text-xs">
              {plan.segments.map((s) => (
                <li key={s.index} className="flex justify-between gap-2 text-ink-300">
                  <span className="text-ink-500">{String(s.index).padStart(3, "0")}</span>
                  <span>
                    {fmtTimecode(s.start_ms)} → {fmtTimecode(s.end_ms)}
                  </span>
                </li>
              ))}
            </ol>
          </>
        )}
      </aside>
    </div>
  );
}
