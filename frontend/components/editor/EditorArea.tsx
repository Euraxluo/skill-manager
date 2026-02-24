import React from 'react';
import { useTranslation } from 'react-i18next';
import Editor from '@monaco-editor/react';
import { Box, Cpu, FileText, Download, Edit, Image as ImageIcon, Video } from 'lucide-react';
import DocViewer, { DocViewerRenderers } from '@cyntler/react-doc-viewer';
import { FileCategory } from '../../types';
import { getMimeType } from '../../hooks/useFileManagement';
import { CsvEditor } from './CsvEditor';
import { VideoJSPlayer } from './VideoJSPlayer';
import { OfficeEditor } from '../../pages/OfficePage';

interface EditorAreaProps {
    activeFile: string;
    activeFileCategory: FileCategory;
    activeFileLanguage: string;
    yamlContent: string;
    setYamlContent: (value: string) => void;
    mdContent: string;
    setMdContent: (value: string) => void;
    fileContents: Record<string, string>;
    handleGenericFileChange: (value: string | undefined) => void;
    skillLineCount: number;
    handleOpenOffice: (fileName: string, contentUrl: string) => void;
    fileGuidance: string;
}

export const EditorArea = ({
    activeFile,
    activeFileCategory,
    activeFileLanguage,
    yamlContent,
    setYamlContent,
    mdContent,
    setMdContent,
    fileContents,
    handleGenericFileChange,
    skillLineCount,
    handleOpenOffice,
    fileGuidance
}: EditorAreaProps) => {
    const { t } = useTranslation();

    return (
        <div className="flex-1 min-h-0 flex flex-col h-full border-r border-border">
            {activeFile === 'SKILL.md' ? (
                <>
                    <div className="px-4 py-1 border-b border-border bg-black/30 flex items-center text-[10px] text-text-muted font-mono">
                        <span>SKILL.md · {skillLineCount} {t('editor.lines')}</span>
                    </div>
                    <div className="h-[35%] border-b border-border flex flex-col relative group">
                        <div className="px-4 py-1 bg-surface border-b border-border text-[10px] font-mono text-text-muted flex justify-between items-center select-none">
                            <span className="flex items-center gap-1.5"><Box className="w-2.5 h-2.5" /> {t('editor.configYaml')}</span>
                            <span className="text-[10px] opacity-50">config.yaml</span>
                        </div>
                        <Editor
                            height="100%"
                            defaultLanguage="yaml"
                            theme="vs-dark"
                            value={yamlContent || ''}
                            onChange={(val) => setYamlContent(val || '')}
                            options={{ minimap: { enabled: false }, fontSize: 13, fontFamily: 'JetBrains Mono', padding: { top: 10 }, lineNumbers: 'on' }}
                        />
                    </div>
                    <div className="flex-1 flex flex-col">
                        <div className="px-4 py-1 bg-surface border-b border-border text-[10px] font-mono text-text-muted flex justify-between items-center select-none">
                            <span className="flex items-center gap-1.5"><Cpu className="w-2.5 h-2.5" /> {t('editor.instructionMd')}</span>
                            <span className="text-[10px] opacity-50">instruction.md</span>
                        </div>
                        <Editor
                            height="100%"
                            defaultLanguage="markdown"
                            theme="vs-dark"
                            value={mdContent || ''}
                            onChange={(val) => setMdContent(val || '')}
                            options={{ minimap: { enabled: false }, fontSize: 14, fontFamily: 'JetBrains Mono', padding: { top: 20 }, wordWrap: 'on' }}
                        />
                    </div>
                </>
            ) : (
                <div className="flex-1 min-h-0 flex flex-col">
                    <div className="flex-1 min-h-0 flex flex-col h-full">
                        <div className="h-10 bg-surface border-b border-border flex items-center px-4 text-xs text-text-muted uppercase tracking-wider">
                            {activeFile}
                        </div>
                        {activeFileCategory === 'office' ? (
                            <div className="flex-1 min-h-0 bg-white">
                                <OfficeEditor
                                    key={activeFile}
                                    fileUrl={fileContents[activeFile]}
                                    fileName={activeFile}
                                    mode="edit"
                                />
                            </div>
                        ) : activeFileCategory === 'image' ? (
                            <div className="flex-1 flex items-center justify-center bg-[#1E1E1E] p-8">
                                <div className="text-center space-y-4 max-w-4xl">
                                    <div className="text-sm text-text-muted mb-4 flex items-center justify-center gap-2">
                                        <ImageIcon className="w-4 h-4" />
                                        <span>{t('editor.imageCannotEdit')}</span>
                                    </div>
                                    <img
                                        src={fileContents[activeFile]}
                                        alt={activeFile}
                                        className="max-w-full max-h-[70vh] object-contain rounded shadow-lg mx-auto"
                                    />
                                    <div className="text-xs text-text-muted/60 mt-2">{activeFile}</div>
                                </div>
                            </div>
                        ) : activeFileCategory === 'video_audio' ? (
                            <div className="flex-1 flex items-center justify-center bg-[#1E1E1E] p-8">
                                <div className="text-center space-y-4 max-w-4xl w-full">
                                    <div className="text-sm text-text-muted mb-4 flex items-center justify-center gap-2">
                                        <Video className="w-4 h-4" />
                                        <span>{t('editor.mediaCannotEdit')}</span>
                                    </div>
                                    {(() => {
                                        const mime = getMimeType(activeFile.split('.').pop() || '') || '';
                                        const isVideo = mime.startsWith('video/');
                                        return isVideo ? (
                                            <VideoJSPlayer
                                                options={{
                                                    autoplay: false,
                                                    controls: true,
                                                    responsive: true,
                                                    fluid: true,
                                                    sources: [{
                                                        src: fileContents[activeFile],
                                                        type: mime || `video/${activeFile.split('.').pop()}`
                                                    }]
                                                }}
                                            />
                                        ) : (
                                            <VideoJSPlayer
                                                options={{
                                                    autoplay: false,
                                                    controls: true,
                                                    responsive: true,
                                                    fluid: true,
                                                    audioOnlyMode: true,
                                                    sources: [{
                                                        src: fileContents[activeFile],
                                                        type: mime || `audio/${activeFile.split('.').pop() === 'mp3' ? 'mpeg' : activeFile.split('.').pop()}`
                                                    }]
                                                }}
                                            />
                                        );
                                    })()}
                                    <div className="text-xs text-text-muted/60 mt-2">{activeFile}</div>
                                </div>
                            </div>
                        ) : activeFileCategory === 'binary' ? (
                            <div className="flex-1 flex items-center justify-center bg-[#1E1E1E] p-8">
                                <div className="text-center space-y-4">
                                    <div className="w-16 h-16 mx-auto bg-surface rounded-lg flex items-center justify-center">
                                        <svg className="w-8 h-8 text-text-muted" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M7 21h10a2 2 0 002-2V9.414a1 1 0 00-.293-.707l-5.414-5.414A1 1 0 0012.586 3H7a2 2 0 00-2 2v14a2 2 0 002 2z" />
                                        </svg>
                                    </div>
                                    <div className="text-sm text-text-muted">
                                        {t('editor.binaryFile')}: {activeFile}
                                    </div>
                                    <div className="text-xs text-text-muted/60">
                                        {t('editor.cannotDisplayBinary')}
                                    </div>
                                </div>
                            </div>
                        ) : activeFileCategory === 'csv' ? (
                            <div className="flex-1 min-w-0 min-h-0 relative overflow-hidden bg-[#0d1117]">
                                <CsvEditor
                                    content={fileContents[activeFile] || ''}
                                    readOnly={false}
                                    onChange={(newContent) => handleGenericFileChange(newContent)}
                                />
                            </div>
                        ) : (
                            <>
                                {/* Fallback: Text Editor (Used for plaintext, and unknown text files) */}
                                <div className="flex-1 min-h-0">
                                    <Editor
                                        height="100%"
                                        defaultLanguage={activeFileLanguage}
                                        language={activeFileLanguage}
                                        theme="vs-dark"
                                        value={fileContents[activeFile] ?? ''}
                                        onChange={handleGenericFileChange}
                                        options={{ minimap: { enabled: false }, fontSize: 13, fontFamily: 'JetBrains Mono', padding: { top: 16 }, wordWrap: 'on' }}
                                    />
                                </div>
                                <div className="px-4 py-2 border-t border-border text-[11px] text-text-muted">
                                    {fileGuidance}
                                </div>
                            </>
                        )}
                    </div>
                </div>
            )}
        </div>
    );
};
