import React from "react";
import { useVideoConfig } from "remotion";

interface FolderTreeProps {
  title: string;
  filePath: string;
}

export const FolderTree: React.FC<FolderTreeProps> = ({ title, filePath }) => {
  const videoConfig = useVideoConfig();
  const lines = filePath.split('/');
  const repoName = lines[lines.length - 1] || 'Repository';
  const pathParts = filePath.split('/').slice(1);

  const renderPath = (parts: string[], depth: number = 0) => {
    return parts.map((part, idx) => {
      const isLast = idx === parts.length - 1;
      const indent = depth + (idx > 0 ? 20 : 0);
      const color = isLast ? "#495057" : "#6c757d";
      const weight = isLast ? "bold" : "normal";
      return (
        <div
          key={idx}
          style={{
            marginLeft: `${indent}px`,
            fontFamily: "-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, sans-serif",
            fontSize: "12px",
            color,
            fontWeight: weight,
            lineHeight: "1.4",
          }}
        >
          {part}
        </div>
      );
    });
  };

  return (
    <div
      style={{
        backgroundColor: "#ffffff",
        border: "1px solid #dee2e6",
        borderRadius: "8px",
        padding: "16px",
        height: "100%",
        display: "flex",
        flexDirection: "column",
      }}
    >
      <div
        style={{
          borderBottom: "1px solid #dee2e6",
          paddingBottom: "8px",
          marginBottom: "12px",
        }}
      >
        <h3
          style={{
            margin: "0 0 4px 0",
            fontSize: "14px",
            fontWeight: "600",
            color: "#495057",
          }}
        >
          {title}
        </h3>
        <div style={{ fontSize: "12px", color: "#6c757d" }}>{repoName}</div>
      </div>
      <div style={{ flex: 1, overflow: "auto" }}>{renderPath(pathParts)}</div>
    </div>
  );
};