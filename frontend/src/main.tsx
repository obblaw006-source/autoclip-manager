import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router";

import "./index.css";
import AuthGate from "./components/AuthGate";
import Layout from "./components/Layout";
import Calendar from "./pages/Calendar";
import Clips from "./pages/Clips";
import Dashboard from "./pages/Dashboard";
import FolderView from "./pages/FolderView";
import Folders from "./pages/Folders";
import NewProject from "./pages/NewProject";
import Publications from "./pages/Publications";
import SettingsPage from "./pages/SettingsPage";
import TikTok from "./pages/TikTok";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <AuthGate>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<Dashboard />} />
            <Route path="nouveau" element={<NewProject />} />
            <Route path="dossiers" element={<Folders />} />
            <Route path="dossiers/:id" element={<FolderView />} />
            <Route path="clips" element={<Clips />} />
            <Route path="calendrier" element={<Calendar />} />
            <Route path="publications" element={<Publications />} />
            <Route path="file" element={<Navigate to="/publications" replace />} />
            <Route path="tiktok" element={<TikTok />} />
            <Route path="parametres" element={<SettingsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AuthGate>
  </StrictMode>,
);
