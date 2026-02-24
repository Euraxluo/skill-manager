import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { YamlHelper } from '../lib/yamlHelper';

export const useQualityCheck = (
    files: any[],
    yamlContent: string,
    mdContent: string
) => {
    // Calculate resource stats
    const resourceStats = useMemo(() => {
        const referenceCount = files.filter(f => f.path.startsWith('references/') || f.path.startsWith('reference/')).length;
        const scriptCount = files.filter(f => f.path.startsWith('scripts/')).length;
        const assetCount = files.filter(f => f.path.startsWith('assets/')).length;
        return { referenceCount, scriptCount, assetCount };
    }, [files]);

    // Parse metadata (确保yamlContent是字符串)
    const parsedMetadata = useMemo(() => YamlHelper.parse(yamlContent || ''), [yamlContent]);

    // Calculate skill line count (确保mdContent是字符串)
    const skillLineCount = useMemo(() => (mdContent || '').split('\n').length, [mdContent]);

    const { t } = useTranslation();
    // Define quality checks
    const qualityChecks = useMemo(() => {
        return [
            { label: t('rightPanel.metadataComplete'), pass: Boolean(parsedMetadata.name && parsedMetadata.description && parsedMetadata.when_to_use) },
            { label: t('rightPanel.whenToUseLength'), pass: Boolean(parsedMetadata.when_to_use && parsedMetadata.when_to_use.length <= 200) },
            { label: t('rightPanel.toolsDocumented'), pass: Array.isArray(parsedMetadata.allowed_tools) && parsedMetadata.allowed_tools.length > 0 },
            { label: t('rightPanel.instructionLength'), pass: skillLineCount <= 500 },
            { label: t('rightPanel.atLeastOneReference'), pass: resourceStats.referenceCount > 0 },
            { label: t('rightPanel.reusableScripts'), pass: resourceStats.scriptCount + resourceStats.assetCount > 0 }
        ];
    }, [parsedMetadata, resourceStats, skillLineCount, t]);

    // Calculate quality score
    const qualityScore = useMemo(() => {
        if (qualityChecks.length === 0) return 0;
        const passed = qualityChecks.filter(c => c.pass).length;
        return Math.round((passed / qualityChecks.length) * 100);
    }, [qualityChecks]);

    return {
        resourceStats,
        qualityChecks,
        qualityScore,
        parsedMetadata,
        skillLineCount
    };
};
