import React from "react";
import { AbsoluteFill } from "remotion";
import { COLORS, FONT_FAMILY, RADII, SPACING, TYPE_SCALE, VIEWPORT } from "./tokens";

export type ProvenanceTag = "observed" | "test_derived" | "static_inference" | "illustrative";

const PROVENANCE_STYLES: Record<ProvenanceTag, { label: string; color: string }> = {
  observed: { label: "OBSERVED TRACE", color: COLORS.success },
  test_derived: { label: "TEST DERIVED", color: COLORS.input },
  static_inference: { label: "STATIC ANALYSIS", color: COLORS.warning },
  illustrative: { label: "ILLUSTRATIVE", color: COLORS.textSecondary },
};

export const StageShell: React.FC<{
  title: string;
  subtitle?: string;
  provenance?: ProvenanceTag;
  caption?: string;
  children: React.ReactNode;
}> = ({ title, subtitle, provenance, caption, children }) => {
  const prov = provenance ? PROVENANCE_STYLES[provenance] : null;

  return (
    <AbsoluteFill
      style={{
        backgroundColor: COLORS.bg,
        backgroundImage: `radial-gradient(${COLORS.bgGridDot} 1.25px, transparent 1.25px)`,
        backgroundSize: "28px 28px",
        fontFamily: FONT_FAMILY.sans,
        color: COLORS.textPrimary,
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        padding: `${VIEWPORT.safeTop}px ${VIEWPORT.safeX}px ${SPACING.lg}px`,
        boxSizing: "border-box",
      }}
    >
      {/* Top Header */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          height: 60,
          borderBottom: `1px solid ${COLORS.borderSubtle}`,
          paddingBottom: SPACING.sm,
        }}
      >
        <div style={{ display: "flex", alignItems: "baseline", gap: SPACING.sm }}>
          <span style={{ ...TYPE_SCALE.h2, color: COLORS.textPrimary }}>{title}</span>
          {subtitle && (
            <span
              style={{
                fontFamily: FONT_FAMILY.mono,
                fontSize: 16,
                color: COLORS.textSecondary,
              }}
            >
              {subtitle}
            </span>
          )}
        </div>

        {prov && (
          <div
            style={{
              ...TYPE_SCALE.badge,
              color: prov.color,
              backgroundColor: `${prov.color}18`,
              border: `1px solid ${prov.color}55`,
              borderRadius: RADII.pill,
              padding: "6px 14px",
              fontFamily: FONT_FAMILY.mono,
            }}
          >
            {prov.label}
          </div>
        )}
      </div>

      {/* Main Stage Area */}
      <div
        style={{
          flex: 1,
          position: "relative",
          marginTop: SPACING.md,
          marginBottom: SPACING.md,
          overflow: "hidden",
        }}
      >
        {children}
      </div>

      {/* Bottom Caption Safe Zone */}
      <div
        style={{
          minHeight: 76,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
        }}
      >
        {caption && (
          <div
            style={{
              ...TYPE_SCALE.caption,
              backgroundColor: COLORS.surface,
              border: `1px solid ${COLORS.border}`,
              borderRadius: RADII.md,
              padding: "14px 28px",
              maxWidth: 1560,
              textAlign: "center",
              color: COLORS.textPrimary,
            }}
          >
            {caption}
          </div>
        )}
      </div>
    </AbsoluteFill>
  );
};
