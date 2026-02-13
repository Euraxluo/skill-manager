import React, { useState } from 'react';
import { MCPServer } from '../types';
import { Server, Box, ChevronRight, ChevronDown, CheckCircle2, XCircle, Plus } from 'lucide-react';
import { cn } from '../lib/utils';

interface ToolServerTreeProps {
    servers: MCPServer[];
    selectedTools?: string[];
    onToolToggle?: (toolName: string) => void;
    searchQuery?: string;
}

export const ToolServerTree: React.FC<ToolServerTreeProps> = ({
    servers,
    selectedTools = [],
    onToolToggle,
    searchQuery = ''
}) => {
    const ServerNode = ({ server, depth = 0 }: { server: MCPServer, depth?: number }) => {
        const [expanded, setExpanded] = useState(true);

        // Filter tools based on search
        const filteredTools = server.tools.filter(tool =>
            tool.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
            tool.description.toLowerCase().includes(searchQuery.toLowerCase())
        );

        // Check if any nested scopes have matching tools
        const hasMatchingNestedTools = server.subScopes?.some(scope =>
            scope.tools.some(t =>
                t.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
                t.description.toLowerCase().includes(searchQuery.toLowerCase())
            )
        ) || false;

        // Don't render if no matching tools and no nested matches
        if (searchQuery && filteredTools.length === 0 && !hasMatchingNestedTools) {
            return null;
        }

        return (
            <div className="mb-1.5">
                <div
                    className={cn(
                        "flex items-center gap-1.5 p-1.5 rounded-md hover:bg-surface/50 cursor-pointer select-none",
                        depth > 0 && "ml-4"
                    )}
                    onClick={() => setExpanded(!expanded)}
                >
                    {expanded ?
                        <ChevronDown className="w-3.5 h-3.5 text-text-muted shrink-0" /> :
                        <ChevronRight className="w-3.5 h-3.5 text-text-muted shrink-0" />
                    }
                    <div className="flex items-center gap-1.5 flex-1 min-w-0">
                        <Server className={cn("w-3.5 h-3.5 shrink-0", depth === 0 ? "text-primary" : "text-text-muted")} />
                        <span className="font-medium text-xs truncate">{server.serverName}</span>
                    </div>
                    <div className="flex items-center gap-1 shrink-0">
                        {server.status === 'connected' ? (
                            <span className="flex items-center gap-0.5 text-[10px] text-green-400 bg-green-400/10 px-1 py-0.5 rounded border border-green-400/20">
                                <CheckCircle2 className="w-2.5 h-2.5" /> Connected
                            </span>
                        ) : (
                            <span className="flex items-center gap-0.5 text-[10px] text-red-400 bg-red-400/10 px-1 py-0.5 rounded border border-red-400/20">
                                <XCircle className="w-2.5 h-2.5" /> Disconnected
                            </span>
                        )}
                    </div>
                </div>

                {expanded && (
                    <div className="mt-0.5 ml-3 border-l border-border pl-3 space-y-0.5">
                        {/* Tools */}
                        {filteredTools.map((tool) => {
                            const isSelected = selectedTools.includes(tool.name);
                            const isInteractive = !!onToolToggle;

                            return (
                                <div
                                    key={tool.name}
                                    data-testid={`tool-row-${tool.name}`}
                                    className={cn(
                                        "flex items-start gap-2 p-1.5 rounded-md group transition-all",
                                        isInteractive && "cursor-pointer",
                                        isSelected
                                            ? "bg-primary/10 border border-primary/50"
                                            : "hover:bg-surface border border-transparent hover:border-border"
                                    )}
                                    onClick={() => isInteractive && onToolToggle(tool.name)}
                                >
                                    {isInteractive && (
                                        <div className={cn(
                                            "mt-0.5 w-3 h-3 border rounded-sm flex items-center justify-center shrink-0",
                                            isSelected ? "bg-primary border-primary" : "border-text-muted group-hover:border-text"
                                        )}>
                                            {isSelected && <Plus className="w-2.5 h-2.5 text-white" />}
                                        </div>
                                    )}
                                    {!isInteractive && <Box className="w-3.5 h-3.5 text-purple-400 mt-0.5 shrink-0" />}
                                    <div className="flex flex-col min-w-0 flex-1">
                                        <span className={cn(
                                            "text-xs font-mono truncate",
                                            isSelected ? "text-text" : "text-text group-hover:text-purple-300"
                                        )}>
                                            {tool.name}
                                        </span>
                                        <span className="text-[10px] text-text-muted truncate leading-snug">{tool.description}</span>
                                    </div>
                                </div>
                            );
                        })}
                        {/* Nested Scopes */}
                        {server.subScopes?.map((scope, idx) => (
                            <ServerNode key={idx} server={scope} depth={depth + 1} />
                        ))}
                    </div>
                )}
            </div>
        );
    };

    if (servers.length === 0) {
        return <div className="text-[11px] text-text-muted text-center py-2">No MCP servers available</div>;
    }

    return (
        <div className="space-y-1.5">
            {servers.map((server, idx) => (
                <ServerNode key={idx} server={server} />
            ))}
        </div>
    );
};
