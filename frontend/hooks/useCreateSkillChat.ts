import { useState, useCallback, useRef, useEffect, useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import type { Dispatch, SetStateAction } from 'react';
import { YamlHelper } from '../lib/yamlHelper';
import type { SkillFile } from '../types';

export type ChatMessageRole = 'user' | 'assistant' | 'system' | 'tool';
export interface ChatMessage {
  id: string;
  role: ChatMessageRole;
  content: string;
  tool_call_id?: string;
  name?: string;
  tool_calls?: Array<{ id: string; type: string; function: { name: string; arguments: string } }>;
}

interface ToolCall {
  id: string;
  type: 'function';
  function: {
    name: string;
    arguments: string;
  };
}

interface ModelMessage {
  role: 'system' | 'user' | 'assistant' | 'tool';
  content?: string;
  tool_call_id?: string;
  name?: string;
  tool_calls?: ToolCall[];
}

interface ChatCompletionResponse {
  choices?: Array<{
    message?: {
      role?: string;
      content?: string | Array<{ type?: string; text?: string }>;
      tool_calls?: ToolCall[];
    };
  }>;
}

export interface PendingChange {
  path: string;
  op: 'upsert' | 'delete';
  content?: string;
}

export interface PendingChangeSummary {
  path: string;
  status: 'added' | 'modified' | 'deleted';
  addedLines: number;
  deletedLines: number;
}

type PendingChangeMap = Record<string, PendingChange>;

interface EditorSnapshot {
  activeFile: string;
  yamlContent: string;
  mdContent: string;
  files: SkillFile[];
  fileContents: Record<string, string>;
}

interface UseCreateSkillChatArgs extends EditorSnapshot {
  setYamlContent: (content: string) => void;
  setMdContent: (content: string) => void;
  setFiles: Dispatch<SetStateAction<SkillFile[]>>;
  setFileContents: Dispatch<SetStateAction<Record<string, string>>>;
}

const OPENAI_BASE_URL = String(import.meta.env.VITE_OPENAI_BASE_URL || 'https://api.openai.com/v1').replace(/\/+$/, '');
const OPENAI_MODEL = String(import.meta.env.VITE_OPENAI_MODEL || 'gpt-4o-mini');

const CREATE_SKILL_SYSTEM_PROMPT = `你是一个 Skill 生成助手。
目标：用户输入很短描述，也要自动生成可用的完整 Skill 文件结构。

行为要求：
1. 不追问，直接给出可执行结果。
2. 优先通过工具改文件，不要只口头描述。
3. 当用户已有编辑内容时，必须在现有内容基础上续写或改写。
4. 当用户变更技能功能时，若某些脚本(scripts/*)、文档(references/*)等已不再需要，应使用 delete_file 工具删除这些过时文件，保持技能目录精简。
5. 输出简洁。

文件规范：
- SKILL.md 必须含 YAML frontmatter 与 markdown 正文，且不可删除。
- frontmatter 字段仅允许: name, description, when_to_use, allowed_tools。
- 可按需创建或删除 references/*.md、scripts/*.py 等；不需要的文件应删除。`;

const TOOLS_OPENAI = [
  {
    type: 'function',
    function: {
      name: 'create_file',
      description: 'Create or overwrite a file.',
      parameters: {
        type: 'object',
        properties: {
          path: { type: 'string' },
          content: { type: 'string' },
        },
        required: ['path', 'content'],
      },
    },
  },
  {
    type: 'function',
    function: {
      name: 'edit_file',
      description: 'Replace entire content of a file.',
      parameters: {
        type: 'object',
        properties: {
          path: { type: 'string' },
          content: { type: 'string' },
        },
        required: ['path', 'content'],
      },
    },
  },
  {
    type: 'function',
    function: {
      name: 'delete_file',
      description: 'Delete a file that is no longer needed (e.g. obsolete scripts, references). Use this when the user changes the skill functionality and some existing files become redundant. Cannot delete SKILL.md.',
      parameters: {
        type: 'object',
        properties: {
          path: { type: 'string', description: 'File path to delete, e.g. scripts/old_script.py or references/obsolete.md' },
        },
        required: ['path'],
      },
    },
  },
  {
    type: 'function',
    function: {
      name: 'list_files',
      description: 'List file paths.',
      parameters: {
        type: 'object',
        properties: {},
      },
    },
  },
  {
    type: 'function',
    function: {
      name: 'read_file',
      description: 'Read file content.',
      parameters: {
        type: 'object',
        properties: {
          path: { type: 'string' },
        },
        required: ['path'],
      },
    },
  },
] as const;

const detectLanguage = (path: string): string => {
  const ext = path.split('.').pop()?.toLowerCase() || '';
  const map: Record<string, string> = {
    md: 'markdown',
    ts: 'typescript',
    tsx: 'typescript',
    js: 'javascript',
    jsx: 'javascript',
    json: 'json',
    py: 'python',
    html: 'html',
    css: 'css',
    sh: 'shell',
    bash: 'shell',
    yml: 'yaml',
    yaml: 'yaml',
  };
  return map[ext] || 'plaintext';
};

const detectFileType = (path: string): SkillFile['type'] => {
  if (path === 'SKILL.md') return 'skill';
  if (path.startsWith('scripts/')) return 'script';
  if (
    path.startsWith('references/') ||
    path.startsWith('reference/') ||
    path.startsWith('resources/') ||
    path.startsWith('assets/')
  ) {
    return 'resource';
  }
  return 'other';
};

function generateId(): string {
  return Math.random().toString(36).slice(2, 11);
}

function buildWorkspaceFromSnapshot(snapshot: EditorSnapshot): Record<string, string> {
  const workspace: Record<string, string> = {
    'SKILL.md': YamlHelper.combineFrontmatter(snapshot.yamlContent, snapshot.mdContent),
  };

  for (const file of snapshot.files) {
    if (file.path === 'SKILL.md') continue;
    const content = snapshot.fileContents[file.path] ?? file.content ?? '';
    workspace[file.path] = content;
  }

  return workspace;
}

function applyPendingChangesToWorkspace(
  baseWorkspace: Record<string, string>,
  pendingChanges: PendingChangeMap
): Record<string, string> {
  const workspace = { ...baseWorkspace };
  for (const change of Object.values(pendingChanges)) {
    if (change.op === 'delete') {
      delete workspace[change.path];
      continue;
    }
    workspace[change.path] = change.content ?? '';
  }
  return workspace;
}

function estimateLineDelta(before: string, after: string): { added: number; deleted: number } {
  const a = before.split('\n');
  const b = after.split('\n');
  let i = 0;
  let j = 0;
  let added = 0;
  let deleted = 0;

  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) {
      i += 1;
      j += 1;
      continue;
    }
    if (i + 1 < a.length && a[i + 1] === b[j]) {
      deleted += 1;
      i += 1;
      continue;
    }
    if (j + 1 < b.length && a[i] === b[j + 1]) {
      added += 1;
      j += 1;
      continue;
    }
    added += 1;
    deleted += 1;
    i += 1;
    j += 1;
  }

  deleted += a.length - i;
  added += b.length - j;
  return { added, deleted };
}

function summarizePendingChanges(
  baseWorkspace: Record<string, string>,
  pendingChanges: PendingChangeMap
): PendingChangeSummary[] {
  const summaries: PendingChangeSummary[] = [];

  for (const change of Object.values(pendingChanges)) {
    if (change.op === 'delete') {
      const before = baseWorkspace[change.path] ?? '';
      summaries.push({
        path: change.path,
        status: 'deleted',
        addedLines: 0,
        deletedLines: before ? before.split('\n').length : 0,
      });
      continue;
    }

    const before = baseWorkspace[change.path];
    const after = change.content ?? '';
    if (before === undefined) {
      summaries.push({
        path: change.path,
        status: 'added',
        addedLines: after ? after.split('\n').length : 0,
        deletedLines: 0,
      });
      continue;
    }

    const delta = estimateLineDelta(before, after);
    summaries.push({
      path: change.path,
      status: 'modified',
      addedLines: delta.added,
      deletedLines: delta.deleted,
    });
  }

  return summaries.sort((a, b) => a.path.localeCompare(b.path));
}

function buildContextMessage(snapshot: EditorSnapshot, pendingChanges: PendingChangeMap, t: (key: string) => string): string {
  const baseWorkspace = buildWorkspaceFromSnapshot(snapshot);
  const workspace = applyPendingChangesToWorkspace(baseWorkspace, pendingChanges);
  const allPaths = Object.keys(workspace).sort();
  const focusPaths = Array.from(new Set(['SKILL.md', snapshot.activeFile].filter(Boolean)));
  const contentSections = focusPaths
    .filter((path) => workspace[path] !== undefined)
    .map((path) => `### ${path}\n${workspace[path].slice(0, 8000)}`);

  return [
    t('rightPanel.contextTitle'),
    t('rightPanel.contextGuidance'),
    `active_file: ${snapshot.activeFile || 'SKILL.md'}`,
    `all_files: ${allPaths.join(', ')}`,
    '',
    ...contentSections,
  ].join('\n');
}

function messageContentToText(content: string | Array<{ type?: string; text?: string }> | undefined): string {
  if (typeof content === 'string') return content;
  if (!Array.isArray(content)) return '';
  return content
    .map((part) => (part?.type === 'text' && typeof part.text === 'string' ? part.text : ''))
    .join('\n')
    .trim();
}

function toModelMessage(message: ChatMessage): ModelMessage {
  if (message.role === 'assistant') {
    return {
      role: 'assistant',
      content: message.content || '',
      tool_calls: message.tool_calls,
    };
  }
  if (message.role === 'tool') {
    return {
      role: 'tool',
      content: message.content || '',
      tool_call_id: message.tool_call_id || '',
      name: message.name,
    };
  }
  return {
    role: message.role === 'system' ? 'system' : 'user',
    content: message.content || '',
  };
}

async function chatWithOpenAI(messages: ModelMessage[], t: (key: string, options?: any) => string): Promise<{ content: string; toolCalls: ToolCall[] }> {
  const apiKey = String(import.meta.env.VITE_OPENAI_API_KEY || '').trim();
  if (!apiKey) {
    throw new Error(t('rightPanel.apiKeyMissing'));
  }

  const response = await fetch(`${OPENAI_BASE_URL}/chat/completions`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${apiKey}`,
    },
    body: JSON.stringify({
      model: OPENAI_MODEL,
      messages,
      tools: TOOLS_OPENAI,
      tool_choice: 'auto',
      temperature: 0.2,
    }),
  });

  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || t('rightPanel.requestFailed', { status: response.status }));
  }

  const payload = (await response.json()) as ChatCompletionResponse;
  const choice = payload.choices?.[0]?.message;
  if (!choice) {
    throw new Error(t('rightPanel.modelResponseEmpty'));
  }

  return {
    content: messageContentToText(choice.content),
    toolCalls: Array.isArray(choice.tool_calls) ? choice.tool_calls : [],
  };
}

function tryParseJsonObject(raw: string): Record<string, unknown> {
  try {
    const parsed = JSON.parse(raw);
    if (parsed && typeof parsed === 'object') return parsed as Record<string, unknown>;
  } catch {
    // Ignore malformed tool args.
  }
  return {};
}

export function useCreateSkillChat({
  activeFile,
  yamlContent,
  mdContent,
  files,
  fileContents,
  setYamlContent,
  setMdContent,
  setFiles,
  setFileContents,
}: UseCreateSkillChatArgs) {
  const { t } = useTranslation();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [pendingChanges, setPendingChanges] = useState<PendingChangeMap>({});
  const [isLoading, setIsLoading] = useState(false);
  const [streamError, setStreamError] = useState<string | null>(null);

  const messagesRef = useRef<ChatMessage[]>([]);
  const pendingRef = useRef<PendingChangeMap>({});
  const snapshotRef = useRef<EditorSnapshot>({
    activeFile,
    yamlContent,
    mdContent,
    files,
    fileContents,
  });

  useEffect(() => {
    messagesRef.current = messages;
  }, [messages]);

  useEffect(() => {
    pendingRef.current = pendingChanges;
  }, [pendingChanges]);

  useEffect(() => {
    snapshotRef.current = {
      activeFile,
      yamlContent,
      mdContent,
      files,
      fileContents,
    };
  }, [activeFile, yamlContent, mdContent, files, fileContents]);

  const normalizePendingChange = useCallback(
    (path: string, change: PendingChange, nextPending: PendingChangeMap, baseWorkspace: Record<string, string>) => {
      const baseContent = baseWorkspace[path];
      if (change.op === 'delete') {
        if (baseContent === undefined) {
          delete nextPending[path];
          return;
        }
        nextPending[path] = change;
        return;
      }

      const nextContent = change.content ?? '';
      if (baseContent !== undefined && baseContent === nextContent) {
        delete nextPending[path];
        return;
      }
      nextPending[path] = { path, op: 'upsert', content: nextContent };
    },
    []
  );

  const executeTool = useCallback(
    (
      toolCall: ToolCall,
      nextPending: PendingChangeMap,
      baseWorkspace: Record<string, string>
    ): string => {
      const name = toolCall.function.name;
      const args = tryParseJsonObject(toolCall.function.arguments);
      const mergedWorkspace = applyPendingChangesToWorkspace(baseWorkspace, nextPending);

      try {
        if (name === 'create_file' || name === 'edit_file') {
          const path = String(args.path ?? '').trim();
          if (!path) {
            return JSON.stringify({ success: false, error: 'path is required' });
          }
          const content = String(args.content ?? '');
          normalizePendingChange(path, { path, op: 'upsert', content }, nextPending, baseWorkspace);
          return JSON.stringify({ success: true, path });
        }

        if (name === 'delete_file') {
          const path = String(args.path ?? '').trim();
          if (!path || path === 'SKILL.md') {
            return JSON.stringify({ success: false, error: 'invalid path' });
          }
          normalizePendingChange(path, { path, op: 'delete' }, nextPending, baseWorkspace);
          return JSON.stringify({ success: true, path });
        }

        if (name === 'list_files') {
          return JSON.stringify({ paths: Object.keys(mergedWorkspace).sort() });
        }

        if (name === 'read_file') {
          const path = String(args.path ?? '').trim();
          return JSON.stringify({ path, content: mergedWorkspace[path] ?? '' });
        }

        return JSON.stringify({ success: false, error: `Unknown tool: ${name}` });
      } catch (error) {
        return JSON.stringify({ success: false, error: String(error) });
      }
    },
    [normalizePendingChange]
  );

  const sendMessage = useCallback(
    async (userContent: string) => {
      const text = userContent.trim();
      if (!text || isLoading) return;

      const userMessage: ChatMessage = {
        id: generateId(),
        role: 'user',
        content: text,
      };
      setMessages((prev) => [...prev, userMessage]);
      setIsLoading(true);
      setStreamError(null);

      const snapshot = snapshotRef.current;
      const baseWorkspace = buildWorkspaceFromSnapshot(snapshot);
      let currentMessages: ChatMessage[] = [...messagesRef.current, userMessage];
      const nextPending: PendingChangeMap = { ...pendingRef.current };

      try {
        for (let i = 0; i < 8; i += 1) {
          const modelMessages: ModelMessage[] = [
            { role: 'system', content: t('rightPanel.systemPrompt') },
            { role: 'system', content: buildContextMessage(snapshot, nextPending, t) },
            ...currentMessages.map(toModelMessage),
          ];

          const completion = await chatWithOpenAI(modelMessages, t);
          const assistantMessage: ChatMessage = {
            id: generateId(),
            role: 'assistant',
            content: completion.content,
            tool_calls: completion.toolCalls.length > 0 ? completion.toolCalls : undefined,
          };

          setMessages((prev) => [...prev, assistantMessage]);
          currentMessages = [...currentMessages, assistantMessage];

          if (completion.toolCalls.length === 0) break;

          const toolMessages: ChatMessage[] = completion.toolCalls.map((toolCall) => ({
            id: generateId(),
            role: 'tool',
            content: executeTool(toolCall, nextPending, baseWorkspace),
            tool_call_id: toolCall.id,
            name: toolCall.function.name,
          }));

          setMessages((prev) => [...prev, ...toolMessages]);
          currentMessages = [...currentMessages, ...toolMessages];
        }

        setPendingChanges(nextPending);
      } catch (error) {
        setStreamError(error instanceof Error ? error.message : String(error));
      } finally {
        setIsLoading(false);
      }
    },
    [executeTool, isLoading]
  );

  const applyPendingChangesToSkill = useCallback(() => {
    const changes = pendingRef.current;
    if (!Object.keys(changes).length) return;

    const skillChange = changes['SKILL.md'];
    if (skillChange && skillChange.op === 'upsert' && typeof skillChange.content === 'string') {
      const { yaml, markdown } = YamlHelper.extractFrontmatter(skillChange.content);
      setYamlContent(yaml);
      setMdContent(markdown);
    }

    setFiles((prev) => {
      const nextByPath = new Map(prev.map((file) => [file.path, file]));
      for (const change of Object.values(changes)) {
        if (change.path === 'SKILL.md') continue;

        if (change.op === 'delete') {
          nextByPath.delete(change.path);
          continue;
        }

        const current = nextByPath.get(change.path);
        nextByPath.set(change.path, {
          ...(current || {}),
          path: change.path,
          type: current?.type || detectFileType(change.path),
          language: current?.language || detectLanguage(change.path),
        });
      }
      return Array.from(nextByPath.values());
    });

    setFileContents((prev) => {
      const next = { ...prev };
      for (const change of Object.values(changes)) {
        if (change.path === 'SKILL.md') continue;

        if (change.op === 'delete') {
          delete next[change.path];
          continue;
        }
        next[change.path] = change.content ?? '';
      }
      return next;
    });

    setPendingChanges({});
  }, [setFileContents, setFiles, setMdContent, setYamlContent]);

  const discardPendingChanges = useCallback(() => {
    setPendingChanges({});
  }, []);

  const clearConversation = useCallback(() => {
    setMessages([]);
    setStreamError(null);
  }, []);

  const pendingChangeSummaries = useMemo(() => {
    const baseWorkspace = buildWorkspaceFromSnapshot({
      activeFile,
      yamlContent,
      mdContent,
      files,
      fileContents,
    });
    return summarizePendingChanges(baseWorkspace, pendingChanges);
  }, [activeFile, yamlContent, mdContent, files, fileContents, pendingChanges]);

  const pendingChangeMap = useMemo(() => {
    const map: Record<string, PendingChangeSummary> = {};
    for (const summary of pendingChangeSummaries) {
      map[summary.path] = summary;
    }
    return map;
  }, [pendingChangeSummaries]);

  return {
    messages,
    isLoading,
    streamError,
    pendingChanges: pendingChangeSummaries,
    pendingChangeMap,
    pendingRawChanges: pendingChanges,
    sendMessage,
    applyPendingChangesToSkill,
    discardPendingChanges,
    clearConversation,
  };
}
