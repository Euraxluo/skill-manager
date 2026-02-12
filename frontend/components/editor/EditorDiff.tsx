import { DiffEditor } from '@monaco-editor/react';
import { YamlHelper } from '../../lib/yamlHelper';

interface EditorDiffProps {
    activeFile: string;
    activeFileLanguage: string;
    skill: any;
    yamlContent: string;
    mdContent: string;
    fileContents: Record<string, string>;
}

export const EditorDiff = ({
    activeFile,
    activeFileLanguage,
    skill,
    yamlContent,
    mdContent,
    fileContents
}: EditorDiffProps) => {
    return (
        <div className="w-full h-full">
            <div className="h-8 bg-surface border-b border-border flex items-center px-4 text-xs text-text-muted">
                Comparing: {activeFile} (Saved vs Draft)
            </div>
            <DiffEditor
                height="calc(100% - 32px)"
                original={
                    activeFile === 'SKILL.md'
                        ? (skill.files?.find((f: any) => f.path === 'SKILL.md')?.content || skill.instruction || '')
                        : (skill.files?.find((f: any) => f.path === activeFile)?.content || '')
                }
                modified={
                    activeFile === 'SKILL.md'
                        ? YamlHelper.combineFrontmatter(yamlContent, mdContent)
                        : (fileContents[activeFile] || '')
                }
                language={activeFileLanguage}
                theme="vs-dark"
                options={{ originalEditable: false, readOnly: true, renderSideBySide: true }}
            />
        </div>
    );
};
