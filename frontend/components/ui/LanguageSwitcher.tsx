import React from 'react';
import { useTranslation } from 'react-i18next';
import { Globe } from 'lucide-react';

const LANGUAGES = [
    { code: 'zh', label: '中文' },
    { code: 'en', label: 'EN' },
] as const;

export const LanguageSwitcher = () => {
    const { i18n } = useTranslation();
    const currentLang = i18n.language?.startsWith('zh') ? 'zh' : 'en';

    const toggle = () => {
        const next = currentLang === 'zh' ? 'en' : 'zh';
        i18n.changeLanguage(next);
    };

    return (
        <button
            type="button"
            onClick={toggle}
            className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-full border border-border text-xs font-medium text-text-muted hover:text-white hover:border-primary/60 transition-all bg-surface/60 hover:bg-surface"
            title="Switch Language / 切换语言"
        >
            <Globe className="w-3.5 h-3.5" />
            <span>{currentLang === 'zh' ? 'EN' : '中文'}</span>
        </button>
    );
};
