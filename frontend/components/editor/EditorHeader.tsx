import React from 'react';
import { ArrowLeft, Save, Upload } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { SkillDefinition } from '../../types';

interface EditorHeaderProps {
    skill: SkillDefinition;
    activeFileLanguage: string;
    isSaving: boolean;
    handleSave: () => void;
    isDraft: boolean;
    onPublishClick?: () => void;
}

export const EditorHeader = ({
    skill,
    activeFileLanguage,
    isSaving,
    handleSave,
    isDraft,
    onPublishClick,
}: EditorHeaderProps) => {
    const navigate = useNavigate();
    const scope = skill.namespace || skill.author || 'local';
    const displayVersion = isDraft ? 'Draft' : skill.version;
    const formatVersion = (version?: string) => {
        const raw = (version || '').trim();
        if (!raw) return 'v1.0.0';
        if (raw.toLowerCase() === 'draft') return 'Draft';
        return /^v/i.test(raw) ? raw : `v${raw}`;
    };

    return (
        <header className="min-h-11 max-h-14 border-b border-border bg-[#0F1117] flex items-center justify-between gap-2 px-3 py-1.5 z-10 shrink-0">
            <div className="flex items-center gap-2 min-w-0 flex-1">
                <button
                    onClick={() => navigate(`/?namespace=${encodeURIComponent(skill.namespace || 'local')}`)}
                    className="text-text-muted hover:text-white transition-colors p-0.5 -m-0.5 shrink-0"
                >
                    <ArrowLeft className="w-4 h-4" />
                </button>
                <div className="flex flex-col leading-tight min-w-0">
                        <span className="font-mono text-[10px] sm:text-xs text-text-muted">
                        {scope} / {formatVersion(displayVersion)}
                        {isDraft && <Badge variant="warning" className="ml-1.5 text-[9px]">DRAFT</Badge>}
                    </span>
                    <span className="font-mono text-[10px] sm:text-xs font-semibold text-white break-words line-clamp-2">{skill.name}</span>
                </div>
            </div>

            <div className="flex items-center gap-1 sm:gap-1.5 shrink-0">
                <Button
                    onClick={handleSave}
                    disabled={isSaving}
                    loading={isSaving}
                    variant="primary"
                    size="sm"
                    title="Save"
                >
                    <Save className="w-3.5 h-3.5 shrink-0" />
                    <span className="hidden sm:inline">Save</span>
                </Button>
                {onPublishClick && (
                    <Button
                        onClick={onPublishClick}
                        variant="secondary"
                        size="sm"
                        className="border border-primary/50 text-primary hover:bg-primary/10"
                        title="Publish"
                    >
                        <Upload className="w-3.5 h-3.5 shrink-0" />
                        <span className="hidden sm:inline">Publish</span>
                    </Button>
                )}
            </div>
        </header>
    );
};
