import { useSyncExternalStore } from "react";

const never = () => () => {};

/** False on the server and during the first render, so saved settings can be read safely after it. */
export function useHydrated(): boolean {
  return useSyncExternalStore(never, () => true, () => false);
}
