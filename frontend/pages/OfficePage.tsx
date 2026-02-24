import React, { useLayoutEffect, useRef, useEffect, Suspense, memo, useMemo } from "react";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router-dom";
import { useOfficeStore, useResolvedLanguage } from "../store/useOfficeStore";
import { getDocumentType } from "../utils/office/utils";
import io, { MockSocket } from "../utils/office/socket";
import { createXHRProxy } from "../utils/office/xhr";
import { DocEditor } from "../utils/office/types";
import { EditorServer } from "../utils/office/server";

// Ensure this path matches the location of your office JS assets in the public folder
const APP_ROOT = "/v9.3.0.24-1";

export interface OfficeEditorProps {
    /** The file to open. If provided, takes precedence over newDocType. */
    file?: File | null;
    /** The URL of the file to open (e.g. blob URL). */
    fileUrl?: string | null;
    /** The name of the file (required if using fileUrl for extension detection). */
    fileName?: string;
    /** The type of new document to create (e.g. 'docx', 'xlsx'). */
    newDocType?: string | null;
    /** The existing file ID (optional). */
    fileId?: string | null;
    /** View mode: 'edit' or 'view' */
    mode?: "edit" | "view";

    /** Callback when editor is ready */
    onAppReady?: () => void;
}

export const OfficeEditor = memo(function OfficeEditor({
    file,
    fileUrl,
    fileName,
    newDocType,
    fileId,
    mode = "edit",
    onAppReady: onAppReadyProp
}: OfficeEditorProps) {
    console.log("[OfficeEditor] Render: ", { fileName: file?.name || fileName, newDocType, fileId });

    // We instantiate a new server whenever the document identity changes.
    // This ensures no state leaks between files.
    const server = useMemo(() => {
        console.log("[OfficeEditor] Creating NEW server instance");
        return new EditorServer();
    }, [file, fileUrl, newDocType, fileId]);

    // Cleanup logic for server
    useEffect(() => {
        return () => {
            console.log("[OfficeEditor] Cleaning up server instance");
            server.destroy();
        };
    }, [server]);

    const language = useResolvedLanguage();
    const theme = useOfficeStore((state) => state.theme);
    const isDirty = useRef(false);
    const isEdit = mode === "edit";

    useEffect(() => {
        const handleBeforeUnload = (e: BeforeUnloadEvent) => {
            if (isDirty.current) {
                e.preventDefault();
                e.returnValue = "";
            }
        };
        window.addEventListener("beforeunload", handleBeforeUnload);
        return () => {
            window.removeEventListener("beforeunload", handleBeforeUnload);
        };
    }, []);

    useLayoutEffect(() => {
        console.log("[OfficeEditor] Layout effect triggered");
        // Initialize server state based on props
        const initDocument = async () => {
            console.log("[OfficeEditor] initDocument started");
            if (file) {
                console.log("[OfficeEditor] Opening file:", file.name);
                await server.open(file);
            } else if (fileUrl) {
                console.log("[OfficeEditor] Opening file URL:", fileUrl);
                await server.openUrl(fileUrl, { fileName });
            } else if (newDocType) {
                console.log("[OfficeEditor] Opening new doc:", newDocType);
                server.openNew(newDocType);
            } else if (!fileId) {
                // If nothing provided, maybe default to new docx? 
            }

            // After setup, proceed to load editor
            loadEditorLogic();
        };

        const apiUrl = APP_ROOT + "/web-apps/apps/api/documents/api.js";
        let editor: DocEditor | null = null;
        let connectHandler = server.handleConnect.bind(server);
        let disconnectHandler = server.handleDisconnect.bind(server);

        MockSocket.on("connect", connectHandler);
        MockSocket.on("disconnect", disconnectHandler);

        const onAppReady = () => {
            const iframe = document.querySelector<HTMLIFrameElement>(
                'iframe[name="frameEditor"]'
            );
            const win = iframe?.contentWindow as any;
            const doc = iframe?.contentDocument;
            if (!doc || !win) {
                // Retry or just return if not ready
                return;
            }

            const XHR = createXHRProxy(win.XMLHttpRequest);
            const _Worker = win.Worker;

            XHR.use((request: any) => {
                return server.handleRequest(request);
            });
            Object.assign(win, {
                io: io,
                XMLHttpRequest: XHR,
                Worker: function (url: string, options?: WorkerOptions) {
                    const u = new URL(url, location.origin);
                    return new _Worker(
                        u.href.replace(u.origin, location.origin),
                        options
                    );
                },
            });

            const script = doc.createElement("script");
            script.src = apiUrl;
            doc.body.appendChild(script);
        };

        const createEditor = () => {
            if (!(window as any).DocsAPI || !(window as any).DocsAPI.DocEditor) {
                console.warn("DocsAPI not loaded yet");
                return;
            }

            const doc = server.getDocument();
            const user = server.getUser();
            const documentType = getDocumentType(doc.fileType);
            console.log("Creating editor for:", doc, "mode:", mode);

            const placeholder = document.getElementById("placeholder");
            if (placeholder) placeholder.innerHTML = "";

            editor = new (window as any).DocsAPI.DocEditor("placeholder", {
                document: {
                    fileType: doc.fileType,
                    key: doc.key,
                    title: doc.title,
                    url: doc.url,

                    permissions: {
                        edit: isEdit,
                        chat: false,
                        rename: false,
                        protect: false,
                        review: false,
                        download: false,
                        print: false,
                    },
                },
                documentType: documentType,
                editorConfig: {
                    lang: language,
                    mode: mode,
                    user: {
                        ...user,
                    },
                    customization: {
                        comments: isEdit,
                        hideRightMenu: !isEdit,
                        compactHeader: !isEdit,
                        compactToolbar: !isEdit,
                        forcesave: false,
                        help: false,
                        canCoAuthoring: false,
                        uiTheme: theme,
                        features: {
                            spellcheck: {
                                change: false,
                            },
                        },
                        anonymous: {
                            request: false,
                            label: "Guest",
                        },
                        logo: {
                            visible: false,
                        },
                    },
                },
                events: {
                    onAppReady: async (e: unknown) => {
                        console.log("App ready", e);
                        onAppReady();
                        if (onAppReadyProp) onAppReadyProp();
                    },
                    onDocumentReady: (e: unknown) => {
                        console.log("Document ready", e);
                    },
                    onDocumentStateChange: (e: { data: boolean; target: unknown }) => {
                        if (e.data) isDirty.current = true;
                    },
                    onSave: (e: unknown) => {
                        isDirty.current = false;
                    },
                    // ... connect other events if needed
                },
                width: "100%",
                height: "100%",
            });

            Object.assign(window, { editor });
            return editor;
        };

        const loadEditorLogic = async () => {
            if ((window as any).DocsAPI && (window as any).DocsAPI.DocEditor) {
                createEditor();
                return;
            }
            let script = document.querySelector<HTMLScriptElement>(
                `script[src="${apiUrl}"]`
            );
            if (!script) {
                script = document.createElement("script");
                script.src = apiUrl;
                document.head.appendChild(script);
            }

            const onScriptLoad = () => {
                createEditor();
            };

            script.addEventListener('load', onScriptLoad);
            // If script is already loaded but DocsAPI check failed (race condition?), listener might miss it.
            // But we checked (window as any).DocsAPI above.

            // Cleanup for the listener
            return () => {
                script?.removeEventListener('load', onScriptLoad);
            }
        };

        // Kick off
        initDocument();

        return () => {
            MockSocket.off("connect", connectHandler);
            MockSocket.off("disconnect", disconnectHandler);
            if ((editor as any)?.destroyEditor) {
                (editor as any).destroyEditor();
            }
            // Note: we don't destroy server here, we do it in the special useEffect above
        };
    }, [server, file, newDocType, fileId, mode, language, theme]);
    // Added server as dependency to re-run effect if server instance changes

    return (
        <div className="w-full h-full">
            <div id="placeholder" className="w-full h-full"></div>
            {/* Helper iframe for loading */}
            <iframe
                name="frameEditor"
                className="w-0 h-0 hidden"
                src={APP_ROOT + "/web-apps/apps/api/documents/preload.html"}
            ></iframe>
        </div>
    );
});

// Wrapper component to handle routing params
function OfficePageContent() {
    const [searchParams] = useSearchParams();
    const fileId = searchParams.get("fileId");
    const newDoc = searchParams.get("new");
    const modeParam = searchParams.get("mode");
    const isEdit = modeParam === "edit";
    const mode = isEdit ? "edit" : "view";

    return (
        <div className="w-screen h-screen">
            <OfficeEditor
                fileId={fileId}
                newDocType={newDoc}
                mode={mode}
            />
        </div>
    );
}

export function OfficePage() {
    const { t } = useTranslation();
    return (
        <Suspense fallback={<div>{t('common.loading')}</div>}>
            <OfficePageContent />
        </Suspense>
    );
}
