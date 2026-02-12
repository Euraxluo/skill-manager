import { useState, useEffect, useMemo } from 'react';
import { api } from '../lib/api';
import { MCPServer } from '../types';
import { YamlHelper } from '../lib/yamlHelper';

export const useToolManagement = (
    yamlContent: string,
    updateMetadataField: (field: string, value: any) => void
) => {
    const [availableServers, setAvailableServers] = useState<MCPServer[]>([]);
    const [toolSearch, setToolSearch] = useState('');

    // Fetch available tools
    useEffect(() => {
        api.getTools().then(setAvailableServers);
    }, []);

    // Flatten tools for search
    const availableTools = useMemo(() => {
        const tools: Array<{ server: string; name: string; description: string; }> = [];
        const traverse = (server: MCPServer) => {
            (server.tools || []).forEach(tool => {
                tools.push({ server: server.serverName, name: tool.name, description: tool.description || '' });
            });
            server.subScopes?.forEach(traverse);
        };
        availableServers.forEach(traverse);
        return tools.filter(t => t.name.toLowerCase().includes(toolSearch.toLowerCase()));
    }, [availableServers, toolSearch]);

    // Toggle tool in allowed_tools list
    const handleToolToggle = (toolName: string) => {
        const currentMeta = YamlHelper.parse(yamlContent);
        const currentTools = currentMeta.allowed_tools || [];
        let newTools;
        if (currentTools.includes(toolName)) {
            newTools = currentTools.filter(t => t !== toolName);
        } else {
            newTools = [...currentTools, toolName];
        }
        updateMetadataField('allowed_tools', newTools);
    };

    return {
        availableServers,
        availableTools,
        toolSearch,
        setToolSearch,
        handleToolToggle
    };
};
