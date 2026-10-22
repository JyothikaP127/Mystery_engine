import type { RouteObject } from "react-router";

import { ArenaPage } from "../features/arena/ArenaPage";
import { PuzzlePage } from "../features/arena/PuzzlePage";
import { HomePage } from "../pages/HomePage";
import { NotFoundPage } from "../pages/NotFoundPage";
import { Layout } from "./Layout";

// Cases and Lab routes are added here in later phases.
export const routes: RouteObject[] = [
  {
    element: <Layout />,
    children: [
      { index: true, element: <HomePage /> },
      { path: "arena", element: <ArenaPage /> },
      { path: "arena/:slug", element: <PuzzlePage /> },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
];
