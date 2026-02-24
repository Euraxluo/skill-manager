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
        label: 'templates.lifecycleLabel',
        description: 'templates.lifecycleDesc',
        path: 'references/skill-lifecycle.md',
        icon: Layers,
        content: `# Skill Lifecycle Blueprint
...` // content remains hardcoded as it's a file template
    },
    {
        key: 'quality',
        label: 'templates.qualityLabel',
        description: 'templates.qualityDesc',
        path: 'references/quality-checklist.md',
        icon: ClipboardCheck,
        content: `# Skill Quality Checklist
...`
    },
    {
        key: 'validator',
        label: 'templates.validatorLabel',
        description: 'templates.validatorDesc',
        path: 'scripts/validate_skill.py',
        icon: Gauge,
        content: `#!/usr/bin/env python3
...`
    }
];

export type LifecycleStep = {
    title: string;
    detail: string;
};

export const LIFECYCLE_STEPS: LifecycleStep[] = [
    {
        title: 'lifecycle.step1Title',
        detail: 'lifecycle.step1Detail'
    },
    {
        title: 'lifecycle.step2Title',
        detail: 'lifecycle.step2Detail'
    },
    {
        title: 'lifecycle.step3Title',
        detail: 'lifecycle.step3Detail'
    },
    {
        title: 'lifecycle.step4Title',
        detail: 'lifecycle.step4Detail'
    },
    {
        title: 'lifecycle.step5Title',
        detail: 'lifecycle.step5Detail'
    },
    {
        title: 'lifecycle.step6Title',
        detail: 'lifecycle.step6Detail'
    }
];
