import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router";

import "./index.css";
import Layout from "./components/Layout";
import Dashboard from "./pages/Dashboard";
import Upcoming from "./pages/Upcoming";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Dashboard />} />
          <Route path="nouveau" element={<Upcoming title="Nouveau projet" step={3} />} />
          <Route path="dossiers" element={<Upcoming title="Mes dossiers" step={4} />} />
          <Route path="file" element={<Upcoming title="File d'attente" step={6} />} />
          <Route path="calendrier" element={<Upcoming title="Calendrier" step={6} />} />
          <Route path="tiktok" element={<Upcoming title="Compte TikTok" step={5} />} />
          <Route path="parametres" element={<Upcoming title="Paramètres" step={4} />} />
        </Route>
      </Routes>
    </BrowserRouter>
  </StrictMode>,
);
