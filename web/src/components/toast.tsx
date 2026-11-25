"use client";

import { useEffect, useRef, useState } from "react";

/** Show a short status message at the bottom of the screen (same as the prototype's toast()). */
export function toast(message: string) {
  window.dispatchEvent(new CustomEvent("dcab:toast", { detail: message }));
}

export function Toast() {
  const [msg, setMsg] = useState("");
  const [show, setShow] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    const on = (e: Event) => {
      setMsg((e as CustomEvent<string>).detail);
      setShow(true);
      if (timer.current) clearTimeout(timer.current);
      timer.current = setTimeout(() => setShow(false), 2300);
    };
    window.addEventListener("dcab:toast", on);
    return () => window.removeEventListener("dcab:toast", on);
  }, []);

  return (
    <div id="toast" role="status" className={show ? "show" : ""}>
      {msg}
    </div>
  );
}

/** A button whose only behaviour (for now) is to show a toast. */
export function ToastButton({
  msg,
  className = "mini",
  style,
  children,
}: {
  msg: string;
  className?: string;
  style?: React.CSSProperties;
  children: React.ReactNode;
}) {
  return (
    <button type="button" className={className} style={style} onClick={() => toast(msg)}>
      {children}
    </button>
  );
}
