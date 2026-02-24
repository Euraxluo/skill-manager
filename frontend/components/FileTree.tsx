import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ChevronRight, ChevronDown, FileText, Folder, FolderOpen, Trash2, Plus } from 'lucide-react';
import { SkillFile } from '../types';
import { cn } from '../lib/utils';
import type { PendingChangeSummary } from '../hooks/useCreateSkillChat';

interface FileNode {
    name: string;
    path: string;
    type: 'file' | 'directory';
    children?: FileNode[];
    file?: SkillFile;
}

interface FileTreeProps {
    files: SkillFile[];
    activeFile: string;
    onFileSelect: (path: string) => void;
    onFileDelete?: (path: string) => void;
    onFileCreate?: (path: string, isDirectory: boolean) => void;
    pendingChangeMap?: Record<string, PendingChangeSummary>;
}

// 构建文件树结构
function buildFileTree(files: SkillFile[]): FileNode[] {
    const root: FileNode[] = [];
    const dirMap = new Map<string, FileNode>();

    files.forEach(file => {
        const parts = file.path.split('/');
        let currentPath = '';

        for (let i = 0; i < parts.length; i++) {
            const part = parts[i];
            const parentPath = currentPath;
            currentPath = currentPath ? `${currentPath}/${part}` : part;

            const isFile = i === parts.length - 1;

            if (isFile) {
                // 创建文件节点
                const fileNode: FileNode = {
                    name: part,
                    path: currentPath,
                    type: 'file',
                    file
                };

                if (parentPath) {
                    const parent = dirMap.get(parentPath);
                    if (parent) {
                        parent.children = parent.children || [];
                        parent.children.push(fileNode);
                    }
                } else {
                    root.push(fileNode);
                }
            } else {
                // 创建或获取目录节点
                if (!dirMap.has(currentPath)) {
                    const dirNode: FileNode = {
                        name: part,
                        path: currentPath,
                        type: 'directory',
                        children: []
                    };

                    dirMap.set(currentPath, dirNode);

                    if (parentPath) {
                        const parent = dirMap.get(parentPath);
                        if (parent) {
                            parent.children = parent.children || [];
                            parent.children.push(dirNode);
                        }
                    } else {
                        root.push(dirNode);
                    }
                }
            }
        }
    });

    return root;
}

const FileTreeNode: React.FC<{
    node: FileNode;
    activeFile: string;
    onFileSelect: (path: string) => void;
    onFileDelete?: (path: string) => void;
    pendingChangeMap?: Record<string, PendingChangeSummary>;
    level: number;
}> = ({ node, activeFile, onFileSelect, onFileDelete, pendingChangeMap, level }) => {
    const [isExpanded, setIsExpanded] = useState(true);
    const isActive = node.type === 'file' && node.path === activeFile;
    const pending = node.type === 'file' ? pendingChangeMap?.[node.path] : undefined;

    const handleClick = () => {
        if (node.type === 'file') {
            onFileSelect(node.path);
        } else {
            setIsExpanded(!isExpanded);
        }
    };

    const handleDelete = (e: React.MouseEvent) => {
        e.stopPropagation();
        if (onFileDelete && node.type === 'file') {
            onFileDelete(node.path);
        }
    };

    return (
        <div>
            <div
                className={cn(
                    "flex items-center gap-1 px-2 py-0.5 text-xs cursor-pointer hover:bg-surface/50 group",
                    isActive && "bg-primary/20 text-primary",
                    pending?.status === 'added' && 'bg-green-500/10',
                    pending?.status === 'modified' && 'bg-amber-500/10',
                    pending?.status === 'deleted' && 'bg-red-500/10'
                )}
                style={{ paddingLeft: `${level * 10 + 6}px` }}
                onClick={handleClick}
            >
                {node.type === 'directory' ? (
                    <>
                        {isExpanded ? (
                            <ChevronDown className="w-2.5 h-2.5 text-text-muted shrink-0" />
                        ) : (
                            <ChevronRight className="w-2.5 h-2.5 text-text-muted shrink-0" />
                        )}
                        {isExpanded ? (
                            <FolderOpen className="w-3.5 h-3.5 text-yellow-500 shrink-0" />
                        ) : (
                            <Folder className="w-3.5 h-3.5 text-yellow-500 shrink-0" />
                        )}
                    </>
                ) : (
                    <>
                        <div className="w-2.5 shrink-0" />
                        <FileText className="w-3.5 h-3.5 text-blue-400 shrink-0" />
                    </>
                )}
                <span className={cn("flex-1 truncate min-w-0", isActive ? "font-semibold" : "text-text")}>
                    {node.name}
                </span>
                {pending && (
                    <div className="flex items-center gap-0.5 mr-0.5 shrink-0">
                        <span
                            className={cn(
                                'text-[10px] px-1 rounded border font-semibold',
                                pending.status === 'added' && 'text-green-300 border-green-500/40 bg-green-500/10',
                                pending.status === 'modified' && 'text-amber-300 border-amber-500/40 bg-amber-500/10',
                                pending.status === 'deleted' && 'text-red-300 border-red-500/40 bg-red-500/10'
                            )}
                        >
                            {pending.status === 'added' ? 'A' : pending.status === 'deleted' ? 'D' : 'M'}
                        </span>
                        <span className="text-[10px] text-green-300">+{pending.addedLines}</span>
                        <span className="text-[10px] text-red-300">-{pending.deletedLines}</span>
                    </div>
                )}
                {node.type === 'file' && node.path !== 'SKILL.md' && onFileDelete && (
                    <button
                        onClick={handleDelete}
                        className="opacity-0 group-hover:opacity-100 p-0.5 hover:bg-red-500/20 rounded shrink-0"
                    >
                        <Trash2 className="w-2.5 h-2.5 text-red-400" />
                    </button>
                )}
            </div>
            {node.type === 'directory' && isExpanded && node.children && (
                <div>
                    {node.children.map((child) => (
                        <FileTreeNode
                            key={child.path}
                            node={child}
                            activeFile={activeFile}
                            onFileSelect={onFileSelect}
                            onFileDelete={onFileDelete}
                            pendingChangeMap={pendingChangeMap}
                            level={level + 1}
                        />
                    ))}
                </div>
            )}
        </div>
    );
};

export const FileTree: React.FC<FileTreeProps> = ({
    files,
    activeFile,
    onFileSelect,
    onFileDelete,
    onFileCreate,
    pendingChangeMap
}) => {
    const { t } = useTranslation();
    const tree = buildFileTree(files);

    return (
        <div className="flex-1 min-h-0 flex flex-col bg-[#0F1117] border-r border-border">
            <div className="px-2 py-1.5 border-b border-border flex items-center justify-between">
                <span className="text-[11px] font-semibold text-text-muted uppercase">{t('leftPanel.files')}</span>
                {onFileCreate && (
                    <button
                        onClick={() => onFileCreate('', false)}
                        className="p-0.5 hover:bg-surface rounded"
                        title={t('leftPanel.newFile')}
                    >
                        <Plus className="w-3 h-3 text-text-muted" />
                    </button>
                )}
            </div>
            <div className="flex-1 overflow-y-auto">
                {tree.map(node => (
                    <FileTreeNode
                        key={node.path}
                        node={node}
                        activeFile={activeFile}
                        onFileSelect={onFileSelect}
                        onFileDelete={onFileDelete}
                        pendingChangeMap={pendingChangeMap}
                        level={0}
                    />
                ))}
            </div>
        </div>
    );
};
