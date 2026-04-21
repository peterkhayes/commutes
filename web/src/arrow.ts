/** Draw a right-pointing arrow onto a canvas at runtime.
 *
 * Native orientation is east (+x), so deck.gl `getAngle` can pass our
 * math-convention direction directly. A dark outline is stroked under the
 * white fill so tinted arrows stay legible on any basemap. */
export function createArrowCanvas(size = 128): HTMLCanvasElement {
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("2D canvas context unavailable");

  const cx = size / 2;
  const cy = size / 2;
  const shaftLen = size * 0.4;
  const shaftThickness = size * 0.18;
  const headLen = size * 0.3;
  const headHalfWidth = size * 0.3;
  const outlinePx = Math.max(2, size * 0.06);

  ctx.beginPath();
  ctx.moveTo(cx - shaftLen, cy - shaftThickness / 2);
  ctx.lineTo(cx + shaftLen - headLen, cy - shaftThickness / 2);
  ctx.lineTo(cx + shaftLen - headLen, cy - headHalfWidth);
  ctx.lineTo(cx + shaftLen, cy);
  ctx.lineTo(cx + shaftLen - headLen, cy + headHalfWidth);
  ctx.lineTo(cx + shaftLen - headLen, cy + shaftThickness / 2);
  ctx.lineTo(cx - shaftLen, cy + shaftThickness / 2);
  ctx.closePath();

  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  ctx.lineWidth = outlinePx;
  ctx.strokeStyle = "rgba(11, 18, 32, 0.85)";
  ctx.stroke();

  ctx.fillStyle = "#ffffff";
  ctx.fill();

  return canvas;
}
