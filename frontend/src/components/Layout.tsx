import { useState } from "react";
import { NavLink, Outlet } from "react-router";
import {
  CalendarDays,
  Folders,
  LayoutDashboard,
  ListOrdered,
  Menu,
  PlusCircle,
  Scissors,
  Settings,
  UserCircle2,
  X,
} from "lucide-react";

const NAV = [
  { to: "/", label: "Tableau de bord", icon: LayoutDashboard, end: true },
  { to: "/nouveau", label: "Nouveau projet", icon: PlusCircle },
  { to: "/dossiers", label: "Mes dossiers", icon: Folders },
  { to: "/file", label: "File d'attente", icon: ListOrdered },
  { to: "/calendrier", label: "Calendrier", icon: CalendarDays },
  { to: "/tiktok", label: "Compte TikTok", icon: UserCircle2 },
  { to: "/parametres", label: "Paramètres", icon: Settings },
];

export default function Layout() {
  const [open, setOpen] = useState(false);

  return (
    <div className="flex h-full">
      {/* Fond sombre derrière le menu sur mobile */}
      {open && (
        <div className="fixed inset-0 z-30 bg-black/60 lg:hidden" onClick={() => setOpen(false)} />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-ink-800 bg-ink-900 transition-transform duration-200 lg:static lg:translate-x-0 ${
          open ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex items-center gap-2.5 px-5 py-5">
          <div className="grid size-9 place-items-center rounded-lg bg-volt-600 shadow-[0_0_24px_-4px] shadow-volt-500">
            <Scissors className="size-5 text-white" />
          </div>
          <div className="leading-tight">
            <div className="font-extrabold tracking-tight">AutoClip</div>
            <div className="text-xs text-ink-500">Manager</div>
          </div>
          <button className="ml-auto lg:hidden" onClick={() => setOpen(false)} aria-label="Fermer le menu">
            <X className="size-5 text-ink-300" />
          </button>
        </div>

        <nav className="flex-1 space-y-0.5 px-3">
          {NAV.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              onClick={() => setOpen(false)}
              className={({ isActive }) =>
                `group flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-volt-600/15 text-volt-300"
                    : "text-ink-300 hover:bg-ink-800 hover:text-ink-100"
                }`
              }
            >
              <Icon className="size-[18px] shrink-0" />
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="px-5 py-4 text-xs text-ink-500">Fuseau : Europe/Brussels</div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-3 border-b border-ink-800 px-4 py-3 lg:hidden">
          <button onClick={() => setOpen(true)} aria-label="Ouvrir le menu">
            <Menu className="size-6 text-ink-300" />
          </button>
          <span className="font-bold">AutoClip Manager</span>
        </header>
        <main className="flex-1 overflow-y-auto px-4 py-6 sm:px-8 sm:py-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
