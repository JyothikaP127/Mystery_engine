import type { RouteObject } from "react-router";

import { ArenaPage } from "../features/arena/ArenaPage";
import { PuzzlePage } from "../features/arena/PuzzlePage";
import { CasePage } from "../features/cases/CasePage";
import { CasesPage } from "../features/cases/CasesPage";
import { HomePage } from "../pages/HomePage";
import { NotFoundPage } from "../pages/NotFoundPage";
import { Layout } from "./Layout";

// The Mystery Lab route is added in a later phase.
export const routes: RouteObject[] = [
  {
    element: <Layout />,
    children: [
      { index: true, element: <HomePage /> },
      { path: "arena", element: <ArenaPage /> },
      { path: "arena/:slug", element: <PuzzlePage /> },
      { path: "cases", element: <CasesPage /> },
      { path: "cases/:slug", element: <CasePage /> },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
];
