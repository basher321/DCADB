"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { API_URL } from "@/lib/api";
import type { Slide } from "@/lib/data";

type ApiSlide = { kind: string; media_url: string | null; poster_url: string | null; link_url: string | null };
const abs = (u: string | null) => (!u ? undefined : u.startsWith("/") ? `${API_URL}${u}` : u);

/** 3D coverflow slider (prototype's HERO SLIDER): images advance every 3.5s, videos when they end.
 *  Slides are only the banners the super admin shows in Settings > Home banners; with none, no slider. */
export function HeroSlider({ slides: given }: { slides?: Slide[] }) {
  // The page arrives with a cached list; the browser then asks for the current one, so a banner shown or
  // hidden in Settings appears straight away (as in the reference, where the slider shows its list as it is).
  const [fresh, setFresh] = useState<Slide[] | null>(null);
  const shown = fresh ?? given;
  const SLIDES = shown ?? [];
  const n = SLIDES.length;
  const [cur, setCur] = useState(0);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const slides = useRef<(HTMLElement | null)[]>([]);
  const x0 = useRef<number | null>(null);

  const go = useCallback((i: number) => setCur(n ? ((i % n) + n) % n : 0), [n]);

  useEffect(() => {
    fetch(`${API_URL}/v1/hero-slides`, { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : null))
      .then((rows: ApiSlide[] | null) => {
        if (!Array.isArray(rows)) return;
        const list: Slide[] = rows
          .filter((r) => r.media_url)
          .map((r) => ({ type: r.kind === "video" ? "video" : "image", src: abs(r.media_url)!, poster: abs(r.poster_url), href: r.link_url || undefined }));
        setFresh(list);
        setCur(0);
      })
      .catch(() => null);
  }, []);

  useEffect(() => {
    if (timer.current) clearTimeout(timer.current);
    if (!n) return;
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
  }, [cur, go, n]);

  const offset = (k: number) => {
    let o = k - cur;
    if (o > n / 2) o -= n;
    if (o < -n / 2) o += n;
    return Math.abs(o) > 1 ? "x" : String(o);
  };

  if (!n) return null;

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
              <img fetchPriority={i === 0 ? "high" : "low"} src={s.src} alt={`Slide ${i + 1}`} draggable={false} />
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
