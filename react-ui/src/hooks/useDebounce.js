import { useCallback, useRef } from "react";

/**
 * Hook that provides a debounced callback and a cancel function.
 */
export function useDebounce() {
  const timerRef = useRef(null);

  const cancel = useCallback(() => {
    clearTimeout(timerRef.current);
    timerRef.current = null;
  }, []);

  const debounce = useCallback(
    (fn, ms) => {
      cancel();
      timerRef.current = setTimeout(fn, ms);
    },
    [cancel]
  );

  return { debounce, cancel };
}
