"use client";

import { useEffect, useState } from "react";
import { getDemo, type DemoInfo } from "@/lib/api";

const RETRY_MS = 3000;
let cached: DemoInfo | null = null;

/**
 * Whether the API runs in demo mode (ADR 0025); null until known. If the API can't be
 * reached (a sleeping demo host takes a while to wake), keep asking rather than guess:
 * guessing "not a demo" would show an upload form the demo API then refuses.
 */
export function useDemo(): DemoInfo | null {
  const [info, setInfo] = useState<DemoInfo | null>(cached);
  useEffect(() => {
    if (cached) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const ask = () =>
      getDemo()
        .then((value) => {
          cached = value;
          if (active) setInfo(value);
        })
        .catch(() => {
          if (active) timer = setTimeout(ask, RETRY_MS);
        });
    ask();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, []);
  return info;
}
