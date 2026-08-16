import { useSyncExternalStore } from "react";

const emptySubscribe = () => () => {};

/**
 * Returns false during server rendering and the first client pass, then true.
 *
 * Built on useSyncExternalStore rather than a setState inside an effect, which
 * React 19 flags because it schedules a cascading render on every mount.
 */
export function useIsHydrated(): boolean {
  return useSyncExternalStore(
    emptySubscribe,
    () => true,
    () => false,
  );
}
