import { useState, useRef, useEffect } from 'react';
import { loader } from '@monaco-editor/react';
import { SkillFile, SkillDefinition, FileCategory } from '../types';
import { YamlHelper } from '../lib/yamlHelper';
import { TemplatePreset } from '../constants/editor';
import { api } from '../lib/api';

type ConfirmIntent = 'primary' | 'danger';

interface PendingConfirmation {
    title: string;
    message: string;
    confirmLabel: string;
    cancelLabel: string;
    intent: ConfirmIntent;
    onConfirm: () => void;
}

export const getMimeType = (extension: string): string => {
    const map: Record<string, string> = {
        // Video
        mp4: 'video/mp4',
        webm: 'video/webm',
        ogg: 'video/ogg',
        mov: 'video/quicktime',
        avi: 'video/x-msvideo',
        wmv: 'video/x-ms-wmv',
        mkv: 'video/x-matroska',
        flv: 'video/x-flv',
        // Audio
        mp3: 'audio/mpeg',
        wav: 'audio/wav',
        m4a: 'audio/mp4',
        aac: 'audio/aac',
        flac: 'audio/flac',
        wma: 'audio/x-ms-wma'
    };
    return map[extension.toLowerCase()] || '';
};

const isBinaryContent = (content: string): boolean => {
    // Check first 8000 characters for null bytes
    const checkLength = Math.min(content.length, 8000);
    for (let i = 0; i < checkLength; i++) {
        if (content.charCodeAt(i) === 0) {
            return true;
        }
    }
    return false;
};

const detectLanguageForPath = (path: string, monacoLanguages?: any[]): string => {
    const extension = path.split('.').pop()?.toLowerCase() || '';

    if (monacoLanguages) {
        // Dynamic detection from Monaco languages
        const lang = monacoLanguages.find(l => {
            return l.extensions?.some((ext: string) =>
                ext.toLowerCase().replace(/^\./, '') === extension
            );
        });
        if (lang) return lang.id;
    }

    // Fallback common mappings if Monaco isn't ready
    const map: Record<string, string> = {
        md: 'markdown',
        markdown: 'markdown',
        ts: 'typescript',
        tsx: 'typescript',
        js: 'javascript',
        jsx: 'javascript',
        json: 'json',
        py: 'python',
        html: 'html',
        css: 'css'
    };
    return map[extension] || 'plaintext';
};



export const detectFileCategory = (path: string, content?: string): FileCategory => {
    const extension = path.split('.').pop()?.toLowerCase() || '';

    // 1. Markdown
    if (extension === 'md' || extension === 'markdown') return 'markdown';

    // 2. Office Documents
    const officeExtensions = ['docx', 'doc', 'xlsx', 'xls', 'pptx', 'ppt', 'pdf'];
    if (officeExtensions.includes(extension)) return 'office';

    // 3. Images
    const imageExtensions = ['png', 'jpg', 'jpeg', 'gif', 'svg', 'webp', 'bmp', 'ico'];
    if (imageExtensions.includes(extension)) return 'image';

    // 4. Video/Audio - Dynamic Browser Support Check
    const mimeType = getMimeType(extension);
    if (mimeType && (mimeType.startsWith('video/') || mimeType.startsWith('audio/'))) {
        if (typeof document !== 'undefined') {
            const video = document.createElement('video');
            const canPlay = video.canPlayType(mimeType);
            console.log(`[MediaSupport] Checking ${extension} (${mimeType}): '${canPlay}'`);
            if (canPlay === 'maybe' || canPlay === 'probably') {
                return 'video_audio';
            }
        } else {
            // Server-side fallback: accept common web formats
            if (['mp4', 'webm', 'mp3', 'wav', 'ogg'].includes(extension)) {
                return 'video_audio';
            }
        }
    }

    // 5. CSV
    if (extension === 'csv') return 'csv';

    // 6. Binary (Explicit Extensions)
    const binaryExtensions = ['zip', 'tar', 'gz', 'rar', '7z', 'exe', 'dll', 'bin', 'iso', 'dmg'];
    if (binaryExtensions.includes(extension)) return 'binary';

    // 7. Content-based Binary Detection (Probe)
    if (content && isBinaryContent(content)) {
        return 'binary';
    }

    // Capture unsupported media files as binary if they haven't been caught yet
    if (mimeType && (mimeType.startsWith('video/') || mimeType.startsWith('audio/'))) {
        return 'binary';
    }

    // 8. Fallback to Code/Text (Monaco will handle specific language or default to plaintext)
    return 'plaintext';
};

const detectFileType = (path: string): SkillFile['type'] => {
    if (path === 'SKILL.md') return 'skill';
    if (path.startsWith('scripts/')) return 'script';
    if (path.startsWith('references/') || path.startsWith('reference/') || path.startsWith('resources/') || path.startsWith('assets/')) {
        return 'resource';
    }
    return 'other';
};

export const useFileManagement = (
    skill: SkillDefinition | null,
    skillId: string | undefined,
    namespace: string,
    fileReadVersion: string | undefined,
    setYamlContent: (content: string) => void,
    setMdContent: (content: string) => void
) => {
    const [files, setFiles] = useState<SkillFile[]>([]);
    const [activeFile, setActiveFile] = useState<string>('SKILL.md');
    const [openFiles, setOpenFiles] = useState<string[]>(['SKILL.md']);
    const [fileContents, setFileContents] = useState<Record<string, string>>({});
    const [showNewFileForm, setShowNewFileForm] = useState(false);
    const [newFilePath, setNewFilePath] = useState('references/workflow.md');
    const newFileInputRef = useRef<HTMLInputElement | null>(null);
    const [monacoLanguages, setMonacoLanguages] = useState<any[]>([]);
    const [pendingConfirmation, setPendingConfirmation] = useState<PendingConfirmation | null>(null);

    const requestConfirmation = (payload: PendingConfirmation) => {
        setPendingConfirmation(payload);
    };

    const cancelPendingConfirmation = () => {
        setPendingConfirmation(null);
    };

    const confirmPendingAction = () => {
        const action = pendingConfirmation?.onConfirm;
        setPendingConfirmation(null);
        action?.();
    };

    // Initialize Monaco languages
    useEffect(() => {
        // Configure Monaco to use unpkg to avoid source map 404s on jsdelivr
        loader.config({ paths: { vs: 'https://unpkg.com/monaco-editor@0.55.1/min/vs' } });

        loader.init().then(monaco => {
            setMonacoLanguages(monaco.languages.getLanguages());
        });
    }, []);

    // Initialize files from skill
    useEffect(() => {
        if (!skill) return;

        const skillFiles = (skill.files && skill.files.length > 0)
            ? skill.files
            : [{
                path: 'SKILL.md',
                content: YamlHelper.combineFrontmatter(skill.metadata || '', skill.instruction || ''),
                type: 'skill' as const,
                language: 'markdown'
            }];

        setFiles(skillFiles);

        // Initialize file contents
        const contents: Record<string, string> = {};
        skillFiles.forEach(f => {
            if (f.path !== 'SKILL.md' && typeof f.content === 'string') {
                contents[f.path] = f.content;
            }
        });
        setFileContents(contents);
    }, [skill]);

    // Lazy load file content from backend when user opens a file.
    useEffect(() => {
        if (!skillId || !activeFile || activeFile === 'SKILL.md') return;
        if (fileContents[activeFile] !== undefined) return;

        let cancelled = false;
        (async () => {
            try {
                const content = await api.getSkillFileContent(skillId, activeFile, namespace, fileReadVersion);
                if (!cancelled) {
                    setFileContents((prev) => {
                        if (prev[activeFile] !== undefined) return prev;
                        return { ...prev, [activeFile]: content };
                    });
                }
            } catch (e) {
                console.error(`Failed to load file content for ${activeFile}`, e);
                if (!cancelled) {
                    setFileContents((prev) => {
                        if (prev[activeFile] !== undefined) return prev;
                        return { ...prev, [activeFile]: '' };
                    });
                }
            }
        })();

        return () => {
            cancelled = true;
        };
    }, [activeFile, fileContents, skillId, namespace, fileReadVersion]);

    // Register or update a file
    const registerFile = (file: SkillFile) => {
        setFiles((prev) => {
            const idx = prev.findIndex(f => f.path === file.path);
            if (idx >= 0) {
                const clone = [...prev];
                clone[idx] = { ...clone[idx], ...file };
                return clone;
            }
            return [...prev, file];
        });

        if (file.path !== 'SKILL.md') {
            setFileContents((prev) => ({ ...prev, [file.path]: file.content ?? '' }));
        } else {
            const { yaml, markdown } = YamlHelper.extractFrontmatter(file.content ?? '');
            setYamlContent(yaml);
            setMdContent(markdown);
        }

        setActiveFile(file.path);
        setOpenFiles((prev) => (prev.includes(file.path) ? prev : [...prev, file.path]));
    };

    // Select a file
    const handleFileSelect = (path: string) => {
        setActiveFile(path);
        setOpenFiles((prev) => (prev.includes(path) ? prev : [...prev, path]));
    };

    // Delete a file
    const deleteFile = (path: string) => {
        setFiles((prev) => prev.filter(f => f.path !== path));
        setFileContents((prev) => {
            const { [path]: _, ...rest } = prev;
            return rest;
        });
        if (activeFile === path) {
            setActiveFile('SKILL.md');
        }
    };

    const handleFileDelete = (path: string) => {
        if (path === 'SKILL.md') return;
        requestConfirmation({
            title: 'Delete File',
            message: `Delete ${path}? This cannot be undone.`,
            confirmLabel: 'Delete',
            cancelLabel: 'Cancel',
            intent: 'danger',
            onConfirm: () => deleteFile(path)
        });
    };

    // Create a new file
    const handleCreateCustomFile = () => {
        if (!newFilePath.trim()) return;
        const newFile: SkillFile = {
            path: newFilePath,
            content: '',
            type: detectFileType(newFilePath),
            language: detectLanguageForPath(newFilePath, monacoLanguages)
        };
        setFiles(prev => [...prev, newFile]);
        setFileContents(prev => ({ ...prev, [newFilePath]: '' }));
        setActiveFile(newFilePath);
        setNewFilePath('');
        setShowNewFileForm(false);
    };

    // Upload a file
    const handleFileUpload = (event: React.ChangeEvent<HTMLInputElement>) => {
        const file = event.target.files?.[0];
        if (!file) return;

        // Text-like files: read as text for potential content-based detection
        const shouldReadAsText = file.type.startsWith('text/') ||
            file.name.endsWith('.md') ||
            file.name.endsWith('.json') ||
            file.name.endsWith('.yaml') ||
            file.name.endsWith('.yml') ||
            file.name.endsWith('.txt');

        if (!shouldReadAsText) {
            // Non-text files: create Blob URL and detect category by extension
            const blobUrl = URL.createObjectURL(file);
            const category = detectFileCategory(file.name); // Don't pass content for non-text
            const newFile: SkillFile = {
                path: `resources/${file.name}`,
                content: blobUrl,
                type: 'resource' as const,
                language: detectLanguageForPath(file.name, monacoLanguages),
                category: category  // Will be 'image', 'video_audio', 'office', etc.
            };
            setFiles(prev => [...prev, newFile]);
            setFileContents(prev => ({ ...prev, [newFile.path]: blobUrl }));
            setActiveFile(newFile.path);
        } else {
            // Text files: read content for binary detection
            const reader = new FileReader();
            reader.onload = (e) => {
                const content = e.target?.result as string;
                // Check if content appears binary even if extension was text-like
                const category = detectFileCategory(file.name, content);

                // If detected as binary by content probe, treat as binary resource
                if (category === 'binary') {
                    const blobUrl = URL.createObjectURL(file);
                    const newFile: SkillFile = {
                        path: `resources/${file.name}`,
                        content: blobUrl,
                        type: 'resource' as const,
                        language: detectLanguageForPath(file.name, monacoLanguages),
                        category: 'binary'
                    };
                    setFiles(prev => [...prev, newFile]);
                    setFileContents(prev => ({ ...prev, [newFile.path]: blobUrl }));
                    setActiveFile(newFile.path);
                    return;
                }

                const newFile: SkillFile = {
                    path: `resources/${file.name}`,
                    content: content,
                    type: 'resource' as const,
                    language: detectLanguageForPath(file.name, monacoLanguages)
                };
                setFiles(prev => [...prev, newFile]);
                setFileContents(prev => ({ ...prev, [newFile.path]: content }));
                setActiveFile(newFile.path);
            };
            reader.readAsText(file);
        }
    };

    // Open file creator
    const openFileCreator = () => {
        setShowNewFileForm(true);
        setTimeout(() => newFileInputRef.current?.focus(), 50);
    };

    // Install template
    const handleTemplateInstall = (template: TemplatePreset) => {
        const installTemplate = () => registerFile({
            path: template.path,
            content: template.content,
            type: detectFileType(template.path),
            language: detectLanguageForPath(template.path, monacoLanguages)
        });

        if (files.some(f => f.path === template.path)) {
            requestConfirmation({
                title: 'Overwrite File',
                message: `${template.path} already exists. Overwrite?`,
                confirmLabel: 'Overwrite',
                cancelLabel: 'Cancel',
                intent: 'primary',
                onConfirm: installTemplate
            });
            return;
        }

        installTemplate();
    };

    // Update file content
    const handleGenericFileChange = (value?: string) => {
        if (!activeFile || activeFile === 'SKILL.md') return;
        setFileContents((prev) => ({ ...prev, [activeFile]: value || '' }));
    };

    return {
        files,
        activeFile,
        openFiles,
        fileContents,
        showNewFileForm,
        newFilePath,
        pendingConfirmation,
        newFileInputRef,
        setFiles,
        setNewFilePath,
        setShowNewFileForm,
        setFileContents,
        registerFile,
        handleFileSelect,
        handleFileDelete,
        handleCreateCustomFile,
        handleFileUpload,
        openFileCreator,
        handleTemplateInstall,
        handleGenericFileChange,
        confirmPendingAction,
        cancelPendingConfirmation,
        detectLanguageForPath: (path: string) => detectLanguageForPath(path, monacoLanguages),
        detectFileCategory
    };
};
