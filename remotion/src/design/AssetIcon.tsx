import React from "react";
import {
  Server,
  Database,
  Layers,
  FileCode2,
  Terminal,
  FolderTree,
  GitBranch,
  Globe,
  Cpu,
  ArrowRightLeft,
  Box,
  LucideIcon,
} from "lucide-react";
import { COLORS } from "./tokens";

export type AssetKind =
  | "server"
  | "database"
  | "queue"
  | "file"
  | "terminal"
  | "folder"
  | "git"
  | "api"
  | "cpu"
  | "transform"
  | "module";

const ICON_MAP: Record<AssetKind, LucideIcon> = {
  server: Server,
  database: Database,
  queue: Layers,
  file: FileCode2,
  terminal: Terminal,
  folder: FolderTree,
  git: GitBranch,
  api: Globe,
  cpu: Cpu,
  transform: ArrowRightLeft,
  module: Box,
};

export const AssetIcon: React.FC<{
  kind?: AssetKind;
  size?: number;
  color?: string;
}> = ({ kind = "module", size = 20, color = COLORS.textPrimary }) => {
  const Icon = ICON_MAP[kind] ?? Box;
  return <Icon size={size} color={color} strokeWidth={1.85} />;
};
