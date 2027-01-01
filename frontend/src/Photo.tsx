import { useCallback, useEffect, useRef, useState } from "react";
import { useLocale } from "./i18n";
import { Minus, Plus } from "./icons";

const clamp = (n: number, max: number) => Math.min(max, Math.max(-max, n));
export function Photo({ src }: { src: string }) {
  const { t, zoom: formatZoom } = useLocale();
  const frame = useRef<HTMLDivElement>(null);
  const image = useRef<HTMLImageElement>(null);
  const [status, setStatus] = useState("loading");
  const [retry, setRetry] = useState(0);
  const [view, setView] = useState({ scale: 1, x: 0, y: 0 });
  const touches = useRef(new Map<number, [number, number]>());
  const move = useCallback((factor = 1, dx = 0, dy = 0) => {
    const img = image.current,
      box = frame.current;
    if (!box || !img?.naturalWidth) return;
    const w = box.clientWidth,
      h = box.clientHeight;
    const cover = Math.max(w / img.naturalWidth, h / img.naturalHeight);
    img.style.width = `${img.naturalWidth * cover}px`;
    img.style.height = `${img.naturalHeight * cover}px`;
    setView((old) => {
      const scale = Math.min(5, Math.max(1, old.scale * factor));
      return {
        scale,
        x: clamp(
          old.x + dx,
          Math.max(0, (img.naturalWidth * cover * scale - w) / 2),
        ),
        y: clamp(
          old.y + dy,
          Math.max(0, (img.naturalHeight * cover * scale - h) / 2),
        ),
      };
    });
  }, []);
  useEffect(() => {
    const box = frame.current;
    function zoom(e: WheelEvent) {
      e.preventDefault();
      move(e.deltaY < 0 ? 1.25 : 0.8);
    }
    box?.addEventListener("wheel", zoom, { passive: false });
    const observer = new ResizeObserver(() => move());
    if (box) observer.observe(box);
    return () => {
      box?.removeEventListener("wheel", zoom);
      observer.disconnect();
    };
  }, [move]);
  function spread() {
    const [a, b] = Array.from(touches.current.values());
    return a && b ? Math.hypot(a[0] - b[0], a[1] - b[1]) : 0;
  }
  return (
    <section className="photo-panel" aria-label={t.photo}>
      <div
        className="photo-viewport"
        role="application"
        ref={frame}
        // biome-ignore lint/a11y/noNoninteractiveTabindex: Keyboard zoom and pan require focus on the image viewport.
        tabIndex={0}
        aria-label={t.photoHelp}
        onKeyDown={(e) => {
          const keys: Record<string, number[]> = {
            "+": [1.25],
            "=": [1.25],
            "-": [0.8],
            ArrowUp: [1, 0, 45],
            ArrowDown: [1, 0, -45],
            ArrowLeft: [1, 45],
            ArrowRight: [1, -45],
          };
          if (keys[e.key]) {
            e.preventDefault();
            move(...keys[e.key]);
          }
        }}
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture(e.pointerId);
          touches.current.set(e.pointerId, [e.clientX, e.clientY]);
        }}
        onLostPointerCapture={(e) => touches.current.delete(e.pointerId)}
        onPointerMove={(e) => {
          const old = touches.current.get(e.pointerId);
          if (!old) return;
          const before = spread();
          touches.current.set(e.pointerId, [e.clientX, e.clientY]);
          if (before) move(spread() / before);
          else move(1, e.clientX - old[0], e.clientY - old[1]);
        }}
      >
        {status !== "error" && (
          <img
            key={retry}
            ref={image}
            alt={t.alt}
            draggable={false}
            src={src}
            className="photo-img"
            style={{
              transform: `translate(calc(-50% + ${view.x}px),calc(-50% + ${view.y}px)) scale(${view.scale})`,
            }}
            onLoad={() => {
              move();
              setStatus("ready");
            }}
            onError={() => setStatus("error")}
          />
        )}
        <div className="photo-vignette" />
      </div>
      {status !== "ready" ? (
        <div className="center" role="status">
          {status === "loading" ? (
            t.loadingPhoto
          ) : (
            <>
              <span>{t.photoError}</span>
              <button
                type="button"
                className="pill-btn"
                onClick={() => {
                  setStatus("loading");
                  setRetry(retry + 1);
                }}
              >
                {t.retry}
              </button>
              <a href="/">{t.newGame}</a>
            </>
          )}
        </div>
      ) : (
        <>
          <span className="photo-hint">{t.zoom}</span>
          <div className="photo-controls">
            <button
              type="button"
              className="zoom-badge"
              aria-label={t.reset}
              onClick={() => setView({ scale: 1, x: 0, y: 0 })}
            >
              {formatZoom(view.scale)}×
            </button>
            <button
              type="button"
              className="circle-btn"
              aria-label={t.photoOut}
              onClick={() => move(0.8)}
            >
              <Minus />
            </button>
            <button
              type="button"
              className="circle-btn"
              aria-label={t.photoIn}
              onClick={() => move(1.25)}
            >
              <Plus />
            </button>
          </div>
        </>
      )}
    </section>
  );
}
