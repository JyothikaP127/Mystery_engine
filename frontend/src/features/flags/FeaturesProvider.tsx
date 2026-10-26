/**
 * Optional features switched on for this deployment, as reported by the
 * server (GET /api/health → `features`).
 *
 * The Mystery Lab is off in production unless the server enables it, and its
 * API then answers 404. The app asks once on start and hides the Lab unless
 * the server says `lab: true`: a missing or invalid flag, or a failed health
 * check, counts as off. When it is on, `lab_requires_account` says whether
 * only signed-in accounts may use it (production); anything but an explicit
 * `false` is read as "requires an account".
 */
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

import { fetchHealth } from "../../api/health";

export type LabAvailability = "loading" | "on" | "off";

export interface Features {
  lab: LabAvailability;
  labRequiresAccount: boolean;
}

const FeaturesContext = createContext<Features>({ lab: "off", labRequiresAccount: true });

export function FeaturesProvider({
  children,
  initial,
}: {
  children: ReactNode;
  initial?: { lab: boolean; labRequiresAccount?: boolean };
}) {
  const [lab, setLab] = useState<LabAvailability>(initial ? (initial.lab ? "on" : "off") : "loading");
  const [labRequiresAccount, setLabRequiresAccount] = useState(initial?.labRequiresAccount ?? true);

  useEffect(() => {
    if (initial) return;
    const controller = new AbortController();
    fetchHealth(controller.signal)
      .then((result) => {
        const features = result.kind === "report" ? result.report.features : undefined;
        setLab(features?.lab === true ? "on" : "off");
        setLabRequiresAccount(features?.lab_requires_account !== false);
      })
      .catch(() => {
        // Only reached when this effect was cleaned up (request cancelled).
      });
    return () => controller.abort();
    // Only on mount; `initial` is a test/bootstrap value.
  }, []);

  return <FeaturesContext.Provider value={{ lab, labRequiresAccount }}>{children}</FeaturesContext.Provider>;
}

export function useFeatures(): Features {
  return useContext(FeaturesContext);
}
