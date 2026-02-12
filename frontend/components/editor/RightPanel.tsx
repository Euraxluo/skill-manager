import { Wand2, ChevronRight, CheckCircle2, AlertTriangle } from 'lucide-react';
import { Button } from '../../components/ui/Button';
import { Textarea, SearchInput } from '../../components/ui/Input';
import { ToolServerTree } from '../../components/ToolServerTree';
import { LIFECYCLE_STEPS } from '../../constants/editor';
import { cn } from '../../lib/utils';

interface RightPanelProps {
    availableServers: any[];
    toolSearch: string;
    setToolSearch: (value: string) => void;
    parsedMetadata: any;
    currentParsedTools: string[];
    handleToolToggle: (toolName: string) => void;
    showAiPanel: boolean;
    setShowAiPanel: (show: boolean) => void;
    aiPrompt: string;
    setAiPrompt: (value: string) => void;
    isGenerating: boolean;
    handleAiGenerate: () => void;
    qualityChecks: { label: string; pass: boolean }[];
    qualityScore: number;
    resourceStats: { referenceCount: number; scriptCount: number; assetCount: number };
    updateMetadataField: (field: string, value: any) => void;
}

export const RightPanel = ({
    availableServers,
    toolSearch,
    setToolSearch,
    parsedMetadata,
    currentParsedTools,
    handleToolToggle,
    showAiPanel,
    setShowAiPanel,
    aiPrompt,
    setAiPrompt,
    isGenerating,
    handleAiGenerate,
    qualityChecks,
    qualityScore,
    resourceStats,
    updateMetadataField
}: RightPanelProps) => {
    return (
        <div className="w-96 bg-[#0F1117] border-l border-border flex flex-col">
            {/* AI Assistant Panel */}
            <div className="p-4 border-b border-border bg-gradient-to-b from-purple-900/10 to-transparent">
                <div className="flex items-center gap-2 mb-3">
                    <Wand2 className="w-4 h-4 text-purple-400" />
                    <span className="text-sm font-semibold text-white">AI Assistant</span>
                </div>

                {!showAiPanel ? (
                    <button
                        onClick={() => setShowAiPanel(true)}
                        className="w-full text-left text-xs text-text-muted bg-surface border border-border rounded p-2 hover:border-purple-500/50 hover:text-purple-300 transition-colors"
                    >
                        Generate structure from description...
                    </button>
                ) : (
                    <div className="flex flex-col gap-2 animate-in fade-in slide-in-from-top-2 duration-200">
                        <Textarea
                            autoFocus
                            rows={4}
                            placeholder="e.g., A research skill that searches github and summarises findings..."
                            value={aiPrompt}
                            onChange={e => setAiPrompt(e.target.value)}
                        />
                        <div className="flex gap-2">
                            <Button
                                onClick={handleAiGenerate}
                                disabled={isGenerating}
                                loading={isGenerating}
                                variant="primary"
                                className="flex-1 bg-purple-600 hover:bg-purple-500"
                            >
                                Generate
                            </Button>
                            <button
                                onClick={() => setShowAiPanel(false)}
                                className="px-3 bg-surface hover:bg-border text-text text-xs py-1.5 rounded border border-border"
                            >
                                Cancel
                            </button>
                        </div>
                    </div>
                )}
            </div>

            <div className="flex-1 overflow-y-auto p-4 space-y-6">
                {/* Quick Inputs */}
                <div className="space-y-3">
                    <h3 className="text-xs font-semibold text-text-muted uppercase tracking-wider">Quick Metadata</h3>
                    <div>
                        <label className="text-[10px] text-text-muted block mb-1">When To Use</label>
                        <Textarea
                            rows={3}
                            value={parsedMetadata.when_to_use || ''}
                            onChange={(e) => updateMetadataField('when_to_use', e.target.value)}
                            placeholder="Critical for router matching..."
                        />
                    </div>
                </div>

                {/* Tool binder */}
                <div className="space-y-3">
                    <div className="flex items-center justify-between">
                        <h3 className="text-xs font-semibold text-text-muted uppercase tracking-wider">Bound Tools</h3>
                        <span className="text-[10px] bg-primary/20 text-primary px-1.5 rounded-full">{currentParsedTools.length}</span>
                    </div>
                    <div className="relative">
                        <SearchInput
                            type="text"
                            placeholder="Find MCP tools..."
                            value={toolSearch}
                            onChange={(e) => setToolSearch(e.target.value)}
                        />
                    </div>
                    <div className="max-h-96 overflow-y-auto pr-1">
                        <ToolServerTree
                            servers={availableServers}
                            selectedTools={currentParsedTools}
                            onToolToggle={handleToolToggle}
                            searchQuery={toolSearch}
                        />
                    </div>
                </div>

                {/* Quality checklist */}
                <div className="space-y-2">
                    <div className="flex items-center justify-between text-xs font-semibold text-text-muted uppercase">
                        <span>Quality Checklist</span>
                        <span>{qualityScore}%</span>
                    </div>
                    <div className="bg-black/20 border border-border rounded-lg p-3 space-y-2">
                        {qualityChecks.map((check, idx) => (
                            <div key={idx} className="flex items-start gap-2 text-xs">
                                {check.pass ? (
                                    <CheckCircle2 className="w-3.5 h-3.5 text-green-400 mt-0.5" />
                                ) : (
                                    <AlertTriangle className="w-3.5 h-3.5 text-yellow-400 mt-0.5" />
                                )}
                                <span className={cn(check.pass ? 'text-text-muted' : 'text-yellow-100')}>{check.label}</span>
                            </div>
                        ))}
                    </div>
                </div>

                {/* Asset stats */}
                <div className="space-y-2">
                    <h3 className="text-xs font-semibold text-text-muted uppercase tracking-wider">Skill Assets</h3>
                    <div className="grid grid-cols-3 gap-2 text-center text-xs">
                        <div className="bg-black/20 border border-border rounded-md p-2">
                            <div className="text-lg font-mono text-white">{resourceStats.referenceCount}</div>
                            <div className="text-[10px] text-text-muted uppercase">References</div>
                        </div>
                        <div className="bg-black/20 border border-border rounded-md p-2">
                            <div className="text-lg font-mono text-white">{resourceStats.scriptCount}</div>
                            <div className="text-[10px] text-text-muted uppercase">Scripts</div>
                        </div>
                        <div className="bg-black/20 border border-border rounded-md p-2">
                            <div className="text-lg font-mono text-white">{resourceStats.assetCount}</div>
                            <div className="text-[10px] text-text-muted uppercase">Assets</div>
                        </div>
                    </div>
                </div>

                {/* Lifecycle playbook */}
                <div className="space-y-2">
                    <h3 className="text-xs font-semibold text-text-muted uppercase tracking-wider">Creation Playbook</h3>
                    <div className="space-y-2">
                        {LIFECYCLE_STEPS.map((step) => (
                            <div key={step.title} className="border border-border rounded-md p-2 bg-black/10 flex items-start gap-2">
                                <ChevronRight className="w-3 h-3 mt-1 text-text-muted" />
                                <div>
                                    <p className="text-[11px] font-semibold text-text">{step.title}</p>
                                    <p className="text-[10px] text-text-muted leading-snug">{step.detail}</p>
                                </div>
                            </div>
                        ))}
                    </div>
                </div>
            </div>
        </div>
    );
};
