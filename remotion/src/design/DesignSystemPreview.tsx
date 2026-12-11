import React from "react";
import { StageShell } from "./StageShell";
import { AssetIcon, AssetKind } from "./AssetIcon";
import { COLORS, FONT_FAMILY, RADII, SHADOWS, SPACING, TYPE_SCALE } from "./tokens";

const SEMANTIC_SWATCHES = [
  { name: "Input", color: COLORS.input },
  { name: "Active", color: COLORS.active },
  { name: "Success", color: COLORS.success },
  { name: "Warning", color: COLORS.warning },
  { name: "Error", color: COLORS.error },
  { name: "Data Flow", color: COLORS.dataPacket },
];

const ASSET_KINDS: AssetKind[] = [
  "server",
  "database",
  "queue",
  "file",
  "terminal",
  "folder",
  "git",
  "api",
  "cpu",
  "transform",
];

export const DesignSystemPreview: React.FC = () => {
  return (
    <StageShell
      title="Repo-Tutor V2 Design System"
      subtitle="remotion/src/design/tokens.ts"
      provenance="observed"
      caption="Restrained surface hierarchy, semantic execution colors, and readable 20px monospace code at 1080p30."
    >
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "1fr 1fr",
          gap: SPACING.lg,
          height: "100%",
        }}
      >
        {/* Left column: Typography & Code Sample */}
        <div
          style={{
            backgroundColor: COLORS.surface,
            border: `1px solid ${COLORS.border}`,
            borderRadius: RADII.lg,
            padding: SPACING.lg,
            boxShadow: SHADOWS.card,
            display: "flex",
            flexDirection: "column",
            gap: SPACING.md,
          }}
        >
          <div style={{ ...TYPE_SCALE.badge, color: COLORS.textSecondary, fontFamily: FONT_FAMILY.mono }}>
            TYPOGRAPHY & CODE LEGIBILITY (20PX MONO)
          </div>
          <div style={{ ...TYPE_SCALE.h1 }}>Heading 1 — 48px Bold</div>
          <div style={{ ...TYPE_SCALE.cardTitle, color: COLORS.textSecondary }}>
            Card Title — 20px Semibold · Body subtext at 15px
          </div>
          <div
            style={{
              backgroundColor: COLORS.surfaceCode,
              border: `1px solid ${COLORS.borderSubtle}`,
              borderRadius: RADII.md,
              padding: SPACING.md,
              fontFamily: FONT_FAMILY.mono,
              ...TYPE_SCALE.code,
              color: COLORS.textPrimary,
            }}
          >
            <div>
              <span style={{ color: COLORS.textMuted }}>01  </span>
              <span style={{ color: COLORS.dataPacket }}>def </span>
              <span style={{ color: COLORS.input }}>prep</span>
              <span>(self, shared):</span>
            </div>
            <div style={{ backgroundColor: `${COLORS.active}22`, borderLeft: `3px solid ${COLORS.active}`, paddingLeft: 8, marginLeft: -11 }}>
              <span style={{ color: COLORS.textMuted }}>02  </span>
              <span>repo_url = shared.get(</span>
              <span style={{ color: COLORS.success }}>"repo_url"</span>
              <span>)</span>
            </div>
            <div>
              <span style={{ color: COLORS.textMuted }}>03  </span>
              <span>return {"{"}</span>
              <span style={{ color: COLORS.success }}>"url"</span>
              <span>: repo_url{"}"}</span>
            </div>
          </div>
        </div>

        {/* Right column: Semantic Palette & SVG Assets */}
        <div
          style={{
            backgroundColor: COLORS.surface,
            border: `1px solid ${COLORS.border}`,
            borderRadius: RADII.lg,
            padding: SPACING.lg,
            boxShadow: SHADOWS.card,
            display: "flex",
            flexDirection: "column",
            gap: SPACING.lg,
          }}
        >
          <div>
            <div style={{ ...TYPE_SCALE.badge, color: COLORS.textSecondary, fontFamily: FONT_FAMILY.mono, marginBottom: SPACING.sm }}>
              SEMANTIC EXECUTION PALETTE
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: SPACING.sm }}>
              {SEMANTIC_SWATCHES.map((s) => (
                <div
                  key={s.name}
                  style={{
                    backgroundColor: COLORS.surfaceElevated,
                    border: `1px solid ${s.color}55`,
                    borderRadius: RADII.sm,
                    padding: "12px 16px",
                    display: "flex",
                    alignItems: "center",
                    gap: 10,
                  }}
                >
                  <div style={{ width: 12, height: 12, borderRadius: 99, backgroundColor: s.color }} />
                  <span style={{ fontSize: 16, fontWeight: 500 }}>{s.name}</span>
                </div>
              ))}
            </div>
          </div>

          <div>
            <div style={{ ...TYPE_SCALE.badge, color: COLORS.textSecondary, fontFamily: FONT_FAMILY.mono, marginBottom: SPACING.sm }}>
              CONSISTENT SVG ASSET SYSTEM
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(5, 1fr)", gap: SPACING.sm }}>
              {ASSET_KINDS.map((kind) => (
                <div
                  key={kind}
                  style={{
                    backgroundColor: COLORS.surfaceElevated,
                    border: `1px solid ${COLORS.border}`,
                    borderRadius: RADII.sm,
                    padding: "14px 10px",
                    display: "flex",
                    flexDirection: "column",
                    alignItems: "center",
                    gap: 8,
                  }}
                >
                  <AssetIcon kind={kind} size={24} color={COLORS.input} />
                  <span style={{ fontSize: 13, color: COLORS.textSecondary, fontFamily: FONT_FAMILY.mono }}>{kind}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </StageShell>
  );
};
