import { useCallback, useRef, useState } from "react";

/**
 * Holds the latest result of a GET request. `refresh` keeps the current data if the request
 * fails, and ignores a response that arrives after a newer one was requested.
 */
export function useResource<T>(load: () => Promise<T>) {
  const [data, setData] = useState<T | null>(null);
  const latest = useRef(0);

  const refresh = useCallback(async () => {
    const request = ++latest.current;
    try {
      const result = await load();
      if (request === latest.current) setData(result);
    } catch (error) {
      console.warn("Refresh failed:", error);
    }
  }, [load]);

  return [data, refresh] as const;
}
