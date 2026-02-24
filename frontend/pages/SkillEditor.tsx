/**
 * ============================================================================
 * SkillEditor.tsx - Refactored
 * ============================================================================
 * 
 * Main component for the Skill Editor.
 * This component coordinates state and layout, delegating UI rendering to:
 * 
 * 📁 components/editor/EditorHeader.tsx
 * 📁 components/editor/LeftPanel.tsx
 * 📁 components/editor/EditorArea.tsx
 * 📁 components/editor/PreviewArea.tsx
 * 📁 components/editor/RightPanel.tsx
 * 📁 components/editor/EditorDiff.tsx
 * 
 * Logic is handled by:
 * 📁 hooks/useSkillData.ts
 * 📁 hooks/useFileManagement.ts
 * 📁 hooks/useToolManagement.ts
 * 📁 hooks/useQualityCheck.ts
 * 
 * ============================================================================
 */

import React, { useState, useEffect, useMemo, useRef, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { EditorTab } from '../types';

import { useSkillData } from '../hooks/useSkillData';
import { useFileManagement } from '../hooks/useFileManagement';
import { useToolManagement } from '../hooks/useToolManagement';
import { useQualityCheck } from '../hooks/useQualityCheck';
import { useCreateSkillChat } from '../hooks/useCreateSkillChat';

// UI Components
import { EditorHeader } from '../components/editor/EditorHeader';
import { EditorCenterToolbar } from '../components/editor/EditorCenterToolbar';
import { LeftPanel } from '../components/editor/LeftPanel';
import { EditorArea } from '../components/editor/EditorArea';
import { PreviewArea } from '../components/editor/PreviewArea';
import { RightPanel } from '../components/editor/RightPanel';
import { EditorDiff } from '../components/editor/EditorDiff';
import { EditorSkeleton } from '../components/editor/EditorSkeleton';
import { ConfirmDialog } from '../components/ui/ConfirmDialog';
import { Toast } from '../components/ui/Toast';

const inferSkillFileType = (path: string) => {
    if (path === 'SKILL.md') return 'skill' as const;
    if (path.startsWith('scripts/')) return 'script' as const;
    if (
        path.startsWith('references/') ||
        path.startsWith('reference/') ||
        path.startsWith('resources/') ||
        path.startsWith('assets/')
    ) {
        return 'resource' as const;
    }
    return 'other' as const;
};

export const SkillEditor = () => {
    const { t } = useTranslation();
    // 1. Data Layer Hook
    const {
        id,
        namespace,
        skill,
        loading,
        isSaving,
        yamlContent,
        mdContent,
        history,
        latestVersion,
        isNew,
        isDraft,
        fileReadVersion,
        setYamlContent,
        setMdContent,
        updateMetadataField,
        saveSkill,
        refreshSkillAndHistory,
        publishSkill,
        switchVersion,
        viewVersion,
    } = useSkillData();

    // 2. File Management Hook
    const {
        files,
        activeFile,
        openFiles,
        fileContents,
        showNewFileForm,
        newFilePath,
        pendingConfirmation,
        newFileInputRef,
        setFiles,
        setNewFilePath,
        setShowNewFileForm,
        setFileContents,
        registerFile,
        handleFileSelect,
        handleFileDelete,
        handleCreateCustomFile,
        handleFileUpload,
        openFileCreator,
        handleTemplateInstall,
        handleGenericFileChange,
        confirmPendingAction,
        cancelPendingConfirmation,
        detectLanguageForPath,
        detectFileCategory
    } = useFileManagement(
        skill,
        id,
        namespace,
        fileReadVersion,
        setYamlContent,
        setMdContent
    );

    const createSkillChat = useCreateSkillChat({
        activeFile,
        yamlContent,
        mdContent,
        files,
        fileContents,
        setYamlContent,
        setMdContent,
        setFiles,
        setFileContents
    });

    // 3. Tool Management Hook
    const {
        availableServers,
        availableTools,
        toolSearch,
        setToolSearch,
        handleToolToggle
    } = useToolManagement(
        yamlContent,
        updateMetadataField as (field: string, value: any) => void
    );

    // 4. Quality Check Hook
    const {
        resourceStats,
        qualityChecks,
        qualityScore,
        parsedMetadata,
        skillLineCount
    } = useQualityCheck(
        files,
        yamlContent,
        mdContent
    );

    const navigate = useNavigate();

    const handleOpenOffice = async (fileName: string, contentUrl: string) => {
        try {
            // contentUrl might be a blob: URL or string content
            let file: File;
            if (contentUrl.startsWith('blob:')) {
                const response = await fetch(contentUrl);
                const blob = await response.blob();
                file = new File([blob], fileName, { type: blob.type });
            } else {
                // assume text content? or try to fetch if it's a URL? 
                // For now, if it's text content, create a file
                file = new File([contentUrl], fileName);
            }

        } catch (e) {
            console.error("Failed to open office file", e);
            showToast(t('editor.failedToOpenFile'), 'error');
        }
    };

    const [activeTab, setActiveTab] = useState<EditorTab>('editor');
    const [leftPanel, setLeftPanel] = useState<'files' | 'history'>('files');
    const [leftPanelOpen, setLeftPanelOpen] = useState(() =>
        typeof window !== 'undefined' && window.innerWidth < 1024 ? false : true
    );
    const [rightPanelOpen, setRightPanelOpen] = useState(() =>
        typeof window !== 'undefined' && window.innerWidth < 1024 ? false : true
    );
    const [showPublishModal, setShowPublishModal] = useState(false);
    const [publishVersion, setPublishVersion] = useState('v1.0.0');
    const [publishMessage, setPublishMessage] = useState('');
    const [isPublishing, setIsPublishing] = useState(false);
    const [publishError, setPublishError] = useState<string | null>(null);
    const publishVersionInputRef = useRef<HTMLInputElement>(null);
    const publishMessageInputRef = useRef<HTMLTextAreaElement>(null);
    const [toast, setToast] = useState<{ message: string; variant: 'info' | 'error' } | null>(null);
    const toastTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

    const showToast = useCallback((message: string, variant: 'info' | 'error' = 'info') => {
        setToast({ message, variant });
        if (toastTimerRef.current) clearTimeout(toastTimerRef.current);
        toastTimerRef.current = setTimeout(() => {
            setToast(null);
            toastTimerRef.current = null;
        }, 2500);
    }, []);

    useEffect(() => {
        return () => {
            if (toastTimerRef.current) {
                clearTimeout(toastTimerRef.current);
            }
        };
    }, []);

    const handleSave = async () => {
        const updatedSkill = await saveSkill(
            files,
            fileContents
        );

        if (updatedSkill?.files) {
            setFiles(updatedSkill.files);
        }
    };

    const handlePublish = async () => {
        const version = (publishVersionInputRef.current?.value ?? publishVersion).trim();
        const message = (publishMessageInputRef.current?.value ?? publishMessage).trim() || t('common.publish');
        if (!version) return;
        setPublishError(null);
        setIsPublishing(true);
        try {
            await publishSkill(version, message);
            setShowPublishModal(false);
            setPublishMessage('');
        } catch (e) {
            const msg = e instanceof Error ? e.message : String(e);
            setPublishError(msg);
        } finally {
            setIsPublishing(false);
        }
    };

    const handleViewVersion = useCallback(async (version: string) => {
        const target = String(version || '').trim().toLowerCase();
        try {
            const result = await viewVersion(version);
            if (result === 'draft_missing') {
                await refreshSkillAndHistory();
                showToast(t('editor.draftCleared'), 'info');
            } else if (result === 'error') {
                showToast(t('editor.viewVersionFailed'), 'error');
            }
        } catch {
            if (target === 'draft') {
                await refreshSkillAndHistory();
                showToast(t('editor.draftCleared'), 'info');
            } else {
                showToast(t('editor.viewVersionFailed'), 'error');
            }
        }
    }, [viewVersion, refreshSkillAndHistory, showToast, t]);

    const currentParsedTools = useMemo(() => {
        return parsedMetadata.allowed_tools || [];
    }, [parsedMetadata]);

    const activeFileLanguage = useMemo(() => {
        const file = files.find(f => f.path === activeFile);
        // Backend detail responses may only include path; fall back to extension-based detection.
        return file?.language || detectLanguageForPath(activeFile);
    }, [files, activeFile, detectLanguageForPath]);

    const activeFileCategory = useMemo(() => {
        const file = files.find(f => f.path === activeFile);
        // If file has explicit category, trust it (avoids re-detection)
        if (file?.category) return file.category;
        return detectFileCategory(activeFile, fileContents[activeFile]);
    }, [activeFile, fileContents, detectFileCategory, files]);

    const latestVersionFallback = useMemo(() => {
        const firstPublished = history.find((item) => String(item.version || '').trim().toLowerCase() !== 'draft');
        return firstPublished?.version || skill?.version || 'latest';
    }, [history, skill?.version]);

    // Auto-switch to editor tab if preview is not available for current file category (e.g. binary)
    // Actually, user wants preview for most things, but 'binary' might still be an issue.
    // For now, let's allow staying on preview tab, as we have fallback logic there too.
    useEffect(() => {
        if (activeTab === 'preview' && activeFileCategory === 'binary') {
            // Maybe switch back or show empty? 
            // For UX, sticking to the requested logic: read-only Monaco for others.
            // Binary will show "No preview".
        }
    }, [activeFileCategory, activeTab]);

    const fileGuidance = useMemo(() => {
        if (activeFile.startsWith('references/')) {
            return t('editor.referencesGuidance');
        }
        if (activeFile.startsWith('scripts/')) {
            return t('editor.scriptsGuidance');
        }
        if (activeFile.startsWith('assets/')) {
            return t('editor.assetsGuidance');
        }
        return t('editor.defaultGuidance');
    }, [activeFile, t]);

    const handlePreviewPendingChange = useCallback((path: string) => {
        handleFileSelect(path);
        setActiveTab('diff');
    }, [handleFileSelect]);

    const filesWithPendingChanges = useMemo(() => {
        const next = [...files];
        const existingPaths = new Set(files.map((file) => file.path));
        for (const change of createSkillChat.pendingChanges) {
            if (change.status !== 'added') continue;
            if (existingPaths.has(change.path)) continue;
            existingPaths.add(change.path);
            next.push({
                path: change.path,
                type: inferSkillFileType(change.path),
                language: detectLanguageForPath(change.path),
            });
        }
        return next;
    }, [files, createSkillChat.pendingChanges, detectLanguageForPath]);

    if (loading) {
        return <EditorSkeleton />;
    }

    if (!skill) return <div className="flex h-full items-center justify-center text-red-400">{t('editor.skillNotFound')}</div>;

    return (
        <div className="flex flex-col h-screen overflow-hidden bg-background text-text">
            <EditorHeader
                skill={skill}
                activeFileLanguage={activeFileLanguage}
                isSaving={isSaving}
                handleSave={handleSave}
                isDraft={isDraft}
                onPublishClick={() => { setPublishError(null); setShowPublishModal(true); }}
            />

            <EditorCenterToolbar
                activeTab={activeTab}
                setActiveTab={setActiveTab}
                leftPanelOpen={leftPanelOpen}
                rightPanelOpen={rightPanelOpen}
                onToggleLeftPanel={() => setLeftPanelOpen((v) => !v)}
                onToggleRightPanel={() => setRightPanelOpen((v) => !v)}
            />

            <div className="flex-1 min-h-0 overflow-hidden flex bg-[#1E1E1E]">
                {leftPanelOpen && (
                    <LeftPanel
                        leftPanel={leftPanel}
                        setLeftPanel={setLeftPanel}
                        files={filesWithPendingChanges}
                        activeFile={activeFile}
                        onFileSelect={handleFileSelect}
                        onFileDelete={handleFileDelete}
                        openFileCreator={openFileCreator}
                        handleTemplateInstall={handleTemplateInstall}
                        handleFileUpload={handleFileUpload}
                        history={history}
                        showNewFileForm={showNewFileForm}
                        newFilePath={newFilePath}
                        setNewFilePath={setNewFilePath}
                        handleCreateCustomFile={handleCreateCustomFile}
                        setShowNewFileForm={setShowNewFileForm}
                        onSwitchVersion={switchVersion}
                        onViewVersion={handleViewVersion}
                        pendingChangeMap={createSkillChat.pendingChangeMap}
                        latestVersion={latestVersion ?? (skill as { latest_version?: string })?.latest_version ?? latestVersionFallback}
                    />
                )}

                {/* Center content (editor / preview / diff) and right panel are siblings so right panel shows in any tab when open */}
                <div className="flex-1 min-h-0 overflow-hidden flex min-w-0">
                    {activeTab === 'editor' && (
                        <div className="flex-1 min-h-0 overflow-hidden min-w-0">
                            <EditorArea
                                activeFile={activeFile}
                                activeFileCategory={activeFileCategory}
                                activeFileLanguage={activeFileLanguage}
                                yamlContent={yamlContent}
                                setYamlContent={setYamlContent}
                                mdContent={mdContent}
                                setMdContent={setMdContent}
                                fileContents={fileContents}
                                handleGenericFileChange={handleGenericFileChange}
                                skillLineCount={skillLineCount}
                                handleOpenOffice={handleOpenOffice}
                                fileGuidance={fileGuidance}
                            />
                        </div>
                    )}

                    {activeTab === 'preview' && (
                        <div className="flex-1 min-h-0 overflow-hidden min-w-0">
                            <PreviewArea
                                activeFile={activeFile}
                                activeFileCategory={activeFileCategory}
                                activeFileLanguage={activeFileLanguage}
                                yamlContent={yamlContent}
                                mdContent={mdContent}
                                fileContents={fileContents}
                                handleOpenOffice={handleOpenOffice}
                            />
                        </div>
                    )}

                    {activeTab === 'diff' && (
                        <div className="flex-1 min-h-0 overflow-hidden min-w-0">
                            <EditorDiff
                                activeFile={activeFile}
                                activeFileLanguage={activeFileLanguage}
                                skill={skill}
                                yamlContent={yamlContent}
                                mdContent={mdContent}
                                fileContents={fileContents}
                                pendingChange={createSkillChat.pendingRawChanges[activeFile]}
                            />
                        </div>
                    )}

                    {rightPanelOpen && (
                        <RightPanel
                            availableServers={availableServers}
                            toolSearch={toolSearch}
                            setToolSearch={setToolSearch}
                            parsedMetadata={parsedMetadata}
                            currentParsedTools={currentParsedTools}
                            handleToolToggle={handleToolToggle}
                            createSkillChat={createSkillChat}
                            qualityChecks={qualityChecks}
                            qualityScore={qualityScore}
                            resourceStats={resourceStats}
                            updateMetadataField={updateMetadataField as (field: string, value: any) => void}
                            onPreviewPendingChange={handlePreviewPendingChange}
                        />
                    )}
                </div>
            </div>

            <ConfirmDialog
                open={!!pendingConfirmation}
                title={pendingConfirmation?.title || ''}
                message={pendingConfirmation?.message || ''}
                confirmLabel={pendingConfirmation?.confirmLabel || t('common.confirm')}
                cancelLabel={pendingConfirmation?.cancelLabel || t('common.cancel')}
                intent={pendingConfirmation?.intent || 'primary'}
                onConfirm={confirmPendingAction}
                onCancel={cancelPendingConfirmation}
            />

            {/* Publish version modal */}
            {showPublishModal && (
                <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60" onClick={() => !isPublishing && (setShowPublishModal(false), setPublishError(null))}>
                    <div className="bg-[#0F1117] border border-border rounded-lg p-6 w-full max-w-md shadow-xl" onClick={e => e.stopPropagation()}>
                        <h3 className="text-lg font-semibold text-white mb-4">{t('editor.publishVersion')}</h3>
                        {publishError && (
                            <div className="mb-4 p-3 rounded bg-red-500/10 border border-red-500/30 text-red-300 text-sm">
                                {publishError}
                            </div>
                        )}
                        <div className="space-y-4">
                            <div>
                                <label className="text-xs text-text-muted block mb-1">{t('editor.versionLabel')}</label>
                                <input
                                    ref={publishVersionInputRef}
                                    className="w-full px-3 py-2 bg-surface border border-border rounded text-white text-sm font-mono"
                                    value={publishVersion}
                                    onChange={e => setPublishVersion(e.target.value)}
                                    placeholder={t('editor.versionPlaceholder')}
                                />
                            </div>
                            <div>
                                <label className="text-xs text-text-muted block mb-1">{t('editor.changelogLabel')}</label>
                                <textarea
                                    ref={publishMessageInputRef}
                                    className="w-full px-3 py-2 bg-surface border border-border rounded text-white text-sm resize-none"
                                    rows={3}
                                    value={publishMessage}
                                    onChange={e => setPublishMessage(e.target.value)}
                                    placeholder={t('editor.changelogPlaceholder')}
                                />
                            </div>
                        </div>
                        <div className="flex gap-2 mt-6 justify-end">
                            <button
                                className="px-4 py-2 border border-border rounded text-text-muted hover:text-white"
                                onClick={() => !isPublishing && setShowPublishModal(false)}
                                disabled={isPublishing}
                            >
                                {t('common.cancel')}
                            </button>
                            <button
                                className="px-4 py-2 bg-primary text-white rounded hover:opacity-90 disabled:opacity-50"
                                onClick={handlePublish}
                                disabled={isPublishing || !publishVersion.trim()}
                            >
                                {isPublishing ? t('editor.publishing') : t('common.publish')}
                            </button>
                        </div>
                    </div>
                </div>
            )}
            {toast && <Toast message={toast.message} variant={toast.variant} />}
        </div>
    );
};
