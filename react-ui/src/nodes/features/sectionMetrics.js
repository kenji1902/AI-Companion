import { useCallback, useRef, useLayoutEffect, useState } from "react";

/**
 * Hook that measures the vertical position of a reference element
 * and computes the handleTop for the next section's rows.
 *
 * @param {object} options
 * @param {number} [options.rowCount] - Number of rows in the outputs section (for handle alignment)
 * @param {number} [options.dependency] - A value that triggers recalculation (e.g., variable count)
 * @returns {{ measureRef: React.RefObject, handleTop: number }}
 */
export function useDynamicHandleTop({ rowCount = 0, dependency = 0 } = {}) {
  const measureRef = useRef(null);
  const [handleTop, setHandleTop] = useState(52);

  useLayoutEffect(() => {
    if (measureRef.current) {
      const el = measureRef.current;
      const parentRect = el.parentElement?.getBoundingClientRect();
      if (parentRect) {
        const rect = el.getBoundingClientRect();
        // Position relative to the node container
        const relativeTop = rect.top - parentRect.top;

        setHandleTop(relativeTop + el.offsetHeight + 26);
      }
    }
  }, [rowCount, dependency]);

  return { measureRef, handleTop };
}
