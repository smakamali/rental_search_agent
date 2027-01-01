"use client";

import { Segmented } from "@/components/ui/toggle-group";
import type { View } from "@/lib/workspace-state";

export function ViewSwitch({ view, onView, className }: { view: View; onView: (view: View) => void; className?: string }) {
  return (
    <Segmented
      label="View"
      value={view}
      onChange={onView}
      className={className}
      options={[
        { value: "map", label: "Map" },
        { value: "scorecard", label: "Scorecard" },
      ]}
    />
  );
}
