import { SkillDefinition, SkillHistoryEntry, MCPServer, SkillFile } from '../types';

// API Base URL: in dev use same-origin (Vite proxy /v1 → 8000); else VITE_API_BASE_URL or localhost:8000.
const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL !== undefined
    ? String(import.meta.env.VITE_API_BASE_URL)
    : import.meta.env.DEV
      ? ''
      : 'http://localhost:8000';

// Backend Response Types (list returns SkillSummary-like: id, name, latest_version, namespace, ...)
interface SkillListResponse {
  items: Array<Partial<SkillDefinition> & { latest_version?: string }>;
  total: number;
}

interface HealthResponse {
  namespaces?: string[];
}

interface DraftRequest {
  id: string;
  namespace: string;
  content: string;
  files?: Array<{ path: string; content?: string; content_base64?: string }>;
}

interface DraftResult {
  skill_id: string;
  draft_path: string;
  message: string;
}

interface PublishRequest {
  id: string;
  namespace?: string;
  version: string;
  message: string;
  author?: string;
  code?: string;
  tags?: string[];
  when_to_use?: string;
}

interface PublishResult {
  success: boolean;
  skill_id?: string;
  version?: string;
  message: string;
  published_at?: string;
  journal_file?: string;
}

interface SkillFileContentResponse {
  path: string;
  content: string;
}

class ApiClient {
  private baseUrl: string;

  constructor(baseUrl: string = API_BASE_URL) {
    this.baseUrl = baseUrl;
  }

  // Generic request wrapper
  private async request<T>(
    method: string,
    path: string,
    body?: any,
    options?: RequestInit
  ): Promise<T> {
    const url = `${this.baseUrl}${path}`;
    console.log(`[API] ${method} ${url}`, body ? body : '');

    try {
      const response = await fetch(url, {
        method,
        headers: {
          'Content-Type': 'application/json',
          ...options?.headers,
        },
        body: body ? JSON.stringify(body) : undefined,
        ...options,
      });

      if (!response.ok) {
        const errorText = await response.text();
        let detail = errorText;
        try {
          const parsed = JSON.parse(errorText);
          if (typeof parsed?.detail === 'string') detail = parsed.detail;
        } catch {
          /* use raw errorText */
        }
        throw new Error(detail);
      }

      // Handle empty responses
      const text = await response.text();
      return text ? JSON.parse(text) : ({} as T);
    } catch (error) {
      console.error(`[API Error] ${method} ${path}:`, error);
      throw error;
    }
  }

  // ===== Public API Methods =====

  async getNamespaces(): Promise<string[]> {
    const health = await this.request<HealthResponse>('GET', '/health');
    const fromHealth = Array.isArray(health.namespaces)
      ? health.namespaces.filter((ns): ns is string => typeof ns === 'string' && ns.length > 0)
      : [];
    const merged = Array.from(new Set(['local', 'default', ...fromHealth]));
    return merged;
  }

  /**
   * 获取某个 namespace 的技能列表。
   */
  async getSkills(
    skip: number = 0,
    limit: number = 100,
    namespace: string = 'local'
  ): Promise<SkillDefinition[]> {
    // 使用尾部斜线，避免 FastAPI 对 /v1/skills 做 307 重定向导致 query 丢失或失败
    const path = `/v1/skills/?skip=${skip}&limit=${limit}&namespace=${encodeURIComponent(namespace)}`;
    const response = await this.request<SkillListResponse>('GET', path);
    const items = response.items || [];
    return items.map((s) => this.normalizeSkillFromBackend(s));
  }

  /**
   * 语义搜索技能。后端返回 SkillMatch[]，再按 namespace 拉取详情。
   */
  async searchSkills(
    query: string,
    limit: number = 20,
    namespace: string = 'local'
  ): Promise<SkillDefinition[]> {
    const matches = await this.request<Array<{ skill_id: string; namespace?: string }>>(
      'POST',
      '/v1/skills/query',
      { query, limit, namespace }
    );

    const skillPromises = matches.map((match) =>
      this.getSkillById(match.skill_id, match.namespace || namespace).catch(() => null)
    );

    const skills = await Promise.all(skillPromises);
    return skills.filter((s): s is SkillDefinition => s !== null);
  }

  /**
   * 获取技能详情。可选 namespace（搜索场景下从 SkillMatch.namespace 传入）。
   */
  async getSkillById(id: string, namespace: string = 'default'): Promise<SkillDefinition> {
    const path = `/v1/skills/${encodeURIComponent(id)}?namespace=${encodeURIComponent(namespace)}`;
    const raw = await this.request<SkillDefinition & { latest_version?: string }>('GET', path);
    return this.normalizeSkillFromBackend(raw);
  }

  /**
   * 获取技能指定版本详情（支持 Draft）。
   */
  async getSkillVersion(
    id: string,
    version: string,
    namespace: string = 'default'
  ): Promise<SkillDefinition> {
    const path = `/v1/skills/${encodeURIComponent(id)}/versions/${encodeURIComponent(version)}?namespace=${encodeURIComponent(namespace)}`;
    const raw = await this.request<SkillDefinition & { latest_version?: string }>('GET', path);
    return this.normalizeSkillFromBackend(raw);
  }

  /**
   * 校验 Skill ID 格式及是否已被占用（新建技能前调用）
   */
  async validateSkillId(
    skillId: string,
    namespace: string = 'local'
  ): Promise<{ valid: boolean; available: boolean; message: string }> {
    const path = `/v1/skills/validate-id?skill_id=${encodeURIComponent(skillId)}&namespace=${encodeURIComponent(namespace)}`;
    return this.request<{ valid: boolean; available: boolean; message: string }>('GET', path);
  }

  /**
   * 获取技能版本历史
   */
  async getSkillHistory(id: string, namespace: string = 'default'): Promise<SkillHistoryEntry[]> {
    const versions = await this.request<any[]>(
      'GET',
      `/v1/skills/${id}/versions?namespace=${namespace}`
    );

    // Convert backend VersionRecord to frontend SkillHistoryEntry
    return versions.map(v => ({
      version: v.version,
      timestamp: v.published_at,
      published_at: v.published_at,
      author: v.author,
      changelog: v.message,
      message: v.message,
      s3_path: v.s3_path,
    }));
  }

  /**
   * 保存草稿
   */
  async saveDraft(id: string, data: Partial<SkillDefinition>): Promise<SkillDefinition> {
    // Prefer exact SKILL.md content if caller provides it; fallback to synthesized content.
    const skillDoc = (data.files || []).find((f) => f.path === 'SKILL.md' && typeof f.content === 'string');
    const content = skillDoc?.content ?? this.buildSkillContent(data);
    const filePayloads = await Promise.all(
      (data.files || [])
        .filter((f) => f.path !== 'SKILL.md')
        .map((f) => this.toDraftFilePayload(f))
    );

    const request: DraftRequest = {
      id,
      namespace: data.namespace || 'default',
      content,
      files: filePayloads,
    };

    const result = await this.request<DraftResult>('POST', '/v1/skills/', request);

    // Return updated skill definition（用请求里的 namespace 拉取，local 保存后才能正确拿到）
    return this.getSkillById(id, data.namespace || 'default');
  }

  /**
   * 发布技能
   */
  async publishSkill(
    id: string,
    version: string,
    message: string,
    data?: Partial<SkillDefinition>
  ): Promise<PublishResult> {
    const request: PublishRequest = {
      id,
      namespace: data?.namespace || 'default',
      version,
      message,
      author: data?.author,
      tags: data?.tags,
      when_to_use: data?.when_to_use,
    };

    return this.request<PublishResult>('POST', '/v1/skills/publish', request);
  }

  /**
   * 切换技能当前版本（将 latest 指向指定版本）
   */
  async switchSkillVersion(
    id: string,
    version: string,
    namespace: string = 'default'
  ): Promise<PublishResult> {
    return this.request<PublishResult>(
      'POST',
      `/v1/skills/${encodeURIComponent(id)}/versions/${encodeURIComponent(version)}/switch?namespace=${encodeURIComponent(namespace)}`
    );
  }

  /**
   * 删除技能
   */
  async deleteSkill(id: string, namespace: string = 'default'): Promise<void> {
    await this.request('DELETE', `/v1/skills/${id}?namespace=${namespace}`);
  }

  /**
   * 获取可用工具列表（Mock for now）
   */
  async getTools(): Promise<MCPServer[]> {
    // TODO: Implement backend endpoint for tools
    // For now, return mock data
    return [
      {
        serverName: "FileSystem",
        status: "connected",
        tools: [
          { name: "read_file", description: "Reads a file from the local system" },
          { name: "write_file", description: "Writes content to a file" },
          { name: "list_directory", description: "Lists files in a directory" }
        ]
      }
    ];
  }

  /**
   * AI生成技能内容（Mock for now）
   */
  async generateSkillContent(prompt: string): Promise<Partial<SkillDefinition>> {
    // TODO: Implement backend endpoint for AI generation
    return {
      description: `Generated skill based on: ${prompt}`,
      instruction: `# ${prompt}\n\nThis skill was auto-generated.\n\n## Logic\n1. Analyze input\n2. Process data\n3. Return result`,
      when_to_use: `Use this when the user asks about ${prompt}.`,
      allowed_tools: ['read_file'],
      tags: ['auto-generated']
    };
  }

  // ===== File Management APIs =====

  async getSkillFiles(id: string, namespace: string = 'local'): Promise<SkillFile[]> {
    const skill = await this.getSkillById(id, namespace);
    return skill.files || [];
  }

  async getSkillFileContent(
    id: string,
    path: string,
    namespace: string = 'default',
    version?: string
  ): Promise<string> {
    let apiPath = `/v1/skills/${encodeURIComponent(id)}/files/content?path=${encodeURIComponent(path)}&namespace=${encodeURIComponent(namespace)}`;
    if (version) {
      apiPath += `&version=${encodeURIComponent(version)}`;
    }
    const response = await this.request<SkillFileContentResponse>('GET', apiPath);
    return response.content ?? '';
  }

  async uploadFile(id: string, file: File, path: string): Promise<SkillFile> {
    // TODO: Implement file upload endpoint
    const content = await file.text();
    return {
      path,
      content,
      type: this.detectFileType(path),
      language: this.detectLanguage(path)
    };
  }

  async updateFile(id: string, path: string, content: string): Promise<void> {
    // TODO: Implement file update endpoint
    console.log(`[API] Update file ${path} for skill ${id}`);
  }

  async deleteFile(id: string, path: string): Promise<void> {
    // TODO: Implement file delete endpoint
    console.log(`[API] Delete file ${path} for skill ${id}`);
  }

  async createFile(id: string, path: string, content: string = ''): Promise<SkillFile> {
    // TODO: Implement file creation endpoint
    return {
      path,
      content,
      type: this.detectFileType(path),
      language: this.detectLanguage(path)
    };
  }

  // ===== Helper Methods =====

  /** 将后端返回的 list/detail 统一为前端 SkillDefinition（version、namespace 等） */
  private normalizeSkillFromBackend(
    s: Partial<SkillDefinition> & { latest_version?: string }
  ): SkillDefinition {
    return {
      id: s.id ?? '',
      name: s.name ?? s.id ?? '',
      version: s.version ?? s.latest_version ?? '1.0.0',
      description: s.description ?? '',
      when_to_use: s.when_to_use ?? '',
      allowed_tools: s.allowed_tools ?? (s as any).required_tools ?? [],
      ttl: s.ttl ?? 0,
      instruction: s.instruction ?? '',
      metadata: s.metadata,
      files: s.files,
      tags: s.tags ?? [],
      author: s.author,
      last_updated: s.last_updated,
      install_count: s.install_count,
      namespace: s.namespace ?? 'default',
    };
  }

  private buildSkillContent(data: Partial<SkillDefinition>): string {
    if (typeof data.metadata === 'string' && data.metadata.trim()) {
      const yaml = data.metadata.trim().replace(/^---\s*\n?/, '').replace(/\n?---\s*$/, '');
      const body = data.instruction || '';
      return `---\n${yaml}\n---\n\n${body}`;
    }

    // Build SKILL.md content from definition
    const frontmatter = `---
name: ${data.name || data.id || 'unnamed'}
description: "${data.description || ''}"
when_to_use: "${data.when_to_use || ''}"
allowed_tools: ${JSON.stringify(data.allowed_tools || [])}
tags: ${JSON.stringify(data.tags || [])}
author: ${data.author || 'unknown'}
---

`;
    return frontmatter + (data.instruction || '');
  }

  private async toDraftFilePayload(
    file: SkillFile
  ): Promise<{ path: string; content?: string; content_base64?: string }> {
    const raw = file.content ?? '';
    if (typeof raw === 'string' && raw.startsWith('blob:')) {
      const response = await fetch(raw);
      if (!response.ok) {
        throw new Error(`Failed to read binary file blob for ${file.path}`);
      }
      const arrayBuffer = await response.arrayBuffer();
      return {
        path: file.path,
        content_base64: this.arrayBufferToBase64(arrayBuffer),
      };
    }

    if (typeof raw === 'string' && raw.startsWith('data:') && raw.includes(';base64,')) {
      const parts = raw.split(';base64,');
      return {
        path: file.path,
        content_base64: parts.length > 1 ? parts[1] : '',
      };
    }

    return {
      path: file.path,
      content: typeof raw === 'string' ? raw : '',
    };
  }

  private arrayBufferToBase64(buffer: ArrayBuffer): string {
    const bytes = new Uint8Array(buffer);
    const chunkSize = 0x8000;
    let binary = '';
    for (let i = 0; i < bytes.length; i += chunkSize) {
      const chunk = bytes.subarray(i, i + chunkSize);
      binary += String.fromCharCode(...chunk);
    }
    return btoa(binary);
  }

  private detectFileType(path: string): SkillFile['type'] {
    if (path === 'SKILL.md') return 'skill';
    if (path === 'LICENSE.txt' || path === 'LICENSE') return 'license';
    if (path.startsWith('scripts/')) return 'script';
    if (path.startsWith('reference/') || path.startsWith('resources/')) return 'resource';
    return 'other';
  }

  private detectLanguage(path: string): string {
    const ext = path.split('.').pop()?.toLowerCase();
    const langMap: Record<string, string> = {
      'md': 'markdown',
      'py': 'python',
      'js': 'javascript',
      'ts': 'typescript',
      'json': 'json',
      'yaml': 'yaml',
      'yml': 'yaml',
      'txt': 'plaintext',
      'sh': 'shell',
      'bash': 'shell'
    };
    return langMap[ext || ''] || 'plaintext';
  }

}

export const api = new ApiClient();
