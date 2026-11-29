"use client";

import { useEffect, useRef } from "react";

import type { createHomeParticles } from "@/lib/home-particles";

export function HomeScene() {
  const frame = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const visual = frame.current;
    const surface = canvas.current;
    const story = visual?.parentElement;
    if (!visual || !surface || !story) return;

    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
    const compact = window.matchMedia("(max-width: 760px)");
    let particles: ReturnType<typeof createHomeParticles> | undefined;
    let watchFrame = 0;
    let raw = 0;
    let progress = 0;
    let pointerX = 0;
    let pointerY = 0;
    let visible = false;
    let disposed = false;
    let loading = false;
    let contextLost = false;

    const render = () => {
      watchFrame = 0;
      if (!visible || document.hidden || !particles) return;
      progress += (raw - progress) * 0.075;
      particles.render(progress, pointerX, pointerY);
      if (Math.abs(raw - progress) > 0.0005) watchFrame = requestAnimationFrame(render);
    };
    const requestRender = () => {
      if (!watchFrame && visible && !document.hidden && particles) watchFrame = requestAnimationFrame(render);
    };
    const measure = () => {
      const travel = Math.max(story.offsetHeight - visual.offsetHeight, 1);
      raw = Math.min(1, Math.max(0, -story.getBoundingClientRect().top / travel));
      visual.style.setProperty("--story-progress", String(raw));
      visual.dataset.phase = String(Math.min(3, Math.floor(raw * 4)));
      requestRender();
    };
    const resize = () => {
      particles?.resize();
      measure();
    };
    const reset = () => {
      if (watchFrame) cancelAnimationFrame(watchFrame);
      watchFrame = 0;
      particles?.dispose();
      particles = undefined;
      visual.dataset.scene = "static";
    };
    const enable = async () => {
      if (disposed || !visible || document.hidden || reduced.matches || compact.matches || particles || loading || contextLost) return;
      loading = true;
      try {
        if (!surface.getContext("webgl2", { alpha: true, antialias: false, powerPreference: "low-power" })) {
          contextLost = true;
          return;
        }
        const { createHomeParticles: create } = await import("@/lib/home-particles");
        if (disposed || !visible || document.hidden || reduced.matches || compact.matches || contextLost) return;
        const memory = (navigator as Navigator & { deviceMemory?: number }).deviceMemory;
        const constrained = (navigator.hardwareConcurrency || 4) < 6 || (memory !== undefined && memory <= 4);
        particles = create(surface, constrained ? 2400 : 6000);
        particles.resize();
        progress = raw;
        particles.render(progress, 0, 0);
        visual.dataset.scene = "webgl";
      } catch {
        contextLost = true;
        reset();
      } finally {
        loading = false;
      }
    };
    const preference = () => {
      if (reduced.matches || compact.matches) reset();
      else void enable();
    };
    const activity = () => {
      if (document.hidden && watchFrame) {
        cancelAnimationFrame(watchFrame);
        watchFrame = 0;
      } else {
        void enable();
        requestRender();
      }
    };
    const pointer = (event: PointerEvent) => {
      if (event.pointerType !== "mouse" || !particles || !visible) return;
      const bounds = visual.getBoundingClientRect();
      pointerX = Math.max(-1, Math.min(1, (event.clientX - bounds.left) / bounds.width * 2 - 1));
      pointerY = Math.max(-1, Math.min(1, 1 - (event.clientY - bounds.top) / bounds.height * 2));
      requestRender();
    };
    const stopPointer = () => {
      pointerX = pointerY = 0;
      requestRender();
    };
    const lost = () => {
      contextLost = true;
      reset();
    };

    const observer = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      if (visible) {
        measure();
        void enable();
      } else if (watchFrame) {
        cancelAnimationFrame(watchFrame);
        watchFrame = 0;
      }
    });
    observer.observe(story);
    const sizing = new ResizeObserver(resize);
    sizing.observe(visual);
    surface.addEventListener("webglcontextlost", lost);
    story.addEventListener("pointermove", pointer, { passive: true });
    story.addEventListener("pointerleave", stopPointer);
    window.addEventListener("scroll", measure, { passive: true });
    document.addEventListener("visibilitychange", activity);
    reduced.addEventListener("change", preference);
    compact.addEventListener("change", preference);
    measure();

    return () => {
      disposed = true;
      reset();
      observer.disconnect();
      sizing.disconnect();
      surface.removeEventListener("webglcontextlost", lost);
      story.removeEventListener("pointermove", pointer);
      story.removeEventListener("pointerleave", stopPointer);
      window.removeEventListener("scroll", measure);
      document.removeEventListener("visibilitychange", activity);
      reduced.removeEventListener("change", preference);
      compact.removeEventListener("change", preference);
    };
  }, []);

  return (
    <div className="home-scene" ref={frame} aria-hidden="true" data-scene="static" data-phase="0">
      <div className="home-scene-fallback" />
      <canvas ref={canvas} className="home-scene-canvas" />
      <div className="home-scene-progress"><span /></div>
    </div>
  );
}
