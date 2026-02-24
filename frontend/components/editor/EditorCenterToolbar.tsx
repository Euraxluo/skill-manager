import React from 'react';
import { useTranslation } from 'react-i18next';
import { PanelLeft, PanelRight, PanelLeftClose, PanelRightClose } from 'lucide-react';
import { Tabs, TabsList, TabsTrigger } from '../../components/ui/Tabs';
import { EditorTab } from '../../types';
import { cn } from '../../lib/utils';

interface EditorCenterToolbarProps {
    activeTab: EditorTab;
    setActiveTab: (tab: EditorTab) => void;
    leftPanelOpen: boolean;
    rightPanelOpen: boolean;
    onToggleLeftPanel: () => void;
    onToggleRightPanel: () => void;
}

export const EditorCenterToolbar = ({
    activeTab,
    setActiveTab,
    leftPanelOpen,
    rightPanelOpen,
    onToggleLeftPanel,
    onToggleRightPanel,
}: EditorCenterToolbarProps) => {
    const { t } = useTranslation();

    return (
        <div className="flex items-center justify-between gap-2 px-3 py-1 border-b border-border bg-[#1E1E1E] shrink-0 min-h-0">
            <Tabs value={activeTab} onValueChange={(val) => setActiveTab(val as EditorTab)}>
                <TabsList className="h-6 bg-surface/80 border border-border p-0.5">
                    <TabsTrigger value="editor" className="px-2 py-0.5 text-[10px]">
                        {t('editor.code')}
                    </TabsTrigger>
                    <TabsTrigger value="preview" className="px-2 py-0.5 text-[10px]">
                        {t('editor.preview')}
                    </TabsTrigger>
                    <TabsTrigger value="diff" className="px-2 py-0.5 text-[10px]">
                        {t('editor.diff')}
                    </TabsTrigger>
                </TabsList>
            </Tabs>

            <div className="flex items-center gap-0.5">
                <button
                    type="button"
                    onClick={onToggleLeftPanel}
                    title={leftPanelOpen ? t('editor.hideLeftPanel') : t('editor.showLeftPanel')}
                    className={cn(
                        'p-1 rounded-md transition-colors',
                        leftPanelOpen
                            ? 'bg-primary/20 text-primary hover:bg-primary/30'
                            : 'text-text-muted hover:text-text hover:bg-surface'
                    )}
                >
                    {leftPanelOpen ? (
                        <PanelLeftClose className="w-3 h-3" />
                    ) : (
                        <PanelLeft className="w-3 h-3" />
                    )}
                </button>
                <button
                    type="button"
                    onClick={onToggleRightPanel}
                    title={rightPanelOpen ? t('editor.hideRightPanel') : t('editor.showRightPanel')}
                    className={cn(
                        'p-1 rounded-md transition-colors',
                        rightPanelOpen
                            ? 'bg-primary/20 text-primary hover:bg-primary/30'
                            : 'text-text-muted hover:text-text hover:bg-surface'
                    )}
                >
                    {rightPanelOpen ? (
                        <PanelRightClose className="w-3 h-3" />
                    ) : (
                        <PanelRight className="w-3 h-3" />
                    )}
                </button>
            </div>
        </div>
    );
};
