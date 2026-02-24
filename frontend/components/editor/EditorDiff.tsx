import React from 'react';
import { useTranslation } from 'react-i18next';
import { DiffEditor } from '@monaco-editor/react';
import { YamlHelper } from '../../lib/yamlHelper';
import type { PendingChange } from '../../hooks/useCreateSkillChat';

/** 统一换行符并去掉末尾多余空行，避免 diff 把整份内容当成“全部新增” */
function normalizeForDiff(text: string): string {
    if (text == null || text === '') return '';
    const oneLine = String(text).replace(/\r\n/g, '\n').replace(/\r/g, '\n');
    return oneLine.replace(/\n+$/, '\n');
}

interface EditorDiffProps {
    activeFile: string;
    activeFileLanguage: string;
    skill: any;
    yamlContent: string;
    mdContent: string;
    fileContents: Record<string, string>;
    pendingChange?: PendingChange;
}

export const EditorDiff = ({
    activeFile,
    activeFileLanguage,
    skill,
    yamlContent,
    mdContent,
    fileContents,
    pendingChange
}: EditorDiffProps) => {
    const { t } = useTranslation();
    const savedValue =
        activeFile === 'SKILL.md'
            ? (skill.files?.find((f: any) => f.path === 'SKILL.md')?.content || skill.instruction || '')
            : (skill.files?.find((f: any) => f.path === activeFile)?.content || '');

    const draftValue =
        activeFile === 'SKILL.md'
            ? YamlHelper.combineFrontmatter(yamlContent, mdContent)
            : (fileContents[activeFile] || '');

    const isPendingPreview = Boolean(pendingChange);
    const rawOriginal = isPendingPreview ? draftValue : savedValue;
    const rawModified = isPendingPreview
        ? (pendingChange?.op === 'delete' ? '' : (pendingChange?.content ?? ''))
        : draftValue;
    const originalValue = normalizeForDiff(rawOriginal);
    const modifiedValue = normalizeForDiff(rawModified);

    const headerText = isPendingPreview
        ? t('editor.comparingPending', { activeFile })
        : t('editor.comparingSaved', { activeFile });

    return (
        <div className="w-full h-full">
            <div className="h-7 bg-surface border-b border-border flex items-center px-3 py-1 text-[10px] text-text-muted font-mono">
                {headerText}
            </div>
            <DiffEditor
                height="calc(100% - 32px)"
                original={originalValue}
                modified={modifiedValue}
                language={activeFileLanguage}
                theme="vs-dark"
                options={{ originalEditable: false, readOnly: true, renderSideBySide: true }}
            />
        </div>
    );
};
