import { iconPixels, type IconKind } from "./town/palette";

export function PixelIcon({ kind, size = 14 }: { kind: IconKind; size?: number }) {
  return (
    <svg className="pixel-icon" width={size} height={size} viewBox="0 0 7 7" shapeRendering="crispEdges" aria-hidden="true">
      {iconPixels(kind).map((p) => (
        <rect key={`${p.x}-${p.y}`} x={p.x} y={p.y} width={1} height={1} fill={p.color} />
      ))}
    </svg>
  );
}
