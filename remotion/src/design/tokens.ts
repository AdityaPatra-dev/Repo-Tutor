/**
 * Repo-Tutor V2 Visual Design System
 * ----------------------------------
 * Restraint, clarity, and readable 18-24px code at 1080p30.
 */

export const VIEWPORT = {
  width: 1920,
  height: 1080,
  fps: 30,
  safeX: 72,
  safeTop: 56,
  captionZoneHeight: 116,
} as const;

export const SPACING = {
  xs: 8,
  sm: 16,
  md: 24,
  lg: 32,
  xl: 48,
  xxl: 64,
} as const;

export const FONT_FAMILY = {
  sans: '"Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
  mono: '"JetBrains Mono", "Fira Code", ui-monospace, SFMono-Regular, Menlo, monospace',
} as const;

export const TYPE_SCALE = {
  h1: { fontSize: 48, lineHeight: 1.15, fontWeight: 700, letterSpacing: "-0.02em" },
  h2: { fontSize: 32, lineHeight: 1.25, fontWeight: 600, letterSpacing: "-0.015em" },
  cardTitle: { fontSize: 20, lineHeight: 1.3, fontWeight: 600, letterSpacing: "-0.01em" },
  cardSub: { fontSize: 15, lineHeight: 1.4, fontWeight: 400 },
  codeFocus: { fontSize: 22, lineHeight: 1.55, fontWeight: 400 },
  code: { fontSize: 20, lineHeight: 1.55, fontWeight: 400 },
  codeCompact: { fontSize: 18, lineHeight: 1.5, fontWeight: 400 },
  caption: { fontSize: 22, lineHeight: 1.45, fontWeight: 500 },
  badge: { fontSize: 13, lineHeight: 1.2, fontWeight: 600, letterSpacing: "0.04em" },
} as const;

export const COLORS = {
  bg: "#0B0F17",
  bgGridDot: "rgba(148, 163, 184, 0.12)",
  surface: "#121826",
  surfaceElevated: "#182133",
  surfaceCode: "#0F141E",
  border: "#253147",
  borderSubtle: "#1C2536",
  borderActive: "#3B82F6",

  textPrimary: "#F1F5F9",
  textSecondary: "#94A3B8",
  textMuted: "#64748B",

  // Semantic execution & data-flow colors
  input: "#38BDF8",
  active: "#3B82F6",
  success: "#22C55E",
  warning: "#F59E0B",
  error: "#EF4444",
  dataPacket: "#A78BFA",
} as const;

export const RADII = {
  sm: 8,
  md: 12,
  lg: 16,
  pill: 999,
} as const;

export const SHADOWS = {
  card: "0 10px 30px rgba(0, 0, 0, 0.35)",
  elevated: "0 18px 44px rgba(0, 0, 0, 0.48)",
} as const;

export const SPRING_PRESETS = {
  snappy: { damping: 22, stiffness: 220, mass: 0.8 },
  smooth: { damping: 28, stiffness: 140, mass: 1.0 },
  camera: { damping: 32, stiffness: 90, mass: 1.2 },
} as const;

export const CAMERA_RULES = {
  minScale: 0.85,
  maxScale: 1.4,
  minHoldFrames: 45, // Hold at least 1.5s so viewers can read
} as const;
