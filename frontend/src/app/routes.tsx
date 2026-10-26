import type { RouteObject } from "react-router";

import { AccountPage } from "../features/account/AccountPage";
import { SettingsPage } from "../features/account/SettingsPage";
import { ArenaPage } from "../features/arena/ArenaPage";
import { PuzzlePage } from "../features/arena/PuzzlePage";
import { RegisterPage, SignInPage } from "../features/auth/SignInPage";
import { CasePage } from "../features/cases/CasePage";
import { CasesPage } from "../features/cases/CasesPage";
import { LabEditor } from "../features/lab/LabEditor";
import { LabGate } from "../features/lab/LabGate";
import { LabPage } from "../features/lab/LabPage";
import { HomePage } from "../pages/HomePage";
import { NotFoundPage } from "../pages/NotFoundPage";
import { StatusPage } from "../pages/StatusPage";
import { Layout } from "./Layout";

export const routes: RouteObject[] = [
  {
    element: <Layout />,
    children: [
      { index: true, element: <HomePage /> },
      { path: "arena", element: <ArenaPage /> },
      { path: "arena/:slug", element: <PuzzlePage /> },
      { path: "cases", element: <CasesPage /> },
      { path: "cases/:slug", element: <CasePage /> },
      { path: "lab", element: <LabGate><LabPage /></LabGate> },
      { path: "lab/:id", element: <LabGate><LabEditor /></LabGate> },
      { path: "signin", element: <SignInPage /> },
      { path: "register", element: <RegisterPage /> },
      { path: "account", element: <AccountPage /> },
      { path: "account/settings", element: <SettingsPage /> },
      { path: "status", element: <StatusPage /> },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
];
