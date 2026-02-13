import { useState, useEffect } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { api } from '../lib/api';
import { useSkillStore } from '../store/useSkillStore';
import { SkillDefinition, SkillHistoryEntry, SkillFile } from '../types';
import { YamlHelper } from '../lib/yamlHelper';

export const useSkillData = () => {
    const { id } = useParams<{ id: string }>();
    const [searchParams] = useSearchParams();
    const isNew = searchParams.get('new') === 'true';
    const namespace = searchParams.get('namespace') || 'default';
    const { drafts, addDraft, removeDraft } = useSkillStore();

    const [skill, setSkill] = useState<SkillDefinition | null>(null);
    const [loading, setLoading] = useState(!isNew);
    const [isSaving, setIsSaving] = useState(false);
    const [yamlContent, setYamlContent] = useState<string>('');
    const [mdContent, setMdContent] = useState<string>('');
    const [history, setHistory] = useState<SkillHistoryEntry[]>([]);

    // Initialize skill data
    useEffect(() => {
        const init = async () => {
            if (!id) {
                setLoading(false);
                return;
            }

            let loadedSkill: SkillDefinition | undefined;

            if (drafts[id]) {
                loadedSkill = drafts[id];
            } else {
                // Whenever we have id and no draft, try API first (so after publish we show latest, not default)
                try {
                    loadedSkill = await api.getSkillById(id, namespace);
                } catch (e) {
                    console.error("Failed to load skill", e);
                }
                // Only use default template for brand-new skill not yet saved (API 404)
                if (!loadedSkill && isNew) {
                    const defaultYaml = YamlHelper.dump({
                        name: 'untitled-skill',
                        description: '',
                        when_to_use: '',
                        allowed_tools: [],
                        tags: [],
                        author: 'me'
                    });
                    const defaultMd = '# Untitled Skill\n\nDescribe your skill logic here.';
                    const skillContent = YamlHelper.combineFrontmatter(defaultYaml, defaultMd);

                    loadedSkill = {
                        id: id,
                        name: 'untitled-skill',
                        version: '0.0.1',
                        description: '',
                        when_to_use: '',
                        allowed_tools: [],
                        ttl: 60,
                        instruction: defaultMd,
                        metadata: defaultYaml,
                        files: [{
                            path: 'SKILL.md',
                            content: skillContent,
                            type: 'skill',
                            language: 'markdown'
                        }],
                        tags: [],
                        author: 'me',
                        last_updated: new Date().toISOString(),
                        install_count: 0
                    };
                }
            }

            if (loadedSkill) {
                setSkill(loadedSkill);

                // Extract YAML and Markdown from SKILL.md
                const skillDoc = loadedSkill.files?.find(f => f.path === 'SKILL.md');
                let skillDocContent = typeof skillDoc?.content === 'string' ? skillDoc.content : null;
                if (!skillDocContent) {
                    try {
                        skillDocContent = await api.getSkillFileContent(id, 'SKILL.md', namespace);
                    } catch (e) {
                        console.error("Failed to load SKILL.md content", e);
                    }
                }

                if (skillDocContent) {
                    const { yaml, markdown } = YamlHelper.extractFrontmatter(skillDocContent);
                    setYamlContent(yaml || loadedSkill.metadata || '');
                    setMdContent(markdown || loadedSkill.instruction || '');
                } else {
                    setYamlContent(loadedSkill.metadata || '');
                    setMdContent(loadedSkill.instruction || '');
                }
            }
            setLoading(false);
        };
        init();
    }, [id, isNew, namespace, drafts]);

    // Fetch history whenever we have an id (including "new" skills after they've been saved/published)
    useEffect(() => {
        const fetchHistory = async () => {
            if (!id) return;
            try {
                const historyData = await api.getSkillHistory(id, namespace);
                setHistory(historyData);
            } catch (e) {
                console.error("Failed to load history", e);
                setHistory([]);
            }
        };
        fetchHistory();
    }, [id, namespace]);

    // Update metadata field
    const updateMetadataField = (field: keyof SkillDefinition, value: any) => {
        const currentMeta = YamlHelper.parse(yamlContent);
        const newMeta = { ...currentMeta, [field]: value };
        const fullMeta = {
            name: skill?.name,
            description: skill?.description,
            when_to_use: skill?.when_to_use,
            allowed_tools: skill?.allowed_tools,
            tags: skill?.tags,
            author: skill?.author,
            ...newMeta
        };
        setYamlContent(YamlHelper.dump(fullMeta));
    };

    // Save skill
    const saveSkill = async (files: SkillFile[], fileContents: Record<string, string>) => {
        if (!skill || !id) return;
        setIsSaving(true);

        const meta = YamlHelper.parse(yamlContent);
        const combinedSkill = YamlHelper.combineFrontmatter(yamlContent, mdContent);
        const additionalFiles: SkillFile[] = [];
        for (const f of files.filter(file => file.path !== 'SKILL.md')) {
            let content = fileContents[f.path];
            if (content === undefined && id) {
                try {
                    content = await api.getSkillFileContent(id, f.path, namespace);
                } catch {
                    content = f.content ?? '';
                }
            }
            additionalFiles.push({
                ...f,
                content: content ?? '',
            });
        }

        const updatedSkill: SkillDefinition = {
            ...skill,
            ...meta,
            metadata: yamlContent,
            instruction: mdContent,
            files: [
                {
                    path: 'SKILL.md',
                    content: combinedSkill,
                    type: 'skill' as const,
                    language: 'markdown'
                },
                ...additionalFiles
            ],
            last_updated: new Date().toISOString()
        };
        // 保存时强制使用当前页 namespace（来自 URL），避免被 meta 覆盖成 default 导致 local 误走 S3
        updatedSkill.namespace = namespace;

        setSkill(updatedSkill);
        addDraft(updatedSkill);

        try {
            await api.saveDraft(id, updatedSkill);
            await new Promise(r => setTimeout(r, 500));
        } catch (e) {
            console.error(e);
        } finally {
            setIsSaving(false);
        }

        return updatedSkill;
    };

    // Refresh skill + history from API (e.g. after publish or switch version)
    const refreshSkillAndHistory = async () => {
        if (!id) return;
        try {
            const [loadedSkill, historyData] = await Promise.all([
                api.getSkillById(id, namespace),
                api.getSkillHistory(id, namespace),
            ]);
            setSkill(loadedSkill);
            setHistory(historyData);
            const skillDoc = loadedSkill.files?.find(f => f.path === 'SKILL.md');
            const skillDocContent = typeof skillDoc?.content === 'string' ? skillDoc.content : null;
            if (skillDocContent) {
                const { yaml, markdown } = YamlHelper.extractFrontmatter(skillDocContent);
                setYamlContent(yaml || loadedSkill.metadata || '');
                setMdContent(markdown || loadedSkill.instruction || '');
            }
        } catch (e) {
            console.error('Failed to refresh skill/history', e);
        }
    };

    const publishSkill = async (version: string, message: string) => {
        if (!id || !skill) return;
        await api.publishSkill(id, version, message, { ...skill, namespace });
        await refreshSkillAndHistory();
        // 发布成功后，本地 draft 由后端清理，这里同步清除前端的 draft 状态
        removeDraft(id);
    };

    const switchVersion = async (version: string) => {
        if (!id) return;
        await api.switchSkillVersion(id, version, namespace);
        await refreshSkillAndHistory();
    };

    // Compute history to include draft if exists
    const historyWithDraft = (() => {
        if (id && drafts[id]) {
            const draftEntry: SkillHistoryEntry = {
                version: 'Draft',
                timestamp: drafts[id].last_updated || new Date().toISOString(),
                author: drafts[id].author || 'me',
                changelog: 'Current working draft'
            };
            // Avoid duplicate draft entry if api already returns it (unlikely but good safety)
            return [draftEntry, ...history.filter(h => h.version !== 'Draft')];
        }
        return history;
    })();

    return {
        id,
        namespace,
        skill,
        loading,
        isSaving,
        yamlContent,
        mdContent,
        history: historyWithDraft,
        isNew,
        isDraft: id ? !!drafts[id] : false,
        setYamlContent,
        setMdContent,
        updateMetadataField,
        saveSkill,
        refreshSkillAndHistory,
        publishSkill,
        switchVersion,
    };
};
