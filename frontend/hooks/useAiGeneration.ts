import { useState } from 'react';
import { api } from '../lib/api';
import { YamlHelper } from '../lib/yamlHelper';

export const useAiGeneration = (
    yamlContent: string,
    setYamlContent: (content: string) => void,
    setMdContent: (content: string) => void
) => {
    const [aiPrompt, setAiPrompt] = useState('');
    const [isGenerating, setIsGenerating] = useState(false);
    const [showAiPanel, setShowAiPanel] = useState(false);

    const handleAiGenerate = async () => {
        if (!aiPrompt) return;
        setIsGenerating(true);
        try {
            const generated = await api.generateSkillContent(aiPrompt);

            const currentMeta = YamlHelper.parse(yamlContent);

            // Merge Metadata
            const newMeta = {
                ...currentMeta,
                description: generated.description || currentMeta.description,
                when_to_use: generated.when_to_use || currentMeta.when_to_use,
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

    return {
        aiPrompt,
        isGenerating,
        showAiPanel,
        setAiPrompt,
        setShowAiPanel,
        handleAiGenerate
    };
};
