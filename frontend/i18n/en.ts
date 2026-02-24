const en = {
    translation: {
        // ==================== Common ====================
        common: {
            save: 'Save',
            cancel: 'Cancel',
            confirm: 'Confirm',
            delete: 'Delete',
            create: 'Create',
            publish: 'Publish',
            search: 'Search',
            loading: 'Loading...',
            add: 'Add',
            view: 'View',
            switch: 'Switch',
            clear: 'Clear',
            discard: 'Discard',
            close: 'Close',
            noDescription: 'No description',
            me: 'me',
            draft: 'DRAFT',
        },

        // ==================== SkillList ====================
        skillList: {
            title: 'SKILLS INDEX',
            newSkill: 'New Skill',
            searchPlaceholder: 'Search skills via semantic meaning...',
            whenToUse: 'When To Use:',
            skillAndDescription: 'Skill & Description',
            whenToUseCol: 'When To Use',
            toolsUsed: 'Tools Used',
            ver: 'Ver',
            noSkillsFiltered: 'No skills found matching your filters.',
            noSkillsYet: 'No skills in index yet.',
            loadFailed: 'Failed to load',
            loadFailedHint: 'Please ensure the backend is running (e.g. uv run python main.py) and port 8000 is accessible',
            noUsageDescription: 'No usage description',

            // Create modal
            createTitle: 'New Skill',
            createDescription: 'Skill ID is the path identifier. Only letters, numbers, hyphens (-), and underscores (_) are allowed. Cannot be changed after creation.',
            createPlaceholder: 'e.g. my-csv-analyzer',
            validating: 'Validating...',
            idAvailable: 'This ID is available',
            idUnavailable: 'This ID is not available',
            validationFailed: 'Validation request failed',

            // Validation messages
            enterSkillId: 'Please enter a Skill ID',
            invalidChars: 'Skill ID cannot contain / or \\',
            onlyAlphanumeric: 'Skill ID only allows letters, numbers, hyphens (-), and underscores (_)',
            tooLong: 'Skill ID cannot exceed 128 characters',
        },

        // ==================== SkillEditor ====================
        editor: {
            skillNotFound: 'Skill not found',
            publishVersion: 'Publish version',
            versionLabel: 'Version (e.g. v1.0.0)',
            changelogLabel: 'Changelog message',
            changelogPlaceholder: 'Describe this version...',
            publishing: 'Publishing...',
            draftCleared: 'Draft has been published and cleaned up, switched back to latest',
            viewVersionFailed: 'Failed to view this version, please try again later',
            failedToOpenFile: 'Failed to open file in editor',
            versionPlaceholder: 'v1.0.0',

            // EditorCenterToolbar
            code: 'Code',
            preview: 'Preview',
            diff: 'Diff',
            hideLeftPanel: 'Hide left panel (Files)',
            showLeftPanel: 'Show left panel (Files)',
            hideRightPanel: 'Hide right panel (Metadata & Tools)',
            showRightPanel: 'Show right panel (Metadata & Tools)',
            comparingPending: 'Comparing: {{activeFile}} (Current Draft vs Pending AI Change)',
            comparingSaved: 'Comparing: {{activeFile}} (Saved vs Draft)',

            // EditorArea
            lines: 'lines',
            configYaml: 'CONFIGURATION (YAML)',
            instructionMd: 'INSTRUCTION (MARKDOWN)',
            imageCannotEdit: 'Images cannot be edited. Switch to Preview tab to view.',
            mediaCannotEdit: 'Media files cannot be edited. Switch to Preview tab to view.',
            binaryFile: 'Binary file',
            cannotDisplayBinary: 'Cannot display binary content in editor',

            // PreviewArea
            previewNotAvailable: 'Preview not available',
            binaryCannotPreview: 'Binary files cannot be previewed.',
            currentFile: 'Current file',
            readOnly: 'Read Only',
            zoomIn: 'Zoom In',
            zoomOut: 'Zoom Out',
            reset: 'Reset',
            image: 'Image',
            video: 'Video',
            audio: 'Audio',
            loadingCsv: 'Loading CSV...',
            emptyCsv: 'Empty CSV or failed to parse.',

            // File guidance
            referencesGuidance: 'References capture deep docs for variants so SKILL.md stays lean. Link to them instead of pasting long sections.',
            scriptsGuidance: 'Scripts store deterministic workflows or batch logic that would be error-prone to rewrite by hand.',
            assetsGuidance: 'Assets feed final deliverables (templates, slides, icons). Keep binary files lightweight.',
            defaultGuidance: 'Use supporting files for reusable knowledge that should not live directly in SKILL.md.',
        },

        // ==================== LeftPanel ====================
        leftPanel: {
            files: 'FILES',
            history: 'HISTORY',
            blueprintTemplates: 'Blueprint templates',
            newFile: 'New File...',
            uploadFile: 'Upload File...',
            filePath: 'File Path',
            versionHistory: 'Version History',
            latest: 'Latest',
        },

        // ==================== RightPanel ====================
        rightPanel: {
            createSkill: 'Create Skill',
            clearConversation: 'Clear',
            chatHint: 'Briefly describe what you need. AI will auto-generate the full SKILL.md.',
            chatPlaceholder: 'e.g. translate to English, search GitHub and summarize, process CSV to chart',
            sendTitle: 'Send (click button only)',
            aiOutputting: 'AI is generating...',
            toolOutput: 'Tool output',
            seeConsole: '(see console)',
            systemContext: 'System context',
            pendingChanges: 'Pending Changes',
            previewDiffHint: 'Click a file to preview changes in Diff view.',
            applyChanges: 'Apply changes to current Skill',
            quickMetadata: 'Quick Metadata',
            whenToUse: 'When To Use',
            whenToUsePlaceholder: 'Critical for router matching...',
            boundTools: 'Bound Tools',
            findMcpTools: 'Find MCP tools...',
            qualityChecklist: 'Quality Checklist',
            skillAssets: 'Skill Assets',
            references: 'References',
            scripts: 'Scripts',
            assets: 'Assets',
            creationPlaybook: 'Creation Playbook',
            metadataComplete: 'Metadata fields complete',
            whenToUseLength: '"when_to_use" under 200 chars',
            toolsDocumented: 'Allowed tools documented',
            instructionLength: 'Instruction under 500 lines',
            atLeastOneReference: 'At least one reference file',
            reusableScripts: 'Reusable scripts or assets',
            apiKeyMissing: 'VITE_OPENAI_API_KEY is missing. Cannot connect to model from frontend.',
            requestFailed: 'Model request failed: {{status}}',
            modelResponseEmpty: 'Model returned an empty response',
            systemPrompt: 'You are a Skill Generation Assistant.\nGoal: Automatically generate a complete and usable Skill file structure even from very short user descriptions.\n\nBehavioral Requirements:\n1. Do not ask follow-up questions; provide executable results directly.\n2. Prioritize using tools to modify files; do NOT just describe changes verbally.\n3. If the user already has content, you MUST build upon or modify the existing content.\n4. If the user changes functionality and certain scripts (scripts/*) or documents (references/*) are no longer needed, use the delete_file tool to remove them to keep the directory clean.\n5. Keep output concise.\n\nFile Standards:\n- SKILL.md MUST contain YAML frontmatter and markdown body, and cannot be deleted.\n- frontmatter fields allowed only: name, description, when_to_use, allowed_tools.\n- Create or delete references/*.md, scripts/*.py etc. as needed.',
            contextTitle: 'Current Editing Context (you MUST continue from this, do NOT reset existing content):',
            contextGuidance: 'When the user asks "what does this skill do", "current skill", "current content", etc., you must answer ONLY based on the file content provided below, ignoring old content or unapplied changes in the conversation history.',
        },


        // ==================== Templates & Lifecycle ====================
        templates: {
            lifecycleLabel: 'Lifecycle blueprint',
            lifecycleDesc: 'Document the six-step creation loop inside references/',
            qualityLabel: 'Quality checklist',
            qualityDesc: 'Share the review rubric with future agents',
            validatorLabel: 'Validator script',
            validatorDesc: 'Add a lightweight quick_validate helper under scripts/',
            untitledSkill: 'Untitled Skill',
            describeLogic: 'Describe your skill logic here.',
        },

        lifecycle: {
            step1Title: '1. Understand the ask',
            step1Detail: 'Collect concrete user prompts and requirements before touching SKILL.md.',
            step2Title: '2. Plan reusable pieces',
            step2Detail: 'List which scripts, references, and assets the workflow will need repeatedly.',
            step3Title: '3. Initialize structure',
            step3Detail: 'Use init_skill.py or existing folders to ensure required files exist.',
            step4Title: '4. Author instructions',
            step4Detail: 'Keep SKILL.md lean and delegate heavy docs to references/ for progressive disclosure.',
            step5Title: '5. Validate & QA',
            step5Detail: 'Run quick_validate.py plus any custom tests before sharing the skill.',
            step6Title: '6. Iterate from usage',
            step6Detail: 'Capture real-world feedback and feed it back into SKILL.md and resources.',
        },

        // ==================== OfficeUploadPage ====================
        office: {
            editorDemo: 'Office Editor Demo',
            uploadHint: 'Upload a document to view or edit',
            selectFile: 'Select File',
            selected: 'Selected',
            uploadPrompt: 'Please upload a file to start editing',
        },
    },
};

export default en;
