import { Layers, ClipboardCheck, Gauge } from 'lucide-react';

export type TemplatePreset = {
    key: string;
    label: string;
    description: string;
    path: string;
    content: string;
    icon: React.ComponentType<{ className?: string }>;
};

export const TEMPLATE_PRESETS: TemplatePreset[] = [
    {
        key: 'lifecycle',
        label: 'Lifecycle blueprint',
        description: 'Document the six-step creation loop inside references/',
        path: 'references/skill-lifecycle.md',
        icon: Layers,
        content: `# Skill Lifecycle Blueprint

Reference this file before editing SKILL.md to stay aligned with the latest six-step skill playbook.

## 1. Understand the ask
- Capture at least two verbatim example prompts from users.
- Note required inputs, desired outputs, and edge cases.

## 2. Plan reusable components
- Identify which scripts, references, or assets Codex will need repeatedly.
- Prefer scripts for deterministic code, references for deep docs, assets for templates.

## 3. Initialize the skeleton
- Use scripts/init_skill.py or copy an existing skill skeleton.
- Ensure SKILL.md, agents/openai.yaml, optional scripts/references directories exist.

## 4. Edit SKILL.md
- Keep the body under 500 lines via progressive disclosure.
- Link to references/ files for variants instead of inlining huge sections.

## 5. Validate
- Run scripts/quick_validate.py or the validator script before publishing.
- Confirm name/description/when_to_use fields are populated and tags are accurate.

## 6. Iterate
- After real usage, capture pain points and feed them back into SKILL.md or resources.
- Document changes inside references/changelog.md if needed.`
    },
    {
        key: 'quality',
        label: 'Quality checklist',
        description: 'Share the review rubric with future agents',
        path: 'references/quality-checklist.md',
        icon: ClipboardCheck,
        content: `# Skill Quality Checklist

Use this rubric before shipping updates.

## Metadata
- [ ] name describes the action in ≤5 words.
- [ ] description includes triggering contexts (what, when).
- [ ] when_to_use explains routing logic in <= 200 characters.
- [ ] allowed_tools enumerates every MCP tool needed by the workflow.

## Progressive disclosure
- [ ] SKILL.md < 500 lines and links to detailed references instead of inlining.
- [ ] references/ contains per-variant docs (frameworks, providers, roles).
- [ ] scripts/ hosts deterministic code that would otherwise be retyped.

## Release hygiene
- [ ] version bumped with semantic meaning.
- [ ] history entry describes behavioral change.
- [ ] quick_validate.py passes without warnings.

## Iteration
- [ ] feedback from last run is captured in TODO or references/notes.md.
- [ ] open questions are logged for the next iteration cycle.`
    },
    {
        key: 'validator',
        label: 'Validator script',
        description: 'Add a lightweight quick_validate helper under scripts/',
        path: 'scripts/validate_skill.py',
        icon: Gauge,
        content: `#!/usr/bin/env python3
\"\"\"Lightweight skill validator inspired by scripts/quick_validate.py.\"\"\"
import sys
from pathlib import Path
import yaml

REQUIRED_FIELDS = [\"name\", \"description\", \"when_to_use\", \"allowed_tools\"]

def main():
    root = Path(__file__).resolve().parents[1]
    skill_file = root / \"SKILL.md\"
    if not skill_file.exists():
        print(\"SKILL.md missing\", file=sys.stderr)
        return 1

    text = skill_file.read_text(encoding='utf-8')
    if not text.startswith('---'):
        print(\"Frontmatter missing\", file=sys.stderr)
        return 1

    _, frontmatter, _ = text.split('---', 2)
    data = yaml.safe_load(frontmatter)

    missing = [field for field in REQUIRED_FIELDS if not data.get(field)]
    if missing:
        print(f\"Missing fields: {', '.join(missing)}\", file=sys.stderr)
        return 1

    if len(text.splitlines()) > 500:
        print(\"Warning: SKILL.md longer than 500 lines\", file=sys.stderr)

    print(\"Skill looks good ✅\")
    return 0

if __name__ == '__main__':
    raise SystemExit(main())`
    }
];

export type LifecycleStep = {
    title: string;
    detail: string;
};

export const LIFECYCLE_STEPS: LifecycleStep[] = [
    {
        title: '1. Understand the ask',
        detail: 'Collect concrete user prompts and requirements before touching SKILL.md.'
    },
    {
        title: '2. Plan reusable pieces',
        detail: 'List which scripts, references, and assets the workflow will need repeatedly.'
    },
    {
        title: '3. Initialize structure',
        detail: 'Use init_skill.py or existing folders to ensure required files exist.'
    },
    {
        title: '4. Author instructions',
        detail: 'Keep SKILL.md lean and delegate heavy docs to references/ for progressive disclosure.'
    },
    {
        title: '5. Validate & QA',
        detail: 'Run quick_validate.py plus any custom tests before sharing the skill.'
    },
    {
        title: '6. Iterate from usage',
        detail: 'Capture real-world feedback and feed it back into SKILL.md and resources.'
    }
];
