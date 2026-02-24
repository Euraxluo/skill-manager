import React, { useState, useRef, useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { MessageSquare, ChevronRight, CheckCircle2, AlertTriangle, FolderOpen, Send, ChevronDown, ChevronUp } from 'lucide-react';
import { Button } from '../../components/ui/Button';
import { Textarea, SearchInput } from '../../components/ui/Input';
import { ToolServerTree } from '../../components/ToolServerTree';
import { LIFECYCLE_STEPS } from '../../constants/editor';
import { cn } from '../../lib/utils';
import type { ChatMessage, PendingChangeSummary } from '../../hooks/useCreateSkillChat';

const assistantMarkdownComponents: React.ComponentProps<typeof ReactMarkdown>['components'] = {
    p: ({ children, ...props }) => <p className="mb-1 last:mb-0" {...props}>{children}</p>,
    ul: ({ children, ...props }) => <ul className="list-disc pl-4 mb-1 space-y-0.5" {...props}>{children}</ul>,
    ol: ({ children, ...props }) => <ol className="list-decimal pl-4 mb-1 space-y-0.5" {...props}>{children}</ol>,
    li: ({ children, ...props }) => <li className="text-[11px]" {...props}>{children}</li>,
    h1: ({ children, ...props }) => <h1 className="text-xs font-semibold mt-1 mb-0.5" {...props}>{children}</h1>,
    h2: ({ children, ...props }) => <h2 className="text-[11px] font-semibold mt-1 mb-0.5" {...props}>{children}</h2>,
    h3: ({ children, ...props }) => <h3 className="text-[11px] font-semibold mt-0.5 mb-0.5" {...props}>{children}</h3>,
    pre: ({ children, ...props }) => (
        <pre className="bg-black/40 rounded p-1.5 my-1 overflow-x-auto max-h-32 overflow-y-auto text-[10px] font-mono border border-border" {...props}>
            {children}
        </pre>
    ),
    code: ({ className, children, ...props }) =>
        className ? (
            <code className={className} {...props}>{children}</code>
        ) : (
            <code className="bg-black/40 px-1 rounded text-[10px] font-mono" {...props}>{children}</code>
        ),
};

export interface CreateSkillChatBag {
    messages: ChatMessage[];
    isLoading: boolean;
    streamError: string | null;
    pendingChanges: PendingChangeSummary[];
    sendMessage: (content: string) => Promise<void>;
    applyPendingChangesToSkill: () => void;
    discardPendingChanges: () => void;
    clearConversation: () => void;
}

interface RightPanelProps {
    availableServers: any[];
    toolSearch: string;
    setToolSearch: (value: string) => void;
    parsedMetadata: any;
    currentParsedTools: string[];
    handleToolToggle: (toolName: string) => void;
    createSkillChat: CreateSkillChatBag;
    qualityChecks: { label: string; pass: boolean }[];
    qualityScore: number;
    resourceStats: { referenceCount: number; scriptCount: number; assetCount: number };
    updateMetadataField: (field: string, value: any) => void;
    onPreviewPendingChange?: (path: string) => void;
}

export const RightPanel = ({
    availableServers,
    toolSearch,
    setToolSearch,
    parsedMetadata,
    currentParsedTools,
    handleToolToggle,
    createSkillChat,
    qualityChecks,
    qualityScore,
    resourceStats,
    updateMetadataField,
    onPreviewPendingChange
}: RightPanelProps) => {
    const { t } = useTranslation();
    const [chatInput, setChatInput] = useState('');
    const [pendingSectionCollapsed, setPendingSectionCollapsed] = useState(true);
    const messagesContainerRef = useRef<HTMLDivElement>(null);
    const toolSystemLoggedRef = useRef<Set<string>>(new Set());

    const {
        messages,
        isLoading,
        streamError,
        pendingChanges,
        sendMessage,
        applyPendingChangesToSkill,
        discardPendingChanges,
        clearConversation,
    } = createSkillChat;

    const hasPendingChanges = pendingChanges.length > 0;
    const hasAnswerArea = !!messages.length || isLoading || hasPendingChanges;

    useEffect(() => {
        messagesContainerRef.current?.scrollTo({ top: messagesContainerRef.current.scrollHeight, behavior: 'smooth' });
    }, [messages.length, isLoading]);

    // Log tool/system message content to console for debugging (no full content in UI)
    useEffect(() => {
        messages.forEach((m) => {
            if ((m.role === 'tool' || m.role === 'system') && m.content && !toolSystemLoggedRef.current.has(m.id)) {
                toolSystemLoggedRef.current.add(m.id);
                const label = m.role === 'tool' && m.name ? `[${m.name}]` : `[${m.role}]`;
                console.log(`CreateSkill ${label}`, m.content);
            }
        });
    }, [messages]);

    const handleSend = () => {
        const text = chatInput.trim();
        if (!text || isLoading) return;
        setChatInput('');
        sendMessage(text);
    };

    const statusBadgeClass = (status: PendingChangeSummary['status']) => {
        if (status === 'added') return 'bg-green-500/20 text-green-300 border-green-500/40';
        if (status === 'deleted') return 'bg-red-500/20 text-red-300 border-red-500/40';
        return 'bg-amber-500/20 text-amber-300 border-amber-500/40';
    };

    const statusLabel = (status: PendingChangeSummary['status']) => {
        if (status === 'added') return 'A';
        if (status === 'deleted') return 'D';
        return 'M';
    };

    return (
        <div className="w-96 min-h-0 bg-[#0F1117] border-l border-border flex flex-col">
            {/* Top: Create Skill + (messages + 待应用 when any). No reserved space when no messages yet. */}
            <div
                className={cn(
                    'flex flex-col overflow-hidden',
                    hasAnswerArea ? 'flex-[1_1_50%] max-h-[70%] min-h-0' : 'flex-shrink-0'
                )}
            >
                {/* Create-Skill Agent Chat */}
                <div className="p-4 border-b border-border bg-gradient-to-b from-purple-900/10 to-transparent flex-shrink-0">
                    <div className="flex items-center gap-2 mb-3">
                        <MessageSquare className="w-4 h-4 text-purple-400" />
                        <span className="text-sm font-semibold text-white">{t('rightPanel.createSkill')}</span>
                        {!!messages.length && (
                            <button
                                type="button"
                                onClick={clearConversation}
                                className="ml-auto text-[10px] text-text-muted hover:text-white"
                            >
                                {t('rightPanel.clearConversation')}
                            </button>
                        )}
                    </div>
                    <p className="text-[10px] text-text-muted mb-2">
                        {t('rightPanel.chatHint')}
                    </p>
                    <div className="flex gap-2">
                        <Textarea
                            rows={2}
                            placeholder={t('rightPanel.chatPlaceholder')}
                            value={chatInput}
                            onChange={(e) => setChatInput(e.target.value)}
                            className="resize-none text-xs flex-1"
                        />
                        <button
                            type="button"
                            onClick={handleSend}
                            disabled={isLoading || !chatInput.trim()}
                            title={t('rightPanel.sendTitle')}
                            className={cn(
                                'shrink-0 self-end p-2 rounded-md transition-colors',
                                isLoading || !chatInput.trim()
                                    ? 'bg-purple-600/50 text-white/70 cursor-not-allowed'
                                    : 'bg-purple-600 hover:bg-purple-500 text-white'
                            )}
                        >
                            <Send className="w-4 h-4" />
                        </button>
                    </div>
                    {streamError && (
                        <div className="mt-2 text-[10px] text-red-400 bg-red-500/10 border border-red-500/30 rounded p-2">
                            {streamError}
                        </div>
                    )}
                </div>

                {/* Chat messages (scrollable) + wave when AI is outputting — hidden only when 待应用改动 is expanded (and has content); after apply, no pending → show conversation again */}
                {(!!messages.length || isLoading) && (pendingSectionCollapsed || !hasPendingChanges) && (
                    <div
                        ref={messagesContainerRef}
                        className="flex-1 min-h-[80px] overflow-y-auto px-2 py-1.5 space-y-1 border-b border-border flex flex-col"
                    >
                        {messages
                            .filter((m) => {
                                if (m.role === 'user' || m.role === 'assistant') return !!String(m.content ?? '').trim();
                                return true;
                            })
                            .map((m) => (
                                <div
                                    key={m.id}
                                    className={cn(
                                        'text-[11px] rounded px-2 py-1.5 flex-shrink-0 leading-snug',
                                        m.role === 'user' && 'bg-purple-500/15 text-right ml-8',
                                        m.role === 'assistant' && 'bg-surface border border-border text-left mr-4',
                                        (m.role === 'tool' || m.role === 'system') && 'bg-black/20 text-text-muted text-left py-1'
                                    )}
                                >
                                    {m.role === 'user' && <div className="whitespace-pre-wrap break-words">{m.content}</div>}
                                    {m.role === 'assistant' && (
                                        <div className="break-words [&_*]:text-[11px]">
                                            <ReactMarkdown remarkPlugins={[remarkGfm]} components={assistantMarkdownComponents}>
                                                {m.content}
                                            </ReactMarkdown>
                                        </div>
                                    )}
                                    {m.role === 'tool' && (
                                        <div className="font-mono text-[10px]">
                                            {m.name ? `Tool: ${m.name}` : t('rightPanel.toolOutput')}
                                            <span className="opacity-70 ml-1">{t('rightPanel.seeConsole')}</span>
                                        </div>
                                    )}
                                    {m.role === 'system' && (
                                        <div className="text-[10px] opacity-80">{t('rightPanel.systemContext')} {t('rightPanel.seeConsole')}</div>
                                    )}
                                </div>
                            ))}
                        {isLoading && (
                            <div className="flex-shrink-0 flex items-center gap-1.5 py-2 text-[11px] text-text-muted">
                                <span className="inline-flex gap-0.5">
                                    {[0, 1, 2, 3, 4].map((i) => (
                                        <span
                                            key={i}
                                            className="w-1 h-3 bg-purple-400/60 rounded-full animate-pulse"
                                            style={{ animationDelay: `${i * 0.1}s` }}
                                        />
                                    ))}
                                </span>
                                <span>{t('rightPanel.aiOutputting')}</span>
                            </div>
                        )}
                    </div>
                )}

                {/* Pending changes + Apply (collapsible) */}
                {hasPendingChanges && (
                    <div className={cn('border-b border-border flex flex-col min-h-0', !pendingSectionCollapsed && 'flex-1')}>
                        <button
                            type="button"
                            onClick={() => setPendingSectionCollapsed((c) => !c)}
                            className="w-full p-3 flex items-center justify-between gap-2 hover:bg-white/5 transition-colors text-left flex-shrink-0"
                        >
                            <div className="flex items-center gap-2">
                                <FolderOpen className="w-3.5 h-3.5 text-purple-400" />
                                <span className="text-xs font-semibold text-text-muted uppercase tracking-wider">{t('rightPanel.pendingChanges')}</span>
                                <span className="text-[10px] text-text-muted">({pendingChanges.length})</span>
                            </div>
                            {pendingSectionCollapsed ? (
                                <ChevronDown className="w-4 h-4 text-text-muted" />
                            ) : (
                                <ChevronUp className="w-4 h-4 text-text-muted" />
                            )}
                        </button>
                        {!pendingSectionCollapsed && (
                            <div className="flex-1 min-h-0 overflow-y-auto overflow-x-hidden px-4 pb-4 pt-0">
                                <div className="flex items-center justify-end gap-2 mb-2">
                                    <button
                                        type="button"
                                        onClick={discardPendingChanges}
                                        className="text-[10px] text-text-muted hover:text-white"
                                    >
                                        {t('common.discard')}
                                    </button>
                                </div>
                                {!!onPreviewPendingChange && (
                                    <p className="text-[10px] text-text-muted mb-2">{t('rightPanel.previewDiffHint')}</p>
                                )}
                                <ul className="text-[11px] text-text-muted space-y-1 mb-2">
                                    {pendingChanges.map((change) => (
                                        <li
                                            key={change.path}
                                            className={cn(
                                                'flex items-center gap-2 rounded',
                                                onPreviewPendingChange && 'cursor-pointer hover:bg-surface/60 px-1 py-0.5'
                                            )}
                                            onClick={() => onPreviewPendingChange?.(change.path)}
                                        >
                                            <span className={cn('px-1.5 py-0.5 rounded border text-[10px] font-semibold', statusBadgeClass(change.status))}>
                                                {statusLabel(change.status)}
                                            </span>
                                            <span className="font-mono truncate flex-1" title={change.path}>{change.path}</span>
                                            <span className="text-[10px] text-green-300">+{change.addedLines}</span>
                                            <span className="text-[10px] text-red-300">-{change.deletedLines}</span>
                                        </li>
                                    ))}
                                </ul>
                                <Button
                                    onClick={applyPendingChangesToSkill}
                                    variant="primary"
                                    className="w-full bg-purple-600 hover:bg-purple-500 text-xs"
                                >
                                    {t('rightPanel.applyChanges')}
                                </Button>
                            </div>
                        )}
                    </div>
                )}

            </div>

            {/* Bottom: Quick Metadata, Tools, Quality — fills rest when no answer area, else 50% */}
            <div className={cn('min-h-0 overflow-y-auto p-3 space-y-4', hasAnswerArea ? 'flex-[1_1_50%]' : 'flex-1')}>
                {/* Quick Inputs */}
                <div className="space-y-2">
                    <h3 className="text-[11px] font-semibold text-text-muted uppercase tracking-wider">{t('rightPanel.quickMetadata')}</h3>
                    <div>
                        <label className="text-[10px] text-text-muted block mb-0.5">{t('rightPanel.whenToUse')}</label>
                        <Textarea
                            rows={3}
                            value={parsedMetadata.when_to_use || ''}
                            onChange={(e) => updateMetadataField('when_to_use', e.target.value)}
                            placeholder={t('rightPanel.whenToUsePlaceholder')}
                        />
                    </div>
                </div>

                {/* Tool binder */}
                <div className="space-y-2">
                    <div className="flex items-center justify-between">
                        <h3 className="text-[11px] font-semibold text-text-muted uppercase tracking-wider">{t('rightPanel.boundTools')}</h3>
                        <span className="text-[10px] bg-primary/20 text-primary px-1.5 rounded-full">{currentParsedTools.length}</span>
                    </div>
                    <div className="relative">
                        <SearchInput
                            type="text"
                            placeholder={t('rightPanel.findMcpTools')}
                            value={toolSearch}
                            onChange={(e) => setToolSearch(e.target.value)}
                        />
                    </div>
                    <div className="max-h-80 overflow-y-auto pr-1">
                        <ToolServerTree
                            servers={availableServers}
                            selectedTools={currentParsedTools}
                            onToolToggle={handleToolToggle}
                            searchQuery={toolSearch}
                        />
                    </div>
                </div>

                {/* Quality checklist */}
                <div className="space-y-1.5">
                    <div className="flex items-center justify-between text-[11px] font-semibold text-text-muted uppercase">
                        <span>{t('rightPanel.qualityChecklist')}</span>
                        <span>{qualityScore}%</span>
                    </div>
                    <div className="bg-black/20 border border-border rounded-lg p-2 space-y-1.5">
                        {qualityChecks.map((check, idx) => (
                            <div key={idx} className="flex items-start gap-1.5 text-[11px]">
                                {check.pass ? (
                                    <CheckCircle2 className="w-3 h-3 text-green-400 mt-0.5 shrink-0" />
                                ) : (
                                    <AlertTriangle className="w-3 h-3 text-yellow-400 mt-0.5 shrink-0" />
                                )}
                                <span className={cn(check.pass ? 'text-text-muted' : 'text-yellow-100')}>{t(`quality.${check.label}`, check.label)}</span>
                            </div>
                        ))}
                    </div>
                </div>

                {/* Asset stats */}
                <div className="space-y-1.5">
                    <h3 className="text-[11px] font-semibold text-text-muted uppercase tracking-wider">{t('rightPanel.skillAssets')}</h3>
                    <div className="grid grid-cols-3 gap-1.5 text-center text-[11px]">
                        <div className="bg-black/20 border border-border rounded-md p-1.5">
                            <div className="text-base font-mono text-white">{resourceStats.referenceCount}</div>
                            <div className="text-[10px] text-text-muted uppercase">{t('rightPanel.references')}</div>
                        </div>
                        <div className="bg-black/20 border border-border rounded-md p-1.5">
                            <div className="text-base font-mono text-white">{resourceStats.scriptCount}</div>
                            <div className="text-[10px] text-text-muted uppercase">{t('rightPanel.scripts')}</div>
                        </div>
                        <div className="bg-black/20 border border-border rounded-md p-1.5">
                            <div className="text-base font-mono text-white">{resourceStats.assetCount}</div>
                            <div className="text-[10px] text-text-muted uppercase">{t('rightPanel.assets')}</div>
                        </div>
                    </div>
                </div>

                {/* Lifecycle playbook */}
                <div className="space-y-2">
                    <h3 className="text-xs font-semibold text-text-muted uppercase tracking-wider">{t('rightPanel.creationPlaybook')}</h3>
                    <div className="space-y-2">
                        {LIFECYCLE_STEPS.map((step) => (
                            <div key={step.title} className="border border-border rounded-md p-2 bg-black/10 flex items-start gap-2">
                                <ChevronRight className="w-3 h-3 mt-1 text-text-muted" />
                                <div>
                                    <p className="text-[11px] font-semibold text-text">{t(step.title)}</p>
                                    <p className="text-[10px] text-text-muted leading-snug">{t(step.detail)}</p>
                                </div>
                            </div>
                        ))}
                    </div>
                </div>
            </div>
        </div>
    );
};
