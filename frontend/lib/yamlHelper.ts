import { SkillDefinition } from '../types';

/**
 * YAML Frontmatter Helper
 * 正确处理 SKILL.md 中的 YAML frontmatter (--- 块)
 */
export const YamlHelper = {
    /**
     * 从完整的 SKILL.md 内容中提取 frontmatter 和 markdown
     */
    extractFrontmatter: (content: string): { yaml: string; markdown: string } => {
        const match = content.match(/^---\n([\s\S]*?)\n---\n([\s\S]*)$/);
        if (match) {
            return {
                yaml: match[1].trim(),
                markdown: match[2].trim()
            };
        }
        // 如果没有 frontmatter,返回空 yaml 和完整内容
        return { yaml: '', markdown: content.trim() };
    },

    /**
     * 合并 frontmatter 和 markdown 成完整的 SKILL.md
     */
    combineFrontmatter: (yaml: string, markdown: string): string => {
        // 确保参数是字符串
        const yamlStr = (yaml || '').toString();
        const markdownStr = (markdown || '').toString();

        if (!yamlStr.trim()) {
            return markdownStr;
        }
        return `---\n${yamlStr.trim()}\n---\n${markdownStr}`;
    },

    /**
     * 解析 YAML 文本为对象
     */
    parse: (text: string): Partial<SkillDefinition> => {
        // 确保text是字符串
        if (!text || typeof text !== 'string') {
            return {};
        }

        const res: any = {};
        const lines = text.split('\n');

        for (let i = 0; i < lines.length; i++) {
            const line = lines[i];
            if (!line.trim() || line.trim().startsWith('#')) continue;

            // Match key: value
            const keyMatch = line.match(/^([a-z_]+):\s*(.*)$/);
            if (keyMatch) {
                const key = keyMatch[1];
                let val = keyMatch[2].trim();

                // Handle Arrays [a, b]
                if (val.startsWith('[') && val.endsWith(']')) {
                    res[key] = val.slice(1, -1).split(',').map(s => s.trim().replace(/^['""]|['""]$/g, '')).filter(Boolean);
                }
                // Handle quoted strings
                else if ((val.startsWith('"') && val.endsWith('"')) || (val.startsWith("'") && val.endsWith("'"))) {
                    res[key] = val.slice(1, -1);
                } else {
                    res[key] = val;
                }
            }
        }
        return res;
    },

    /**
     * 将对象序列化为 YAML 文本
     */
    dump: (data: Partial<SkillDefinition>): string => {
        const fields = [
            { key: 'name', val: data.name || '' },
            { key: 'version', val: data.version || '' },
            { key: 'description', val: `"${(data.description || '').replace(/"/g, '\\"')}"` },
            { key: 'when_to_use', val: `"${(data.when_to_use || '').replace(/"/g, '\\"')}"` },
            { key: 'allowed_tools', val: `[${(data.allowed_tools || []).map(t => `"${t}"`).join(', ')}]` },
            { key: 'tags', val: `[${(data.tags || []).map(t => `"${t}"`).join(', ')}]` },
            { key: 'author', val: data.author || '' },
        ];

        return fields.map(f => `${f.key}: ${f.val}`).join('\n');
    }
};
