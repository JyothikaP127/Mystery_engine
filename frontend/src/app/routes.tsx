import type { RouteObject } from "react-router";

import { ArenaPage } from "../features/arena/ArenaPage";
import { PuzzlePage } from "../features/arena/PuzzlePage";
import { CasePage } from "../features/cases/CasePage";
import { CasesPage } from "../features/cases/CasesPage";
import { LabEditor } from "../features/lab/LabEditor";
import { LabPage } from "../features/lab/LabPage";
import { HomePage } from "../pages/HomePage";
import { NotFoundPage } from "../pages/NotFoundPage";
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
      { path: "lab", element: <LabPage /> },
      { path: "lab/:id", element: <LabEditor /> },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
];
