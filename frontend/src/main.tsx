import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, RouterProvider } from "react-router";

import { routes } from "./app/routes";
import { AuthProvider } from "./features/auth/AuthProvider";
import { FeaturesProvider } from "./features/flags/FeaturesProvider";
import "./index.css";

const router = createBrowserRouter(routes);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <FeaturesProvider>
      <AuthProvider>
        <RouterProvider router={router} />
      </AuthProvider>
    </FeaturesProvider>
  </StrictMode>,
);
