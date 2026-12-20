import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router";

import "./index.css";
import Layout from "./components/Layout";
import Dashboard from "./pages/Dashboard";
import FolderView from "./pages/FolderView";
import Folders from "./pages/Folders";
import NewProject from "./pages/NewProject";
import Upcoming from "./pages/Upcoming";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Dashboard />} />
          <Route path="nouveau" element={<NewProject />} />
          <Route path="dossiers" element={<Folders />} />
          <Route path="dossiers/:id" element={<FolderView />} />
          <Route path="file" element={<Upcoming title="File d'attente" step={6} />} />
          <Route path="calendrier" element={<Upcoming title="Calendrier" step={6} />} />
          <Route path="tiktok" element={<Upcoming title="Compte TikTok" step={5} />} />
          <Route path="parametres" element={<Upcoming title="Paramètres" step={4} />} />
        </Route>
      </Routes>
    </BrowserRouter>
  </StrictMode>,
);
