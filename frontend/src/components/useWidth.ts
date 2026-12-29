// Ширина элемента в пикселях: график рисуется ровно по месту, без растянутых линий и букв.
import { useEffect, useRef, useState, type RefObject } from "react";

export function useWidth<Element extends HTMLElement>(initial = 640): [RefObject<Element | null>, number] {
  const ref = useRef<Element | null>(null);
  const [width, setWidth] = useState(initial);
  useEffect(() => {
    if (ref.current === null || typeof ResizeObserver === "undefined") {
      return;
    }
    const observer = new ResizeObserver(([entry]) => entry && setWidth(Math.max(240, entry.contentRect.width)));
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, []);
  return [ref, width];
}
