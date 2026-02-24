import React from 'react';
import { useTranslation } from 'react-i18next';
import { FolderPlus } from 'lucide-react';
import { cn, formatDate } from '../../lib/utils';
import { FileTree } from '../../components/FileTree';
import { Input } from '../../components/ui/Input';
import { TEMPLATE_PRESETS } from '../../constants/editor';
import type { PendingChangeSummary } from '../../hooks/useCreateSkillChat';

interface LeftPanelProps {
    leftPanel: 'files' | 'history';
    setLeftPanel: (panel: 'files' | 'history') => void;
    files: any[];
    activeFile: string;
    onFileSelect: (path: string) => void;
    onFileDelete: (path: string) => void;
    openFileCreator: () => void;
    handleTemplateInstall: (preset: any) => void;
    handleFileUpload: (e: React.ChangeEvent<HTMLInputElement>) => void;
    history: any[];
    showNewFileForm: boolean;
    newFilePath: string;
    setNewFilePath: (path: string) => void;
    handleCreateCustomFile: () => void;
    setShowNewFileForm: (show: boolean) => void;
    onSwitchVersion?: (version: string) => void;
    onViewVersion?: (version: string) => void;
    pendingChangeMap?: Record<string, PendingChangeSummary>;
    /** 当前 latest 指向的版本号（与 history[].version 匹配时显示 Latest 标签） */
    latestVersion?: string;
}

export const LeftPanel = ({
    leftPanel,
    setLeftPanel,
    files,
    activeFile,
    onFileSelect,
    onFileDelete,
    openFileCreator,
    handleTemplateInstall,
    handleFileUpload,
    history,
    showNewFileForm,
    newFilePath,
    setNewFilePath,
    handleCreateCustomFile,
    setShowNewFileForm,
    onSwitchVersion,
    onViewVersion,
    pendingChangeMap,
    latestVersion,
}: LeftPanelProps) => {
    const { t } = useTranslation();

    const formatHistoryVersion = (version: unknown) => {
        const raw = String(version ?? '').trim();
        if (!raw) return 'v1.0.0';
        if (raw.toLowerCase() === 'draft') return t('common.draft');
        return /^v/i.test(raw) ? raw : `v${raw}`;
    };

    return (
        <div className="w-72 min-h-0 flex-shrink-0 bg-[#080b12] border-r border-border flex flex-col">
            {/* Toggle between Files and History */}
            <div className="flex bg-[#0F1117] border-b border-border">
                <button
                    onClick={() => setLeftPanel('files')}
                    className={cn(
                        "flex-1 px-4 py-2 text-xs font-medium transition-colors",
                        leftPanel === 'files' ? "text-primary border-b-2 border-primary" : "text-text-muted hover:text-text"
                    )}
                >
                    {t('leftPanel.files')}
                </button>
                <button
                    onClick={() => setLeftPanel('history')}
                    className={cn(
                        "flex-1 px-4 py-2 text-xs font-medium transition-colors",
                        leftPanel === 'history' ? "text-primary border-b-2 border-primary" : "text-text-muted hover:text-text"
                    )}
                >
                    {t('leftPanel.history')}
                </button>
            </div>

            {leftPanel === 'files' ? (
                <div className="flex-1 min-h-0 flex flex-col">
                    <FileTree
                        files={files}
                        activeFile={activeFile}
                        onFileSelect={onFileSelect}
                        onFileDelete={onFileDelete}
                        onFileCreate={openFileCreator}
                        pendingChangeMap={pendingChangeMap}
                    />
                    <div className="border-t border-border bg-[#0F1117] p-2 space-y-2 shrink-0 max-h-[45%] overflow-y-auto">
                        <div className="text-[10px] font-semibold text-text-muted uppercase tracking-widest">{t('leftPanel.blueprintTemplates')}</div>
                        {TEMPLATE_PRESETS.map((preset) => {
                            const Icon = preset.icon;
                            return (
                                <button
                                    key={preset.key}
                                    onClick={() => handleTemplateInstall(preset)}
                                    className="w-full flex items-start gap-1.5 p-1.5 rounded-md border border-border/40 hover:border-primary/60 hover:bg-primary/5 transition-colors text-left"
                                >
                                    <Icon className="w-3.5 h-3.5 text-primary mt-0.5 shrink-0" />
                                    <div className="flex flex-col min-w-0">
                                        <span className="text-[11px] font-semibold text-text">{t(preset.label)}</span>
                                        <span className="text-[10px] text-text-muted leading-snug">{t(preset.description)}</span>
                                    </div>
                                </button>
                            );
                        })}
                        <div className="p-2 space-y-1">
                            <button
                                onClick={openFileCreator}
                                className="w-full flex items-center gap-1.5 text-[11px] text-purple-400 hover:text-purple-300 hover:bg-purple-500/10 py-1.5 px-2 rounded transition-colors"
                            >
                                <FolderPlus className="w-3.5 h-3.5 shrink-0" />
                                {t('leftPanel.newFile')}
                            </button>
                            <label className="w-full flex items-center gap-1.5 text-[11px] text-blue-400 hover:text-blue-300 hover:bg-blue-500/10 py-1.5 px-2 rounded transition-colors cursor-pointer">
                                <input
                                    type="file"
                                    onChange={handleFileUpload}
                                    className="hidden"
                                    multiple={false}
                                />
                                <svg className="w-3.5 h-3.5 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
                                </svg>
                                {t('leftPanel.uploadFile')}
                            </label>
                        </div>
                        {showNewFileForm && (
                            <div className="px-2 pb-2 space-y-1.5 border-t border-border pt-2">
                                <label className="text-[10px] font-semibold text-text-muted uppercase">{t('leftPanel.filePath')}</label>
                                <Input
                                    autoFocus
                                    type="text"
                                    value={newFilePath}
                                    onChange={(e) => setNewFilePath(e.target.value)}
                                    placeholder="references/variant.md"
                                />
                                <div className="flex gap-2 text-xs">
                                    <button
                                        onClick={handleCreateCustomFile}
                                        className="flex-1 bg-primary text-white py-1 rounded"
                                    >
                                        {t('common.add')}
                                    </button>
                                    <button
                                        onClick={() => setShowNewFileForm(false)}
                                        className="px-2 py-1 border border-border rounded text-text-muted hover:text-white"
                                    >
                                        {t('common.cancel')}
                                    </button>
                                </div>
                            </div>
                        )}
                    </div>
                </div>
            ) : (
                <div className="flex-1 overflow-y-auto p-4">
                    <h3 className="text-sm font-semibold mb-4 text-text uppercase tracking-wide">{t('leftPanel.versionHistory')}</h3>
                    <div className="space-y-4 border-l border-border ml-2 pl-4">
                        {history.map((item, idx) => {
                            const timestamp = item.timestamp || item.published_at || '';
                            const changelog = item.changelog || item.message || '';
                            const rawVer = String(item.version ?? '').trim();
                            const isLatest =
                                latestVersion != null &&
                                rawVer !== '' &&
                                rawVer.toLowerCase() !== 'draft' &&
                                (rawVer === latestVersion || rawVer.replace(/^v/i, '') === String(latestVersion).replace(/^v/i, ''));

                            return (
                                <div key={idx} className="relative group">
                                    <div className="absolute -left-[22px] top-1.5 w-2.5 h-2.5 rounded-full bg-surface border-2 border-text-muted group-hover:border-primary group-hover:bg-primary transition-colors" />
                                    <div className="flex items-center justify-between mb-1 gap-2">
                                        <span className="font-mono text-primary font-bold text-xs">{formatHistoryVersion(item.version)}</span>
                                        <span className="flex items-center gap-1.5">
                                            {isLatest && (
                                                <span className="text-[9px] font-semibold uppercase tracking-wider text-green-400 bg-green-500/20 px-1.5 py-0.5 rounded">
                                                    {t('leftPanel.latest')}
                                                </span>
                                            )}
                                            <span className="text-[10px] text-text-muted">{formatDate(timestamp)}</span>
                                        </span>
                                    </div>
                                    <p className="text-xs text-text mb-2">{changelog}</p>
                                    <div className="flex justify-end gap-3">
                                        {onViewVersion && (
                                            <button
                                                type="button"
                                                onClick={() => onViewVersion(String(item.version))}
                                                className="text-[10px] text-text-muted hover:text-white hover:underline"
                                            >
                                                {t('common.view')}
                                            </button>
                                        )}
                                        {onSwitchVersion && !isLatest && String(item.version ?? '').toLowerCase() !== 'draft' && (
                                            <button
                                                type="button"
                                                onClick={() => onSwitchVersion(String(item.version))}
                                                className="text-[10px] text-primary hover:underline"
                                            >
                                                {t('common.switch')}
                                            </button>
                                        )}
                                    </div>
                                </div>
                            );
                        })}
                    </div>
                </div>
            )}
        </div>
    );
};
