"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { SLIDES as DEFAULT_SLIDES, type Slide } from "@/lib/data";

/** 3D coverflow slider (prototype's HERO SLIDER): images advance every 3.5s, videos when they end.
 *  Slides come from the admin's hero slides; until there are any, brand-colour banners are shown. */
export function HeroSlider({ slides: given }: { slides?: Slide[] }) {
  const SLIDES = given && given.length ? given : DEFAULT_SLIDES;
  const n = SLIDES.length;
  const [cur, setCur] = useState(0);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const slides = useRef<(HTMLElement | null)[]>([]);
  const x0 = useRef<number | null>(null);

  const go = useCallback((i: number) => setCur(((i % n) + n) % n), [n]);

  useEffect(() => {
    if (timer.current) clearTimeout(timer.current);
    // Pause any video that is not the current slide.
    slides.current.forEach((s, k) => {
      const v = s?.querySelector("video");
      if (v && k !== cur) v.pause();
    });
    const v = slides.current[cur]?.querySelector("video");
    const next = () => go(cur + 1);
    if (v) {
      v.currentTime = 0;
      v.onended = next;
      timer.current = setTimeout(next, 60000);
      v.play()?.catch(() => {
        if (timer.current) clearTimeout(timer.current);
        timer.current = setTimeout(next, 4000);
      });
    } else {
      const tick = () => (document.hidden ? (timer.current = setTimeout(tick, 3500)) : next());
      timer.current = setTimeout(tick, 3500);
    }
    return () => {
      if (timer.current) clearTimeout(timer.current);
    };
  }, [cur, go]);

  const offset = (k: number) => {
    let o = k - cur;
    if (o > n / 2) o -= n;
    if (o < -n / 2) o += n;
    return Math.abs(o) > 1 ? "x" : String(o);
  };

  return (
    <section className="hs" id="hs" aria-roledescription="carousel" aria-label="Highlights">
      <div
        className="hs-stage"
        onPointerDown={(e) => (x0.current = e.clientX)}
        onPointerUp={(e) => {
          if (x0.current === null) return;
          const dx = e.clientX - x0.current;
          x0.current = null;
          if (Math.abs(dx) > 45) go(cur + (dx < 0 ? 1 : -1));
        }}
      >
        {SLIDES.map((s, i) => {
          const o = offset(i);
          const media =
            s.type === "video" ? (
              <video src={s.src} poster={s.poster} muted playsInline preload="metadata" />
            ) : (
              <img src={s.src} alt={`Slide ${i + 1}`} draggable={false} />
            );
          return (
            <article
              key={i}
              className="hs-slide"
              data-o={o}
              aria-hidden={o !== "0"}
              ref={(el) => {
                slides.current[i] = el;
              }}
              onClick={(e) => {
                if (o !== "0") {
                  e.preventDefault();
                  go(i);
                }
              }}
            >
              {s.href ? (
                <a href={s.href} draggable={false}>
                  {media}
                </a>
              ) : (
                media
              )}
            </article>
          );
        })}
      </div>
      <div className="hs-dots">
        {SLIDES.map((_, i) => (
          <button key={i} aria-label={`Go to slide ${i + 1}`} className={i === cur ? "on" : ""} onClick={() => go(i)} />
        ))}
      </div>
    </section>
  );
}
