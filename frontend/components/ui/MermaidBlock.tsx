import React, { useState, useEffect } from 'react';
import mermaid from 'mermaid';

interface MermaidBlockProps {
    chart: string;
}

export const MermaidBlock: React.FC<MermaidBlockProps> = ({ chart }) => {
    const [svg, setSvg] = useState<string | null>(null);
    const [error, setError] = useState<string | null>(null);

    useEffect(() => {
        mermaid.initialize({
            startOnLoad: false,
            theme: 'dark',
            securityLevel: 'loose'
        });

        const render = async () => {
            try {
                setError(null);
                // Remove Markdown code block syntax if present
                const cleanChart = chart.replace(/```mermaid\n?|```/g, "").trim();

                // Generate unique ID for this diagram
                const id = `mermaid-${Math.random().toString(36).substr(2, 9)}`;

                const { svg: svgContent } = await mermaid.render(id, cleanChart);
                setSvg(svgContent);
            } catch (e: any) {
                console.error("Mermaid render error", e);
                setSvg(null);
                setError(e.message || String(e));
            }
        };
        render();
    }, [chart]);

    if (error) {
        return (
            <div className="my-4 p-4 bg-surface rounded border border-red-900/50">
                <div className="text-xs text-red-400 mb-2 font-mono uppercase">Mermaid Render Error</div>
                <pre className="text-xs text-red-300 font-mono bg-black/20 p-2 rounded overflow-auto whitespace-pre-wrap">
                    {error}
                </pre>
                <pre className="mt-2 text-xs text-text-muted font-mono bg-black/20 p-2 rounded overflow-auto">
                    {chart}
                </pre>
            </div>
        )
    }

    if (!svg) {
        return (
            <div className="my-4 p-4 bg-surface rounded border border-border">
                <div className="text-xs text-text-muted mb-2 font-mono uppercase">Rendering Mermaid...</div>
            </div>
        )
    }

    return (
        <div className="my-4 p-4 bg-surface rounded border border-border flex justify-center overflow-auto">
            <div dangerouslySetInnerHTML={{ __html: svg }} />
        </div>
    );
};

export default MermaidBlock;
