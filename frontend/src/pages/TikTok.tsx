import { useCallback, useEffect, useState, type ReactNode } from "react";
import { useSearchParams } from "react-router";
import { CheckCircle2, CircleHelp, Loader2, LogOut, RefreshCw, XCircle } from "lucide-react";
import type { TikTokStatus } from "../api";
import { api, fmtWhen } from "../api";
import { Alert, Button, Card, PageTitle } from "../components/ui";

function Row({ ok, label, children }: { ok: boolean | null; label: string; children?: ReactNode }) {
  return (
    <li className="flex items-start gap-3 py-2.5">
      {ok === true && <CheckCircle2 className="mt-0.5 size-5 shrink-0 text-emerald-400" />}
      {ok === false && <XCircle className="mt-0.5 size-5 shrink-0 text-rose-400" />}
      {ok === null && <CircleHelp className="mt-0.5 size-5 shrink-0 text-amber-300" />}
      <div className="min-w-0 text-sm">
        <div className="font-semibold">{label}</div>
        {children && <div className="text-ink-500">{children}</div>}
      </div>
    </li>
  );
}

export default function TikTok() {
  const [status, setStatus] = useState<TikTokStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [params, setParams] = useSearchParams();
  const back = params.get("error");
  const connected = params.get("connected");

  const load = useCallback(async () => {
    try {
      setStatus(await api.tiktokStatus());
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  async function disconnect() {
    if (!confirm("Déconnecter ton compte TikTok d'AutoClip ? Les publications programmées ne partiront plus.")) return;
    await api.tiktokDisconnect();
    load();
  }

  const acc = status?.account;
  const has = (s: string) => !!acc?.scopes.includes(s);

  return (
    <div className="animate-rise mx-auto max-w-4xl space-y-5">
      <PageTitle title="Compte TikTok" subtitle="Connexion officielle TikTok (Login Kit, OAuth 2.0). AutoClip ne voit jamais ton mot de passe TikTok." />

      {connected && (
        <Alert kind="ok">
          Compte TikTok connecté. <button className="underline" onClick={() => setParams({})}>OK</button>
        </Alert>
      )}
      {back && <Alert>La connexion TikTok a échoué : {back}</Alert>}
      {error && <Alert>{error}</Alert>}
      {!status && !error && <Loader2 className="size-6 animate-spin text-ink-500" />}

      {status && (
        <Card className="p-5">
          {acc ? (
            <div className="flex flex-wrap items-center gap-4">
              {acc.avatar_url && <img src={acc.avatar_url} alt="" className="size-14 rounded-full" />}
              <div className="min-w-0 flex-1">
                <div className="text-lg font-extrabold">{acc.display_name}</div>
                <div className="text-sm text-ink-500">@{acc.username}</div>
                <div className="mt-1 text-xs text-ink-500">
                  Connecté depuis le {fmtWhen(acc.connected_at)} · jeton renouvelé automatiquement (valable jusqu'au {fmtWhen(acc.refresh_expires_at)})
                </div>
              </div>
              <div className="flex gap-2">
                <Button variant="ghost" onClick={() => (window.location.href = "/api/tiktok/connect")}><RefreshCw className="size-4" /> Reconnecter</Button>
                <Button variant="danger" onClick={disconnect}><LogOut className="size-4" /> Déconnecter</Button>
              </div>
              {acc.last_error && <div className="w-full"><Alert kind="warn">{acc.last_error}</Alert></div>}
            </div>
          ) : (
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div className="text-sm text-ink-300">Aucun compte connecté.</div>
              <Button disabled={!status.configured} onClick={() => (window.location.href = "/api/tiktok/connect")}>
                Connecter mon compte TikTok
              </Button>
            </div>
          )}
        </Card>
      )}

      {status && (
        <Card className="p-5">
          <h2 className="font-bold">Statut des autorisations</h2>
          <ul className="mt-2 divide-y divide-ink-800">
            <Row ok={status.configured} label="Application TikTok configurée dans AutoClip">
              {status.configured
                ? `Adresse de retour : ${status.redirect_uri}`
                : `À remplir dans le fichier .env : ${status.missing.join(", ")} (voir le guide ci-dessous).`}
            </Row>
            <Row ok={!!acc} label="Compte TikTok autorisé (user.info.basic)" />
            <Row ok={acc ? has("video.publish") : null} label="Publication directe (video.publish — Content Posting API, Direct Post)">
              {acc && !has("video.publish") && "Non accordée : active « Direct Post » dans ton application TikTok, puis reconnecte-toi."}
            </Row>
            <Row ok={acc ? has("video.upload") : null} label="Envoi en brouillon (video.upload — solution de remplacement)">
              Le clip arrive dans tes brouillons TikTok et tu le publies depuis l'appli.
            </Row>
            <Row ok={status.app_audited ? true : null} label="Audit TikTok de l'application (pour publier en public)">
              {status.app_audited
                ? "Indiqué comme validé dans Paramètres."
                : "Pas encore validé : TikTok n'autorise que les publications « Moi uniquement », sur un compte privé, et 5 utilisateurs par 24 h. Demande l'audit sur developers.tiktok.com (onglet de ton application) ; en attendant, utilise « Moi uniquement » ou le mode brouillon."}
            </Row>
          </ul>
          <p className="mt-3 text-xs text-ink-500">
            Limites TikTok : environ 15 publications par jour et par compte ; AutoClip les respecte (réglable dans Paramètres) et n'envoie jamais deux publications en même temps.
          </p>
        </Card>
      )}

      <Card className="space-y-3 p-5 text-sm text-ink-300">
        <h2 className="font-bold text-ink-100">Guide : créer ton application TikTok (une seule fois)</h2>
        <ol className="list-decimal space-y-2 pl-5">
          <li>Va sur <a className="text-volt-300 underline" href="https://developers.tiktok.com" target="_blank" rel="noreferrer">developers.tiktok.com</a>, connecte-toi et crée une application (« Manage apps » → « Connect an app »).</li>
          <li>
            Ajoute les produits <b>Login Kit</b> et <b>Content Posting API</b> (active « Direct Post » dans Content Posting API), et les autorisations{" "}
            <code>user.info.basic</code>, <code>video.publish</code>, <code>video.upload</code>.
          </li>
          <li>
            Dans Login Kit, ajoute l'adresse de retour (Redirect URI). TikTok exige une adresse <b>https</b> : utilise la page relais d'AutoClip publiée sur GitHub Pages (voir le README, section « TikTok »), par exemple{" "}
            <code>https://TON-NOM.github.io/autoclip-manager/tiktok-callback/</code>. Elle renvoie simplement TikTok vers ton PC (localhost:5180) : rien de ton PC n'est exposé sur Internet.
          </li>
          <li>Renseigne les pages « Conditions d'utilisation » et « Confidentialité » (fournies dans le même site GitHub Pages).</li>
          <li>
            Copie <b>Client key</b> et <b>Client secret</b> dans le fichier <code>.env</code> d'AutoClip (<code>TIKTOK_CLIENT_KEY</code>, <code>TIKTOK_CLIENT_SECRET</code>,{" "}
            <code>TIKTOK_REDIRECT_URI</code>), puis relance AutoClip.
          </li>
          <li>En mode « Sandbox », ajoute ton compte TikTok comme « Target user » ; règle ton compte TikTok en privé tant que l'audit n'est pas validé.</li>
          <li>Clique sur « Connecter mon compte TikTok » ci-dessus et accepte les autorisations.</li>
        </ol>
      </Card>
    </div>
  );
}
