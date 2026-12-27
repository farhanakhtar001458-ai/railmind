"use client";

import { useSyncExternalStore } from "react";

const noopSubscribe = () => () => {};

/** React 19 hydration-safe client mount check without cascading setState-in-effect. */
export function useIsClient(): boolean {
  return useSyncExternalStore(
    noopSubscribe,
    () => true,
    () => false
  );
}
