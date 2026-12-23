/**
 * The four sheets of the introduction, drawn on canvases. The 3D scene uses them as
 * textures; without WebGL or with reduced motion the same drawings are shown as pictures.
 */
export const STEPS = ["profile", "applied", "status", "stats"] as const;
export type Step = (typeof STEPS)[number];

export type SheetTexts = {
  headings: Record<Step, string>;
  statuses: string[]; // funnel stages in order
};

export const WIDTH = 720;
export const HEIGHT = 1018; // A4

// Paper stays white in the dark theme, too: it is an object, not a surface of the UI.
const PAPER = "#ffffff";
const TEXT = "#1a2030";
const MUTED = "#5e6678";
const LINE = "#d5d9e1";
const INK = "#2442c9";
const MARKER = "#ffe14d";
const LEFT = 70;
const RIGHT = WIDTH - LEFT;

/** Bars of the last sheet; the 3D scene raises real blocks at the same places. */
export const BARS = [1, 0.62, 0.38, 0.18].map((share, i) => ({
  x: LEFT,
  y: 290 + i * 160,
  width: (RIGHT - LEFT) * share,
  height: 74,
}));

function font(family: string, size: number, weight = 700) {
  return `${weight} ${size}px ${family}`;
}

function rule(
  ctx: CanvasRenderingContext2D,
  y: number,
  share: number,
  color = LINE,
) {
  ctx.fillStyle = color;
  ctx.fillRect(LEFT, y, (RIGHT - LEFT) * share, 16);
}

function marker(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  width: number,
  height: number,
) {
  ctx.fillStyle = MARKER;
  ctx.fillRect(x - 10, y, width + 20, height);
}

function drawProfile(ctx: CanvasRenderingContext2D) {
  const rows = [0.5, 0.92, 0.74, 0, 0.42, 0.88, 0.66, 0.8, 0, 0.36, 0.7];
  rows.forEach((share, i) => {
    const y = 270 + i * 56;
    if (i === 1 || i === 5 || i === 10) {
      marker(ctx, LEFT, y - 12, (RIGHT - LEFT) * share, 40);
    }
    rule(ctx, y, share, i === 0 || i === 4 || i === 9 ? TEXT : LINE);
  });
}

function drawApplied(ctx: CanvasRenderingContext2D, family: string) {
  ctx.fillStyle = MUTED;
  ctx.font = font(family, 38, 500);
  ctx.fillText("Koch / Köchin (m/w/d)", LEFT, 270);
  ctx.fillText("3.100–3.400 €", LEFT, 326);
  [0.9, 0.78, 0.84, 0.6].forEach((share, i) => {
    const y = 420 + i * 66;
    if (i !== 2) marker(ctx, LEFT, y - 12, (RIGHT - LEFT) * share, 40);
    rule(ctx, y, share, i === 2 ? LINE : MUTED);
  });
  ctx.save();
  ctx.translate(WIDTH - 235, 830);
  ctx.rotate(-0.16);
  ctx.strokeStyle = INK;
  ctx.fillStyle = INK;
  ctx.lineWidth = 9;
  ctx.strokeRect(-140, -82, 280, 150);
  ctx.textAlign = "center";
  ctx.font = font(family, 112);
  ctx.fillText("78%", 0, 32);
  ctx.restore();
}

function drawStatus(
  ctx: CanvasRenderingContext2D,
  family: string,
  statuses: string[],
) {
  const reached = 2;
  statuses.forEach((name, i) => {
    const y = 290 + i * 128;
    const done = i <= reached;
    if (i > 0) {
      ctx.fillStyle = done ? INK : LINE;
      ctx.fillRect(LEFT + 26, y - 104, 8, 80);
    }
    ctx.beginPath();
    ctx.arc(LEFT + 30, y, 28, 0, Math.PI * 2);
    ctx.fillStyle = done ? INK : LINE;
    ctx.fill();
    ctx.font = font(family, 50, i === reached ? 700 : 500);
    if (i === reached) {
      marker(ctx, LEFT + 92, y - 38, ctx.measureText(name).width, 72);
    }
    ctx.fillStyle = done ? TEXT : MUTED;
    ctx.fillText(name, LEFT + 92, y + 17);
  });
}

function drawStats(
  ctx: CanvasRenderingContext2D,
  family: string,
  statuses: string[],
  withBars: boolean,
) {
  BARS.forEach((bar, i) => {
    ctx.fillStyle = MUTED;
    ctx.font = font(family, 32, 500);
    ctx.fillText(statuses[i], LEFT, bar.y - 24);
    ctx.fillStyle = withBars ? INK : LINE;
    ctx.fillRect(bar.x, bar.y, withBars ? bar.width : 6, bar.height);
  });
}

export function drawSheet(
  step: Step,
  texts: SheetTexts,
  family: string,
  withBars: boolean,
): HTMLCanvasElement {
  const canvas = document.createElement("canvas");
  canvas.width = WIDTH;
  canvas.height = HEIGHT;
  const ctx = canvas.getContext("2d");
  if (!ctx) return canvas;
  ctx.fillStyle = PAPER;
  ctx.fillRect(0, 0, WIDTH, HEIGHT);
  ctx.fillStyle = TEXT;
  let size = 84;
  do {
    ctx.font = font(family, size);
    size -= 4;
  } while (ctx.measureText(texts.headings[step]).width > RIGHT - LEFT);
  ctx.fillText(texts.headings[step], LEFT, 160);

  if (step === "profile") drawProfile(ctx);
  if (step === "applied") drawApplied(ctx, family);
  if (step === "status") drawStatus(ctx, family, texts.statuses);
  if (step === "stats") drawStats(ctx, family, texts.statuses, withBars);
  return canvas;
}

/** Canvas text falls back to a system font unless the web font is loaded first. */
export async function loadDisplayFont(sample: string): Promise<string> {
  const family =
    getComputedStyle(document.documentElement)
      .getPropertyValue("--font-display")
      .trim() || "sans-serif";
  try {
    await Promise.all(
      [500, 700].map((w) => document.fonts.load(font(family, 40, w), sample)),
    );
  } catch {
    // A missing font only changes the look of the drawing.
  }
  return family;
}
