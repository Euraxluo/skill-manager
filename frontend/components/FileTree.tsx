import React, { useState } from 'react';
import { ChevronRight, ChevronDown, FileText, Folder, FolderOpen, Trash2, Plus } from 'lucide-react';
import { SkillFile } from '../types';
import { cn } from '../lib/utils';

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
    level: number;
}> = ({ node, activeFile, onFileSelect, onFileDelete, level }) => {
    const [isExpanded, setIsExpanded] = useState(true);
    const isActive = node.type === 'file' && node.path === activeFile;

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
                    "flex items-center gap-1 px-2 py-1 text-sm cursor-pointer hover:bg-surface/50 group",
                    isActive && "bg-primary/20 text-primary"
                )}
                style={{ paddingLeft: `${level * 12 + 8}px` }}
                onClick={handleClick}
            >
                {node.type === 'directory' ? (
                    <>
                        {isExpanded ? (
                            <ChevronDown className="w-3 h-3 text-text-muted" />
                        ) : (
                            <ChevronRight className="w-3 h-3 text-text-muted" />
                        )}
                        {isExpanded ? (
                            <FolderOpen className="w-4 h-4 text-yellow-500" />
                        ) : (
                            <Folder className="w-4 h-4 text-yellow-500" />
                        )}
                    </>
                ) : (
                    <>
                        <div className="w-3" />
                        <FileText className="w-4 h-4 text-blue-400" />
                    </>
                )}
                <span className={cn("flex-1 truncate", isActive ? "font-semibold" : "text-text")}>
                    {node.name}
                </span>
                {node.type === 'file' && node.path !== 'SKILL.md' && onFileDelete && (
                    <button
                        onClick={handleDelete}
                        className="opacity-0 group-hover:opacity-100 p-0.5 hover:bg-red-500/20 rounded"
                    >
                        <Trash2 className="w-3 h-3 text-red-400" />
                    </button>
                )}
            </div>
            {node.type === 'directory' && isExpanded && node.children && (
                <div>
                    {node.children.map((child, idx) => (
                        <FileTreeNode
                            key={child.path}
                            node={child}
                            activeFile={activeFile}
                            onFileSelect={onFileSelect}
                            onFileDelete={onFileDelete}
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
    onFileCreate
}) => {
    const tree = buildFileTree(files);

    return (
        <div className="h-full flex flex-col bg-[#0F1117] border-r border-border">
            <div className="px-3 py-2 border-b border-border flex items-center justify-between">
                <span className="text-xs font-semibold text-text-muted uppercase">Files</span>
                {onFileCreate && (
                    <button
                        onClick={() => onFileCreate('', false)}
                        className="p-1 hover:bg-surface rounded"
                        title="New File"
                    >
                        <Plus className="w-3.5 h-3.5 text-text-muted" />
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
                        level={0}
                    />
                ))}
            </div>
        </div>
    );
};
