import { useEffect, useRef } from "react";
import { COLS, ROWS } from "./geometry";
import { drawFrame, drawGround } from "./draw";
import type { Scene } from "./scene";

interface TownProps {
  scene: Scene;
  order: readonly string[];
  stallName: string;
  allHomes: ReadonlySet<string>;
  selected: string | null;
  onPick: (citizenId: string) => void;
  label: string;
}

export function Town({ scene, order, stallName, allHomes, selected, onPick, label }: TownProps) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const paintRef = useRef({ order, selected, stallName, allHomes });
  paintRef.current = { order, selected, stallName, allHomes };

  useEffect(() => {
    const ground = document.createElement("canvas");
    let groundKey = "";
    let frame = 0;
    const tick = () => {
      frame = requestAnimationFrame(tick);
      const canvas = canvasRef.current;
      const wrap = wrapRef.current;
      if (!canvas || !wrap) return;
      const dpr = window.devicePixelRatio || 1;
      const cssWidth = Math.max(280, Math.floor(wrap.clientWidth));
      const cssHeight = Math.round((cssWidth * ROWS) / COLS);
      const width = Math.round(cssWidth * dpr);
      const height = Math.round(cssHeight * dpr);
      if (canvas.width !== width || canvas.height !== height) {
        canvas.width = width;
        canvas.height = height;
        canvas.style.height = `${cssHeight}px`;
      }
      const paint = paintRef.current;
      const key = `${width}x${height}:${scene.residentsVersion}:${paint.stallName}:${paint.allHomes.size}`;
      if (key !== groundKey) {
        ground.width = width;
        ground.height = height;
        drawGround(ground, scene.residents.values(), paint.allHomes, paint.stallName, dpr);
        groundKey = key;
      }
      drawFrame(canvas, scene, performance.now(), { order: paint.order, selected: paint.selected, ground, dpr });
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [scene]);

  const pick = (event: React.MouseEvent<HTMLCanvasElement>) => {
    const canvas = event.currentTarget;
    const box = canvas.getBoundingClientRect();
    const x = ((event.clientX - box.left) / box.width) * COLS;
    const y = ((event.clientY - box.top) / box.height) * ROWS;
    const id = scene.pick({ x, y }, performance.now());
    if (id) onPick(id);
  };

  return (
    <div className="town" ref={wrapRef}>
      <canvas ref={canvasRef} className="town-canvas" role="img" aria-label={label} onClick={pick} />
    </div>
  );
}
