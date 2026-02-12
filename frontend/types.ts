// 文件分类类型
export type FileCategory = 'markdown' | 'office' | 'image' | 'video_audio' | 'csv' | 'binary' | 'plaintext';

// 文件类型
export interface SkillFile {
  path: string;           // 相对路径,如 "SKILL.md", "reference/example.md"
  content?: string;       // 文件内容（按需加载）
  type: 'skill' | 'resource' | 'script' | 'license' | 'other';
  language?: string;      // 用于编辑器语法高亮
  category?: FileCategory; // 文件分类(用于持久化检测结果,避免重复分析)
}

export interface SkillDefinition {
  id: string;
  name: string;
  version: string;
  description: string;
  when_to_use: string;
  allowed_tools: string[];
  ttl: number;
  instruction: string;    // SKILL.md 的 markdown 部分
  metadata?: string;      // SKILL.md 的 YAML frontmatter 部分
  files?: SkillFile[];    // 所有关联文件
  tags: string[];
  author?: string;        // 可选，后端可能不提供
  last_updated?: string;  // 可选，后端可能不提供
  install_count?: number; // 可选，后端可能不提供
  namespace?: string;     // 后端支持的命名空间
}

export interface SkillHistoryEntry {
  version: string;
  timestamp?: string;       // 兼容前端
  published_at?: string;    // 后端使用的字段名
  author?: string;          // 可选
  changelog?: string;       // 兼容前端
  message?: string;         // 后端使用的字段名
  s3_path?: string;         // 后端额外字段
}

export interface MCPTool {
  name: string;
  description: string;
  inputSchema?: Record<string, any>;
}

export interface MCPServer {
  serverName: string;
  status: 'connected' | 'disconnected';
  tools: MCPTool[];
  subScopes?: MCPServer[]; // For nested structures
}

export type SkillViewMode = 'list' | 'grid';
export type EditorTab = 'editor' | 'preview' | 'diff' | 'history';

// Zod-like schema inference (simplified for type file)
export interface SkillValidationError {
  field: string;
  message: string;
}
