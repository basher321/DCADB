"use client";

import { useEffect } from "react";

/** Modal overlay used by the video popup and leadership profile (prototype's `.lb`). */
export function Lightbox({
  onClose,
  width,
  children,
}: {
  onClose: () => void;
  width?: string;
  children: React.ReactNode;
}) {
  useEffect(() => {
    const k = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", k);
    return () => document.removeEventListener("keydown", k);
  }, [onClose]);
  return (
    <div className="lb" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className="lb-box" style={width ? { width } : undefined}>
        <button className="lb-x" aria-label="Close" onClick={onClose}>
          ✕
        </button>
        {children}
      </div>
    </div>
  );
}
