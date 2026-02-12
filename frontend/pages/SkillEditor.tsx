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

import { useState, useEffect, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../lib/api';
import { EditorTab } from '../types';
import { YamlHelper } from '../lib/yamlHelper';

import { useSkillData } from '../hooks/useSkillData';
import { useFileManagement } from '../hooks/useFileManagement';
import { useToolManagement } from '../hooks/useToolManagement';
import { useQualityCheck } from '../hooks/useQualityCheck';

// UI Components
import { EditorHeader } from '../components/editor/EditorHeader';
import { LeftPanel } from '../components/editor/LeftPanel';
import { EditorArea } from '../components/editor/EditorArea';
import { PreviewArea } from '../components/editor/PreviewArea';
import { RightPanel } from '../components/editor/RightPanel';
import { EditorDiff } from '../components/editor/EditorDiff';
import { EditorSkeleton } from '../components/editor/EditorSkeleton';
import { ConfirmDialog } from '../components/ui/ConfirmDialog';

export const SkillEditor = () => {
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
        isNew,
        isDraft,
        setYamlContent,
        setMdContent,
        updateMetadataField,
        saveSkill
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
        setYamlContent,
        setMdContent
    );

    // 3. Tool Management Hook
    const {
        availableServers,
        availableTools,
        toolSearch,
        setToolSearch,
        handleToolToggle
    } = useToolManagement(
        yamlContent,
        updateMetadataField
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
            alert("Failed to open file in editor");
        }
    };

    const [activeTab, setActiveTab] = useState<EditorTab>('editor');
    const [leftPanel, setLeftPanel] = useState<'files' | 'history'>('files');
    const [aiPrompt, setAiPrompt] = useState('');
    const [isGenerating, setIsGenerating] = useState(false);
    const [showAiPanel, setShowAiPanel] = useState(false);

    const handleSave = async () => {
        const updatedSkill = await saveSkill(
            files,
            fileContents
        );

        if (updatedSkill?.files) {
            setFiles(updatedSkill.files);
        }
    };

    // AI Generation Logic (Consider moving to hook later)
    const handleAiGenerate = async () => {
        if (!aiPrompt) return;
        setIsGenerating(true);
        try {
            const generated = await api.generateSkillContent(aiPrompt);

            // Structure: We expect the AI to return fields. We apply them to YAML and MD editors.
            const currentMeta = YamlHelper.parse(yamlContent);

            // Merge Metadata
            const newMeta = {
                ...currentMeta,
                description: generated.description || currentMeta.description,
                when_to_use: generated.when_to_use || currentMeta.when_to_use,
                // Only add tools if specified
                allowed_tools: Array.from(new Set([...(currentMeta.allowed_tools || []), ...(generated.allowed_tools || [])]))
            };

            setYamlContent(YamlHelper.dump(newMeta));

            // Update Instruction if generated
            if (generated.instruction) {
                setMdContent(generated.instruction);
            }

            setShowAiPanel(false);
            setAiPrompt('');
        } catch (e) {
            console.error(e);
        } finally {
            setIsGenerating(false);
        }
    };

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
            return 'References capture deep docs for variants so SKILL.md stays lean. Link to them instead of pasting long sections.';
        }
        if (activeFile.startsWith('scripts/')) {
            return 'Scripts store deterministic workflows or batch logic that would be error-prone to rewrite by hand.';
        }
        if (activeFile.startsWith('assets/')) {
            return 'Assets feed final deliverables (templates, slides, icons). Keep binary files lightweight.';
        }
        return 'Use supporting files for reusable knowledge that should not live directly in SKILL.md.';
    }, [activeFile]);

    if (loading) {
        return <EditorSkeleton />;
    }

    if (!skill) return <div className="flex h-full items-center justify-center text-red-400">Skill not found</div>;

    return (
        <div className="flex flex-col h-screen bg-background text-text">
            <EditorHeader
                skill={skill}
                activeTab={activeTab}
                setActiveTab={setActiveTab}
                activeFileLanguage={activeFileLanguage}
                isSaving={isSaving}
                handleSave={handleSave}
                isDraft={isDraft}
            />

            <div className="flex-1 overflow-hidden flex bg-[#1E1E1E]">
                <LeftPanel
                    leftPanel={leftPanel}
                    setLeftPanel={setLeftPanel}
                    files={files}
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
                />

                {activeTab === 'editor' && (
                    <div className="flex-1 flex h-full">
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
                        <RightPanel
                            availableServers={availableServers}
                            toolSearch={toolSearch}
                            setToolSearch={setToolSearch}
                            parsedMetadata={parsedMetadata}
                            currentParsedTools={currentParsedTools}
                            handleToolToggle={handleToolToggle}
                            showAiPanel={showAiPanel}
                            setShowAiPanel={setShowAiPanel}
                            aiPrompt={aiPrompt}
                            setAiPrompt={setAiPrompt}
                            isGenerating={isGenerating}
                            handleAiGenerate={handleAiGenerate}
                            qualityChecks={qualityChecks}
                            qualityScore={qualityScore}
                            resourceStats={resourceStats}
                            updateMetadataField={updateMetadataField}
                        />
                    </div>
                )}

                {activeTab === 'preview' && (
                    <PreviewArea
                        activeFile={activeFile}
                        activeFileCategory={activeFileCategory}
                        activeFileLanguage={activeFileLanguage}
                        yamlContent={yamlContent}
                        mdContent={mdContent}
                        fileContents={fileContents}
                        handleOpenOffice={handleOpenOffice}
                    />
                )}

                {activeTab === 'diff' && (
                    <EditorDiff
                        activeFile={activeFile}
                        activeFileLanguage={activeFileLanguage}
                        skill={skill}
                        yamlContent={yamlContent}
                        mdContent={mdContent}
                        fileContents={fileContents}
                    />
                )}
            </div>

            <ConfirmDialog
                open={!!pendingConfirmation}
                title={pendingConfirmation?.title || ''}
                message={pendingConfirmation?.message || ''}
                confirmLabel={pendingConfirmation?.confirmLabel || 'Confirm'}
                cancelLabel={pendingConfirmation?.cancelLabel || 'Cancel'}
                intent={pendingConfirmation?.intent || 'primary'}
                onConfirm={confirmPendingAction}
                onCancel={cancelPendingConfirmation}
            />
        </div>
    );
};
