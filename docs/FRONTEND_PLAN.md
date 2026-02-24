# Skill Manager Skill Platform - Frontend Architecture Plan

## 1. Executive Summary
The Frontend acts as the control plane for the Skill Manager ecosystem. It is designed to be **stateless, highly responsive, and developer-centric**.

**Core Philosophy:**
- **OSS-Native**: Supports the backend's "Serverless Database" architecture (S3-based).
- **Functionality-First**: Focuses on robust editing, validation, and management capabilities.
- **Aggressive Caching**: Leverages TanStack Query and HTTP caching to minimize S3 latency.

## 2. Technology Stack

| Component | Choice | Rationale |
| :--- | :--- | :--- |
| **Framework** | **React 18+ (TypeScript)** | Strong typing, ecosystem maturity (Vite build). |
| **State Manager** | **Zustand** | Lightweight global state (e.g., Editor sessions). |
| **Server State** | **TanStack Query (v5)** | Essential for S3 caching, background invalidation, and optimistic updates. |
| **UI System** | **Radix UI** + **Tailwind CSS** | Headless accessible primitives + Utility-first styling. |
| **Editor** | **Monaco Editor** | Best-in-class code editing (VSCode core). |
| **Diff Tool** | **Monaco Diff Editor** | Built-in high-fidelity text comparison. |
| **Validation** | **Zod** | Runtime schema validation for SkillDefinition. |
| **Routing** | **React Router v6** | Standard SPA routing. |
| **Markdown** | **react-markdown** + **remark-gfm** | Standard Markdown rendering. |
| **Diagrams** | **beautiful-mermaid** | Specific requirement for rendering Mermaid diagrams. |

## 3. Directory Structure

```text
src/
├── components/
│   ├── common/             # Shared Utilities
│   ├── skill/
│   │   ├── editor/         # [Core] Editor Mechanics
│   │   │   ├── SkillEditor.tsx        # Main Container (Draft logic here)
│   │   │   ├── MarkdownEditor.tsx     # Code Editing Logic
│   │   │   ├── YAMLForm.tsx           # Metadata Editing Logic
│   │   │   ├── SchemaValidator.tsx    # Validation Logic
│   │   │   └── ToolSelector.tsx       # Nested MCP Tool Selection
│   │   ├── list/           # [Discovery] Search & Browsing
│   │   │   ├── SkillList.tsx
│   │   │   ├── SearchInput.tsx        # Semantic Search
│   │   │   └── FilterControls.tsx     # Tools & Keyword Filters
│   │   ├── viewer/         # [Read-Only] 
│   │   │   ├── SkillRenderer.tsx      # Markdown + YAML + Mermaid
│   │   │   ├── MermaidBlock.tsx       # beautiful-mermaid integration
│   │   │   └── VersionHistory.tsx
│   │   └── version/        # [Diff]
│   │       └── DiffViewer.tsx
├── hooks/
│   ├── api/                # TanStack Query Hooks
│   ├── useSkillEditor.ts   # Zustand: Editor state & Draft sync
│   └── useTools.ts         # Hook to fetch/mock tool registry
├── lib/
│   ├── api.ts              # Axios instance
│   └── utils.ts            # Class merging, formatters
├── services/               # Backend API services
├── types/                  # Shared TypeScript Interfaces
└── pages/                  # Route Views
```

## 4. Feature Requirements

### 4.1 Skill List & Discovery (Home) - **[P0]**

The primary entry point. A functional list without "vanity metrics" (likes/views).

*   **Search Engine**:
    *   **Semantic Search**: via `POST /skills/query`.
    *   **Result Display**: Render query results clearly.
*   **Filtering Logic**:
    *   **Tool Usage**: Filter by used MCP Tools (Nested structure support).
    *   **"When To Use" Keywords**: Tokenized keyword filter. Users can select multiple keywords to narrow down results.
*   **Skill Listing**:
    *   **Virtualization**: Efficient rendering for large lists.
    *   **Card Content**: Name, Description (truncated), Version, Tags.
    *   **No Vanity Metrics**: Explicitly excluding "Trending", "Hot", "Installs".

### 4.2 Skill Editor (The "IDE") - **[P0]**

*   **Draft Logic (Implicit)**:
    *   There is **NO** separate "My Drafts" page.
    *   When entering Edit Mode (`/skills/{id}/edit`):
        1.  Check if a Draft exists via `GET /skills/{id}/draft`.
        2.  **If Draft exists**: Auto-load the Draft content.
        3.  **If No Draft**: Load the `Latest` version content.
    *   **Save**: `PUT /skills/{id}/draft` (Auto-save or Manual).
*   **Monaco Integration**:
    *   Syntax highlighting for Markdown.
    *   **YAML Frontmatter**: Special highlighting/folding for the metadata block.
*   **Tool Selector (Mocked)**:
    *   Interface to register/select tools.
    *   **Data Structure**: Nested Schema (MCP Server -> Tools).
    *   **Mocking**: Use a static JSON or mock API endpoint initially, to be replaced by real backend integration later.
*   **Metadata Management**:
    *   **Bi-directional Sync**: UI Form <-> YAML Frontmatter.

### 4.3 Viewer & Versioning - **[P1]**

*   **Skill Renderer**:
    *   **Markdown**: Standard rendering.
    *   **Mermaid Diagrams**: Must use `beautiful-mermaid` for rendering diagrams within the Markdown.
    *   **YAML Frontmatter**: Rendered as a clean summary table/list at the top.
*   **Version History**:
    *   Fetch history via `GET /skills/{id}/history`.
    *   Simple list: Version, Timestamp, Author, Message.
*   **Diff Viewer**:
    *   **Monaco Diff Editor**:
        *   Compare `Draft` vs `Latest`.
        *   Compare `Version A` vs `Version B`.

## 5. Data & API Layer

### 5.1 Data Models

```typescript
// Core Definition
export interface SkillDefinition {
  id: string;
  name: string;
  version: string;
  description: string;
  when_to_use: string;      // Tokenized for filtering
  allowed_tools: string[];  // List of MCP Tool names (e.g., "github.create_issue")
  ttl: number;
  instruction: string;
  tags: string[];
}
```

### 5.2 Tool Registry (Mock)

```typescript
// Nested structure for MCP Tools
export interface MCPRegistry {
  [serverName: string]: {
    tools: {
      name: string;
      description: string;
      inputSchema: any;
    }[];
  };
}
// Mock Endpoint: GET /api/v1/tools/registry
```

## 6. Implementation Stages

### Phase 1: Foundation & Editor (v0.1)
- [ ] Initialize Project (Vite/React/Tailwind).
- [ ] **Editor**: Monaco + YAML Form + `useSkillEditor` (Draft Logic).
- [ ] **Renderer**: Markdown + `beautiful-mermaid`.
- [ ] **Tools**: Mock Registry & Selector.

### Phase 2: Discovery (v0.2)
- [ ] **List**: Virtualized List + Search.
- [ ] **Filters**: Tool Selector & Keyword Filter.
- [ ] Integrate `POST /skills/query`.

### Phase 3: Versioning (v0.3)
- [ ] **History**: Version List.
- [ ] **Diff**: Monaco Diff Editor.
- [ ] **Publish**: Workflow with Validation.

### Phase 4: Polish (v1.0)
- [ ] Global Error Handling.
- [ ] Loading States.
