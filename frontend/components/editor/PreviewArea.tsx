import React from 'react';
import ReactMarkdown from 'react-markdown';
import Editor from '@monaco-editor/react';
import { FileCategory } from '../../types';
import remarkGfm from 'remark-gfm';
import rehypeRaw from 'rehype-raw';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import { vscDarkPlus } from 'react-syntax-highlighter/dist/esm/styles/prism';
import 'github-markdown-css/github-markdown-dark.css';
import { FileText, Edit, Download, Plus, Minus, RotateCcw, Music } from 'lucide-react';
import { MermaidBlock } from '../../components/ui/MermaidBlock';
import { CsvEditor } from './CsvEditor';
import { OfficeEditor } from '../../pages/OfficePage';

interface PreviewAreaProps {
    activeFile: string;
    activeFileCategory: FileCategory;
    activeFileLanguage: string;
    yamlContent: string;
    mdContent: string;
    fileContents: Record<string, string>;
    handleOpenOffice: (fileName: string, contentUrl: string) => void;
}

export const PreviewArea = ({
    activeFile,
    activeFileCategory,
    activeFileLanguage,
    yamlContent,
    mdContent,
    fileContents,
    handleOpenOffice
}: PreviewAreaProps) => {
    const isMarkdownFile =
        activeFileCategory === 'markdown' ||
        activeFileLanguage === 'markdown' ||
        activeFile.toLowerCase().endsWith('.md') ||
        activeFile.toLowerCase().endsWith('.markdown');

    // Image Preview State
    const [scale, setScale] = React.useState(1);
    const [position, setPosition] = React.useState({ x: 0, y: 0 });
    const [isDragging, setIsDragging] = React.useState(false);
    const [dragStart, setDragStart] = React.useState({ x: 0, y: 0 });
    const containerRef = React.useRef<HTMLDivElement>(null);

    // Reset state when active file changes
    React.useEffect(() => {
        setScale(1);
        setPosition({ x: 0, y: 0 });
    }, [activeFile]);

    // Handle wheel event with non-passive listener to prevent default browser zooming
    React.useEffect(() => {
        const container = containerRef.current;
        if (!container) return;

        const onWheel = (e: WheelEvent) => {
            if (e.ctrlKey || e.metaKey) {
                // Allow browser zoom if ctrl/cmd is pressed, or prevent it? 
                // User said "zooming the image triggers page zoom", usually checking e.deltaY is enough for pinch-zoom on trackpad?
                // Actually, standard pinch-to-zoom on trackpad sends Ctrl+Wheel events on some browsers.
                // But usually standard mouse wheel just scrolls.
                // To zoom image, we usually just want to capture wheel events.
                e.preventDefault();
                e.stopPropagation();
            } else {
                e.preventDefault();
                e.stopPropagation();
            }

            const scaleSensitivity = 0.1;
            // Check deltaY. For trackpad pinch, browsers behave differently, but generally deltaY is the main indicator.
            const delta = e.deltaY > 0 ? -scaleSensitivity : scaleSensitivity;

            // We need to use functional update for setScale because this closure might have stale state
            // However, scale is in dependency array? No, adding scale to dependency array of useEffect 
            // would cause re-binding listener on every zoom, which is fine but maybe slight perf hit.
            // Better to use functional update setScale(s => ...)

            setScale(s => {
                const newScale = Math.max(0.1, Math.min(5, s + delta));
                return newScale;
            });
        };

        container.addEventListener('wheel', onWheel, { passive: false });

        return () => {
            container.removeEventListener('wheel', onWheel);
        };
    }, []);

    const handleMouseDown = (e: React.MouseEvent) => {
        e.preventDefault();
        setIsDragging(true);
        setDragStart({ x: e.clientX - position.x, y: e.clientY - position.y });
    };

    const handleMouseMove = (e: React.MouseEvent) => {
        if (!isDragging) return;
        e.preventDefault();
        setPosition({
            x: e.clientX - dragStart.x,
            y: e.clientY - dragStart.y
        });
    };

    const handleMouseUp = () => {
        setIsDragging(false);
    };

    const handleZoomIn = () => setScale(s => Math.min(5, s + 0.1));
    const handleZoomOut = () => setScale(s => Math.max(0.1, s - 0.1));
    const handleReset = () => {
        setScale(1);
        setPosition({ x: 0, y: 0 });
    };

    return (
        <div className="flex-1 flex flex-col min-w-0 h-full bg-[#0d1117] overflow-hidden">
            {isMarkdownFile ? (
                <div className="markdown-body max-w-4xl mx-auto w-full p-4 overflow-y-auto h-full" style={{ backgroundColor: '#0d1117', color: '#c9d1d9' }}>
                    {/* YAML Frontmatter Display for SKILL.md */}
                    {activeFile === 'SKILL.md' && yamlContent && (
                        <div className="mb-6 border border-[#30363d] rounded-md overflow-hidden">
                            <div className="bg-[#161b22] px-4 py-2 border-b border-[#30363d]">
                                <span className="text-xs font-mono text-[#8b949e]">YAML Frontmatter</span>
                            </div>
                            <SyntaxHighlighter
                                language="yaml"
                                style={vscDarkPlus}
                                customStyle={{
                                    margin: 0,
                                    borderRadius: 0,
                                    background: '#0d1117'
                                }}
                            >
                                {yamlContent}
                            </SyntaxHighlighter>
                        </div>
                    )}

                    {/* Markdown Content: remarkGfm for tables/task lists, rehypeRaw for GitHub-style HTML (e.g. <div align="center">) */}
                    <ReactMarkdown
                        remarkPlugins={[remarkGfm]}
                        rehypePlugins={[rehypeRaw]}
                        components={{
                            code(props: any) {
                                const { children, className, node, inline, ...rest } = props;
                                const match = /language-(\w+)/.exec(className || '');

                                // Handle Mermaid diagrams
                                if (!inline && match && match[1] === 'mermaid') {
                                    return <MermaidBlock chart={String(children).replace(/\n$/, '')} />;
                                }

                                // Handle code blocks with syntax highlighting
                                if (!inline && match) {
                                    return (
                                        <SyntaxHighlighter
                                            style={vscDarkPlus}
                                            language={match[1]}
                                            PreTag="div"
                                            customStyle={{
                                                margin: '16px 0',
                                                borderRadius: '6px'
                                            }}
                                            {...rest}
                                        >
                                            {String(children).replace(/\n$/, '')}
                                        </SyntaxHighlighter>
                                    );
                                }

                                // Inline code
                                return <code className={className} {...rest}>{children}</code>;
                            }
                        }}
                    >
                        {activeFile === 'SKILL.md' ? mdContent : (fileContents[activeFile] || '')}
                    </ReactMarkdown>
                </div>
            ) : activeFileCategory === 'office' ? (
                <div className="w-full h-full bg-white">
                    <OfficeEditor
                        key={activeFile}
                        fileUrl={fileContents[activeFile]}
                        fileName={activeFile}
                        mode="view"
                    />
                </div>
            ) : activeFileCategory === 'image' ? (
                <div className="flex-1 flex flex-col min-h-0 w-full relative">
                    <div className="px-4 py-2 border-b border-[#30363d] bg-[#161b22] flex justify-between items-center text-xs text-[#8b949e] flex-shrink-0 z-10">
                        <span className="font-mono">{activeFile}</span>
                        <div className="flex items-center gap-2">
                            <button
                                onClick={handleZoomIn}
                                className="px-2 py-1 bg-[#0d1117] border border-[#30363d] rounded hover:bg-[#161b22] flex items-center justify-center"
                                title="Zoom In"
                            >
                                <Plus className="w-4 h-4 text-[#8b949e]" />
                            </button>
                            <button
                                onClick={handleZoomOut}
                                className="px-2 py-1 bg-[#0d1117] border border-[#30363d] rounded hover:bg-[#161b22] flex items-center justify-center"
                                title="Zoom Out"
                            >
                                <Minus className="w-4 h-4 text-[#8b949e]" />
                            </button>
                            <button
                                onClick={handleReset}
                                className="px-2 py-1 bg-[#0d1117] border border-[#30363d] rounded hover:bg-[#161b22] flex items-center justify-center"
                                title="Reset"
                            >
                                <RotateCcw className="w-3 h-3 text-[#8b949e]" />
                            </button>
                            <a
                                href={fileContents[activeFile]}
                                download={activeFile}
                                className="px-2 py-1 bg-primary text-white rounded hover:bg-primary/90 flex items-center gap-1"
                            >
                                <Download className="w-3 h-3" />
                            </a>
                            <span className="px-2 py-0.5 bg-[#0d1117] border border-[#30363d] rounded text-[10px] uppercase tracking-wide">Image</span>
                        </div>
                    </div>

                    <div
                        ref={containerRef}
                        className="flex-1 w-full h-full min-h-0 bg-[#161b22] overflow-hidden flex items-center justify-center cursor-move select-none"
                        onMouseDown={handleMouseDown}
                        onMouseMove={handleMouseMove}
                        onMouseUp={handleMouseUp}
                        onMouseLeave={handleMouseUp}
                        onDoubleClick={handleReset}
                    >
                        <img
                            src={fileContents[activeFile]}
                            alt={activeFile}
                            className="max-w-none transition-transform duration-75 ease-out"
                            style={{
                                transform: `translate(${position.x}px, ${position.y}px) scale(${scale})`,
                                maxHeight: '90%',
                                maxWidth: '90%',
                                objectFit: 'contain'
                            }}
                            draggable={false}
                        />
                    </div>
                </div>
            ) : activeFileCategory === 'video_audio' ? (
                <div className="flex-1 flex flex-col min-h-0 w-full relative">
                    <div className="px-4 py-2 border-b border-[#30363d] bg-[#161b22] flex justify-between items-center text-xs text-[#8b949e] flex-shrink-0 z-10">
                        <span className="font-mono">{activeFile}</span>
                        <div className="flex items-center gap-2">
                            <a
                                href={fileContents[activeFile]}
                                download={activeFile}
                                className="px-2 py-1 bg-primary text-white rounded hover:bg-primary/90 flex items-center gap-1"
                            >
                                <Download className="w-3 h-3" />
                            </a>
                            <span className="px-2 py-0.5 bg-[#0d1117] border border-[#30363d] rounded text-[10px] uppercase tracking-wide">
                                {activeFile.match(/\.(mp4|webm|mov)$/i) ? 'Video' : 'Audio'}
                            </span>
                        </div>
                    </div>

                    <div className="flex-1 w-full h-full min-h-0 bg-[#0d1117] overflow-hidden flex items-center justify-center p-4">
                        {activeFile.match(/\.(mp4|webm|mov)$/i) ? (
                            <video
                                src={fileContents[activeFile]}
                                controls
                                className="max-w-full max-h-full rounded shadow-lg outline-none"
                                style={{ objectFit: 'contain' }}
                            >
                                Your browser does not support video playback.
                            </video>
                        ) : (
                            <div className="flex flex-col items-center justify-center gap-8 w-full max-w-lg p-12">
                                <div className="p-6 rounded-full bg-white/5">
                                    <Music className="w-16 h-16 text-white/20" />
                                </div>
                                <div className="w-full">
                                    <audio
                                        src={fileContents[activeFile]}
                                        controls
                                        className="w-full shadow-lg rounded-full"
                                        style={{ filter: 'invert(1) hue-rotate(180deg)' }}
                                    >
                                        Your browser does not support audio playback.
                                    </audio>
                                </div>
                                <div className="text-sm text-[#8b949e] font-mono opacity-60">{activeFile}</div>
                            </div>
                        )}
                    </div>
                </div>
            ) : activeFileCategory === 'csv' ? (
                <div className="flex-1 flex flex-col min-h-0 w-full relative">
                    <div className="px-4 py-2 border-b border-[#30363d] bg-[#161b22] flex justify-between items-center text-xs text-[#8b949e] flex-shrink-0 z-10">
                        <span className="font-mono">{activeFile}</span>
                        <div className="flex items-center gap-2">
                            <button
                                onClick={() => {
                                    const blob = new Blob([fileContents[activeFile]], { type: 'text/csv;charset=utf-8;' });
                                    const url = URL.createObjectURL(blob);
                                    const link = document.createElement('a');
                                    link.href = url;
                                    link.download = activeFile;
                                    document.body.appendChild(link);
                                    link.click();
                                    document.body.removeChild(link);
                                    URL.revokeObjectURL(url);
                                }}
                                className="px-2 py-1 bg-primary text-white rounded hover:bg-primary/90 flex items-center gap-1"
                                title="Download CSV"
                            >
                                <Download className="w-3 h-3" />
                            </button>
                            <span className="px-2 py-0.5 bg-[#0d1117] border border-[#30363d] rounded text-[10px] uppercase tracking-wide">
                                Read Only
                            </span>
                        </div>
                    </div>
                    <div className="flex-1 w-full h-full min-h-0 bg-[#0d1117] overflow-hidden relative">
                        <CsvEditor key={activeFile} content={fileContents[activeFile]} readOnly={true} />
                    </div>
                </div>
            ) : activeFileCategory === 'binary' ? (
                <div className="bg-surface rounded-lg p-6 border border-border m-8">
                    <div className="text-xs text-text-muted mb-3 font-mono uppercase">Preview not available</div>
                    <p className="text-sm text-text-muted">
                        Binary files cannot be previewed.
                        <br />
                        Current file: <span className="text-primary font-mono">{activeFile}</span>
                    </p>
                </div>
            ) : (
                // Fallback to Code Read-Only Preview
                <div className="w-full h-full flex flex-col">
                    <div className="px-4 py-2 border-b border-[#30363d] bg-[#161b22] flex justify-between items-center text-xs text-[#8b949e]">
                        <span className="font-mono">{activeFile}</span>
                        <span className="px-2 py-0.5 bg-[#0d1117] border border-[#30363d] rounded text-[10px] uppercase tracking-wide">Read Only</span>
                    </div>
                    <Editor
                        height="100%"
                        defaultLanguage={activeFileLanguage}
                        language={activeFileLanguage}
                        theme="vs-dark"
                        value={fileContents[activeFile] ?? ''}
                        options={{
                            readOnly: true,
                            minimap: { enabled: false },
                            fontSize: 13,
                            fontFamily: 'JetBrains Mono',
                            padding: { top: 16 },
                            scrollBeyondLastLine: false,
                            domReadOnly: true,
                            renderValidationDecorations: 'off'
                        }}
                    />
                </div>
            )}
        </div >
    );
};
