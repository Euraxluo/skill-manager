import { ArrowLeft, Save, Upload } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { Tabs, TabsList, TabsTrigger } from '../../components/ui/Tabs';
import { EditorTab, SkillDefinition } from '../../types';

interface EditorHeaderProps {
    skill: SkillDefinition;
    activeTab: EditorTab;
    setActiveTab: (tab: EditorTab) => void;
    activeFileLanguage: string;
    isSaving: boolean;
    handleSave: () => void;
    isDraft: boolean;
    onPublishClick?: () => void;
}

export const EditorHeader = ({
    skill,
    activeTab,
    setActiveTab,
    activeFileLanguage,
    isSaving,
    handleSave,
    isDraft,
    onPublishClick,
}: EditorHeaderProps) => {
    const navigate = useNavigate();
    const scope = skill.namespace || skill.author || 'local';
    const title = `${scope} / ${skill.name}`;
    const formatVersion = (version?: string) => {
        const raw = (version || '').trim();
        if (!raw) return 'v1.0.0';
        return /^v/i.test(raw) ? raw : `v${raw}`;
    };

    return (
        <header className="h-14 border-b border-border bg-[#0F1117] flex items-center justify-between px-4 z-10 shrink-0">
            <div className="flex items-center gap-4">
                <button
                    onClick={() => navigate(`/?namespace=${encodeURIComponent(skill.namespace || 'local')}`)}
                    className="text-text-muted hover:text-white transition-colors"
                >
                    <ArrowLeft className="w-5 h-5" />
                </button>
                <div className="flex flex-col">
                    <span className="font-mono text-sm font-semibold text-white">{title}</span>
                    <span className="text-xs text-text-muted flex items-center gap-1">
                        {formatVersion(skill.version)}
                        {isDraft && <Badge variant="warning" className="ml-2">UNSAVED DRAFT</Badge>}
                    </span>
                </div>
            </div>

            <div className="flex items-center gap-2">
                <Tabs value={activeTab} onValueChange={(val) => setActiveTab(val as EditorTab)}>
                    <TabsList className="mr-4">
                        <TabsTrigger value="editor">Code</TabsTrigger>
                        <TabsTrigger value="preview">Preview</TabsTrigger>
                        <TabsTrigger value="diff">Diff</TabsTrigger>
                    </TabsList>
                </Tabs>

                <Button
                    onClick={handleSave}
                    disabled={isSaving}
                    loading={isSaving}
                    variant="primary"
                >
                    <Save className="w-4 h-4" />
                    Save
                </Button>
                {onPublishClick && (
                    <Button
                        onClick={onPublishClick}
                        variant="secondary"
                        className="border border-primary/50 text-primary hover:bg-primary/10"
                    >
                        <Upload className="w-4 h-4" />
                        Publish
                    </Button>
                )}
            </div>
        </header>
    );
};
