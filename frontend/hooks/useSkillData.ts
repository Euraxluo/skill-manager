import { useState, useEffect, useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import { useParams, useSearchParams } from 'react-router-dom';
import { api } from '../lib/api';
import { createDraftKey, useSkillStore } from '../store/useSkillStore';
import { SkillDefinition, SkillHistoryEntry, SkillFile } from '../types';
import { YamlHelper } from '../lib/yamlHelper';

export const useSkillData = () => {
    const { t } = useTranslation();
    const { id } = useParams<{ id: string }>();
    const [searchParams, setSearchParams] = useSearchParams();
    const isNew = searchParams.get('new') === 'true';
    const namespace = searchParams.get('namespace') || 'default';
    const { drafts, addDraft, removeDraft } = useSkillStore();
    const draftKey = id ? createDraftKey(namespace, id) : '';
    const localDraft = id ? drafts[draftKey] : undefined;

    const [skill, setSkill] = useState<SkillDefinition | null>(null);
    const [loading, setLoading] = useState(!isNew);
    const [isSaving, setIsSaving] = useState(false);
    const [yamlContent, setYamlContent] = useState<string>('');
    const [mdContent, setMdContent] = useState<string>('');
    const [history, setHistory] = useState<SkillHistoryEntry[]>([]);
    const [fileReadVersion, setFileReadVersion] = useState<string | undefined>(undefined);
    const [latestVersion, setLatestVersion] = useState<string | undefined>(undefined);

    const refreshHistory = useCallback(async () => {
        if (!id) return;
        try {
            const [historyData, latestSkill] = await Promise.all([
                api.getSkillHistory(id, namespace),
                api.getSkillById(id, namespace),
            ]);
            setHistory(historyData);
            setLatestVersion(latestSkill.version);

            const backendHasDraft = historyData.some(
                (item) => String(item.version || '').trim().toLowerCase() === 'draft'
            );

            // Reconcile cross-tab state: if backend no longer has draft (e.g. published elsewhere),
            // drop stale local draft and switch view back to latest.
            if (!backendHasDraft && localDraft && !isNew) {
                removeDraft(id, namespace);
                if (
                    String(skill?.version || '').trim().toLowerCase() === 'draft' ||
                    String(fileReadVersion || '').trim().toLowerCase() === 'draft'
                ) {
                    setSkill(latestSkill);
                    setFileReadVersion(undefined);
                    const skillDoc = latestSkill.files?.find((f) => f.path === 'SKILL.md');
                    const skillDocContent = typeof skillDoc?.content === 'string' ? skillDoc.content : null;
                    if (skillDocContent) {
                        const { yaml, markdown } = YamlHelper.extractFrontmatter(skillDocContent);
                        setYamlContent(yaml || latestSkill.metadata || '');
                        setMdContent(markdown || latestSkill.instruction || '');
                    } else {
                        setYamlContent(latestSkill.metadata || '');
                        setMdContent(latestSkill.instruction || '');
                    }
                }
            }
        } catch (e) {
            console.error("Failed to load history", e);
            setHistory([]);
        }
    }, [id, namespace, localDraft, isNew, removeDraft, skill?.version, fileReadVersion]);

    // Initialize skill data
    useEffect(() => {
        const init = async () => {
            if (!id) {
                setLoading(false);
                return;
            }

            let loadedSkill: SkillDefinition | undefined;
            let loadedFromLocalDraft = false;

            if (localDraft) {
                loadedSkill = localDraft;
                loadedFromLocalDraft = true;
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
                        name: t('templates.untitledSkill'),
                        description: '',
                        when_to_use: '',
                        allowed_tools: [],
                        tags: [],
                        author: t('common.me')
                    });
                    const defaultMd = `# ${t('templates.untitledSkill')}\n\n${t('templates.describeLogic')}`;
                    const skillContent = YamlHelper.combineFrontmatter(defaultYaml, defaultMd);

                    loadedSkill = {
                        id: id,
                        name: t('templates.untitledSkill'),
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
                        author: t('common.me'),
                        last_updated: new Date().toISOString(),
                        install_count: 0
                    };
                }
            }

            if (loadedSkill) {
                setSkill(loadedSkill);
                if (!loadedFromLocalDraft) {
                    setLatestVersion(loadedSkill.version);
                }
                const versionForRead =
                    String(loadedSkill.version || '').trim().toLowerCase() === 'draft'
                        ? 'Draft'
                        : undefined;
                setFileReadVersion(versionForRead);

                // Extract YAML and Markdown from SKILL.md
                const skillDoc = loadedSkill.files?.find(f => f.path === 'SKILL.md');
                let skillDocContent = typeof skillDoc?.content === 'string' ? skillDoc.content : null;
                if (!skillDocContent) {
                    try {
                        skillDocContent = await api.getSkillFileContent(id, 'SKILL.md', namespace, versionForRead);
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
    }, [id, isNew, namespace, localDraft]);

    // Fetch history whenever we have an id (including "new" skills after they've been saved/published)
    useEffect(() => {
        refreshHistory();
    }, [refreshHistory]);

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
                    content = await api.getSkillFileContent(id, f.path, namespace, fileReadVersion);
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
            await refreshHistory();
            if (isNew) {
                const next = new URLSearchParams(searchParams);
                next.delete('new');
                setSearchParams(next, { replace: true });
            }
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
            setLatestVersion(loadedSkill.version);
            setHistory(historyData);
            setFileReadVersion(
                String(loadedSkill.version || '').trim().toLowerCase() === 'draft'
                    ? 'Draft'
                    : undefined
            );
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
        removeDraft(id, namespace);
    };

    const switchVersion = async (version: string) => {
        if (!id) return;
        await api.switchSkillVersion(id, version, namespace);
        await refreshSkillAndHistory();
    };

    const viewVersion = async (version: string): Promise<'ok' | 'draft_missing' | 'error'> => {
        if (!id) return 'error';
        const target = String(version || '').trim();
        if (!target) return 'error';
        try {
            const loadedSkill = await api.getSkillVersion(id, target, namespace);
            setSkill(loadedSkill);
            setFileReadVersion(target);
            const skillDoc = loadedSkill.files?.find(f => f.path === 'SKILL.md');
            const skillDocContent = typeof skillDoc?.content === 'string' ? skillDoc.content : null;
            if (skillDocContent) {
                const { yaml, markdown } = YamlHelper.extractFrontmatter(skillDocContent);
                setYamlContent(yaml || loadedSkill.metadata || '');
                setMdContent(markdown || loadedSkill.instruction || '');
            } else {
                try {
                    const fetched = await api.getSkillFileContent(id, 'SKILL.md', namespace, target);
                    const { yaml, markdown } = YamlHelper.extractFrontmatter(fetched);
                    setYamlContent(yaml || loadedSkill.metadata || '');
                    setMdContent(markdown || loadedSkill.instruction || '');
                } catch {
                    setYamlContent(loadedSkill.metadata || '');
                    setMdContent(loadedSkill.instruction || '');
                }
            }
            await refreshHistory();
            return 'ok';
        } catch (e) {
            // Cross-tab race: draft may be published/cleared elsewhere.
            if (target.toLowerCase() === 'draft') {
                await refreshHistory();
                return 'draft_missing';
            }
            console.error('Failed to view version', e);
            return 'error';
        }
    };

    const backendDraft = String(skill?.version || '').trim().toLowerCase() === 'draft';
    const hasLocalDraft = !!localDraft;

    return {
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
        isDraft: backendDraft || hasLocalDraft,
        fileReadVersion,
        hasLocalDraft,
        setYamlContent,
        setMdContent,
        updateMetadataField,
        saveSkill,
        refreshSkillAndHistory,
        publishSkill,
        switchVersion,
        viewVersion,
    };
};
