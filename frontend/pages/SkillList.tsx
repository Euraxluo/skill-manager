import React, { useState, useEffect, useMemo, useRef, useCallback } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { api } from '../lib/api';
import { SkillDefinition } from '../types';
import { cn } from '../lib/utils';
import { Search, Plus, Terminal, Filter, X } from 'lucide-react';
import { LanguageSwitcher } from '../components/ui/LanguageSwitcher';

/** 与后端一致的 Skill ID 格式校验，仅前端字符串规则 */
function validateSkillIdFormat(id: string, t: (key: string) => string): { valid: boolean; message: string } {
  const sid = (id || '').trim();
  if (!sid) return { valid: false, message: t('skillList.enterSkillId') };
  if (sid === '.' || sid === '..' || sid.includes('/') || sid.includes('\\')) {
    return { valid: false, message: t('skillList.invalidChars') };
  }
  if (!/^[a-zA-Z0-9_-]+$/.test(sid)) {
    return { valid: false, message: t('skillList.onlyAlphanumeric') };
  }
  if (sid.length > 128) return { valid: false, message: t('skillList.tooLong') };
  return { valid: true, message: '' };
}

type ValidationStatus = 'checking' | 'valid' | 'invalid';
interface ValidationEntry {
  status: ValidationStatus;
  message?: string;
}

export const SkillList = () => {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const namespace = searchParams.get('namespace') || 'local';
  const [namespaces, setNamespaces] = useState<string[]>(['local', 'default']);
  const [query, setQuery] = useState('');
  const [skills, setSkills] = useState<SkillDefinition[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  // Keyword Filtering
  const [selectedKeywords, setSelectedKeywords] = useState<string[]>([]);

  // Derived keywords from loaded skills
  const availableKeywords = useMemo(() => {
    const words = new Set<string>();
    skills.forEach(s => {
      // Simple segmentation by splitting spaces and removing punctuation
      const tokens = (s.when_to_use || '').toLowerCase()
        .replace(/[.,\/#!$%\^&\*;:{}=\-_`~()]/g, "")
        .split(/\s+/)
        .filter(w => w.length > 4 && !['this', 'when', 'with', 'from', 'that', 'about'].includes(w));
      tokens.forEach(t => words.add(t));
    });
    return Array.from(words).slice(0, 10); // Limit to top 10 for demo
  }, [skills]);

  // Debounced Search Effect
  useEffect(() => {
    const fetchSkills = async () => {
      setLoading(true);
      setLoadError(null);
      try {
        const data = query
          ? await api.searchSkills(query, 20, namespace)
          : await api.getSkills(0, 100, namespace);
        setSkills(data);
      } catch (e) {
        console.error("Failed to fetch skills", e);
        setLoadError(e instanceof Error ? e.message : t('skillList.loadFailed'));
        setSkills([]);
      } finally {
        setLoading(false);
      }
    };

    const timer = setTimeout(fetchSkills, 300);
    return () => clearTimeout(timer);
  }, [query, namespace, t]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const nsList = await api.getNamespaces();
        if (!cancelled) {
          setNamespaces(nsList.includes(namespace) ? nsList : [...nsList, namespace]);
        }
      } catch {
        if (!cancelled) {
          setNamespaces((prev) => (prev.includes(namespace) ? prev : [...prev, namespace]));
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [namespace]);

  const filteredSkills = useMemo(() => {
    if (selectedKeywords.length === 0) return skills;
    return skills.filter(skill => {
      const text = (skill.when_to_use || '').toLowerCase();
      return selectedKeywords.some(k => text.includes(k));
    });
  }, [skills, selectedKeywords]);

  const [showCreateModal, setShowCreateModal] = useState(false);
  const [newSkillId, setNewSkillId] = useState('');
  /** id -> 异步校验结果，用于避免卡阈值并始终渲染当前输入对应的结果 */
  const [validationMap, setValidationMap] = useState<Record<string, ValidationEntry>>({});
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const handleCreateNew = useCallback(() => {
    setNewSkillId('');
    setValidationMap({});
    setShowCreateModal(true);
  }, []);

  // 2s 无输入后请求后端校验，结果写入 validationMap
  useEffect(() => {
    if (!showCreateModal) return;
    const id = newSkillId.trim();
    if (!id) return;

    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(async () => {
      debounceRef.current = null;
      setValidationMap((m) => ({ ...m, [id]: { status: 'checking' } }));
      try {
        const res = await api.validateSkillId(id, namespace);
        setValidationMap((m) => ({
          ...m,
          [id]:
            res.valid && res.available
              ? { status: 'valid', message: '' }
              : { status: 'invalid', message: res.message || t('skillList.idUnavailable') },
        }));
      } catch (e) {
        setValidationMap((m) => ({
          ...m,
          [id]: { status: 'invalid', message: e instanceof Error ? e.message : t('skillList.validationFailed') },
        }));
      }
    }, 2000);
    return () => {
      if (debounceRef.current) clearTimeout(debounceRef.current);
    };
  }, [showCreateModal, newSkillId, namespace, t]);

  const handleConfirmCreate = async () => {
    const id = newSkillId.trim();
    const formatCheck = validateSkillIdFormat(id, t);
    if (!formatCheck.valid) {
      setValidationMap((m) => ({ ...m, [id]: { status: 'invalid', message: formatCheck.message } }));
      return;
    }
    try {
      const res = await api.validateSkillId(id, namespace);
      if (!res.valid || !res.available) {
        setValidationMap((m) => ({ ...m, [id]: { status: 'invalid', message: res.message || t('skillList.idUnavailable') } }));
        return;
      }
    } catch (e) {
      setValidationMap((m) => ({
        ...m,
        [id]: { status: 'invalid', message: e instanceof Error ? e.message : t('skillList.validationFailed') },
      }));
      return;
    }
    setShowCreateModal(false);
    setNewSkillId('');
    setValidationMap({});
    navigate(`/skill/${encodeURIComponent(id)}/edit?new=true&namespace=${encodeURIComponent(namespace)}`);
  };

  const toggleKeyword = (k: string) => {
    if (selectedKeywords.includes(k)) {
      setSelectedKeywords(selectedKeywords.filter(x => x !== k));
    } else {
      setSelectedKeywords([...selectedKeywords, k]);
    }
  };

  const formatVersion = (version?: string) => {
    const raw = (version || '').trim();
    if (!raw) return 'v1.0.0';
    if (raw.toLowerCase() === 'draft') return 'Draft';
    return /^v/i.test(raw) ? raw : `v${raw}`;
  };

  const handleNamespaceChange = (nextNamespace: string) => {
    if (nextNamespace === namespace) return;
    const params = new URLSearchParams(searchParams);
    params.set('namespace', nextNamespace);
    setSearchParams(params);
    setQuery('');
    setSelectedKeywords([]);
  };

  return (
    <div className="flex flex-col h-full bg-background text-text">
      {/* Header */}
      <header className="px-4 sm:px-6 md:px-8 py-4 sm:py-6 md:py-8 border-b border-border/40 bg-[#0F1117]">
        <div className="max-w-7xl mx-auto w-full">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between mb-4 sm:mb-6">
            <h1 className="text-xl sm:text-2xl font-mono font-medium text-white tracking-tight">{t('skillList.title')}</h1>
            <div className="flex items-center gap-2 sm:gap-3 flex-shrink-0">
              <LanguageSwitcher />
              <label className="flex items-center gap-2 text-xs font-mono uppercase text-text-muted">
                NS
                <select
                  value={namespace}
                  onChange={(e) => handleNamespaceChange(e.target.value)}
                  className="bg-surface border border-border rounded px-2 py-1.5 text-xs normal-case text-text min-w-0"
                >
                  {namespaces.map((ns) => (
                    <option key={ns} value={ns}>
                      {ns}
                    </option>
                  ))}
                </select>
              </label>
              <button
                onClick={handleCreateNew}
                className="flex items-center gap-2 bg-primary text-white px-3 py-2 sm:px-4 rounded-md text-sm font-medium hover:bg-primary-hover transition-colors shadow-sm whitespace-nowrap"
              >
                <Plus className="w-4 h-4 flex-shrink-0" />
                {t('skillList.newSkill')}
              </button>
            </div>
          </div>

          <div className="flex flex-col gap-4">
            <div className="relative group w-full max-w-2xl min-w-0">
              <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                <Search className="h-5 w-5 text-text-muted group-focus-within:text-primary transition-colors" />
              </div>
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                className="block w-full pl-10 pr-3 py-3 border border-border rounded-lg leading-5 bg-surface text-text placeholder-text-muted focus:outline-none focus:ring-1 focus:ring-primary focus:border-primary sm:text-sm transition-all shadow-sm"
                placeholder={t('skillList.searchPlaceholder')}
              />
            </div>

            {/* Keyword Filter Bar */}
            <div className="flex items-center gap-2 flex-wrap">
              <div className="flex items-center gap-2 text-xs font-mono text-text-muted uppercase mr-2">
                <Filter className="w-3 h-3" />
                {t('skillList.whenToUse')}
              </div>
              {availableKeywords.map(k => (
                <button
                  key={k}
                  onClick={() => toggleKeyword(k)}
                  className={cn(
                    "px-2.5 py-1 rounded-full text-xs font-medium border transition-all",
                    selectedKeywords.includes(k)
                      ? "bg-primary/20 border-primary text-primary"
                      : "bg-surface border-border text-text-muted hover:border-text-muted"
                  )}
                >
                  {k}
                </button>
              ))}
              {selectedKeywords.length > 0 && (
                <button onClick={() => setSelectedKeywords([])} className="ml-2 text-xs text-text-muted hover:text-white flex items-center gap-1">
                  <X className="w-3 h-3" /> {t('common.clear')}
                </button>
              )}
            </div>
          </div>
        </div>
      </header>

      {/* List */}
      <div className="flex-1 overflow-y-auto px-4 sm:px-6 md:px-8 py-4 sm:py-6 min-w-0">
        <div className="max-w-7xl mx-auto w-full min-w-0">
          {loading ? (
            <div className="space-y-4">
              {[1, 2, 3].map(i => (
                <div key={i} className="h-20 bg-surface/50 rounded animate-pulse" />
              ))}
            </div>
          ) : loadError ? (
            <div className="text-center py-12 sm:py-20 text-amber-500 px-2">
              <Terminal className="w-10 h-10 sm:w-12 sm:h-12 mx-auto mb-4 opacity-80" />
              <p className="font-medium text-sm sm:text-base">{t('skillList.loadFailed')}</p>
              <p className="text-xs sm:text-sm text-text-muted mt-2">{loadError}</p>
              <p className="text-xs text-text-muted mt-2">{t('skillList.loadFailedHint')}</p>
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-1">
              {/* Table header: hidden on small, 12-col on md+ */}
              <div className="hidden md:grid grid-cols-12 px-4 py-2 text-xs font-mono text-text-muted uppercase tracking-wider mb-2">
                <div className="col-span-4">{t('skillList.skillAndDescription')}</div>
                <div className="col-span-4">{t('skillList.whenToUseCol')}</div>
                <div className="col-span-3">{t('skillList.toolsUsed')}</div>
                <div className="col-span-1 text-right">{t('skillList.ver')}</div>
              </div>

              {filteredSkills.map((skill) => (
                <div
                  key={skill.id}
                  onClick={() => {
                    const ns = skill.namespace || 'default';
                    navigate(`/skill/${skill.id}/edit?namespace=${encodeURIComponent(ns)}`);
                  }}
                  className="group grid grid-cols-1 md:grid-cols-12 items-start px-3 sm:px-4 py-3 sm:py-4 rounded-lg border border-transparent hover:bg-surface hover:border-border cursor-pointer transition-all gap-3 md:gap-4"
                >
                  <div className="md:col-span-4 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-semibold text-text group-hover:text-primary transition-colors text-sm sm:text-base break-words">{skill.name}</span>
                      {String(skill.version || '').trim().toLowerCase() === 'draft' && (
                        <span className="px-1.5 py-0.5 rounded bg-yellow-500/10 text-yellow-500 text-[10px] font-mono border border-yellow-500/20 flex-shrink-0">{t('common.draft')}</span>
                      )}
                      <span className="md:hidden ml-auto font-mono text-xs text-text-muted bg-surface px-2 py-0.5 rounded">{formatVersion(skill.version)}</span>
                    </div>
                    <div className="text-xs sm:text-sm text-text-muted mt-1 leading-relaxed line-clamp-2">{skill.description || t('common.noDescription')}</div>
                    <div className="mt-2 flex flex-wrap gap-2">
                      {(skill.tags || []).map(t => <span key={t} className="text-xs px-2 py-0.5 bg-white/5 rounded-md text-text-muted">{t}</span>)}
                    </div>
                  </div>

                  <div className="md:col-span-4 min-w-0 order-3 md:order-none">
                    <div className="text-[10px] sm:text-xs text-text-muted leading-relaxed italic bg-black/20 p-2 rounded border border-white/5 line-clamp-2 sm:line-clamp-none">
                      "{skill.when_to_use || t('skillList.noUsageDescription')}"
                    </div>
                  </div>

                  <div className="md:col-span-3 min-w-0 order-2 md:order-none">
                    <div className="flex flex-wrap gap-1">
                      {(skill.allowed_tools || []).map(tool => (
                        <span key={tool} className="px-2 py-1 rounded bg-blue-500/10 text-blue-400 text-[10px] sm:text-xs border border-blue-500/20 font-mono">
                          {tool}
                        </span>
                      ))}
                    </div>
                  </div>

                  <div className="hidden md:block md:col-span-1 text-right font-mono text-sm text-text-muted">
                    <span className="bg-surface px-2 py-1 rounded">{formatVersion(skill.version)}</span>
                  </div>
                </div>
              ))}

              {filteredSkills.length === 0 && (
                <div className="text-center py-12 sm:py-20 text-text-muted px-2">
                  <Terminal className="w-10 h-10 sm:w-12 sm:h-12 mx-auto mb-4 opacity-20" />
                  <p className="text-sm sm:text-base">{selectedKeywords.length > 0 ? t('skillList.noSkillsFiltered') : t('skillList.noSkillsYet')}</p>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* New Skill: enter skill id + validate */}
      {showCreateModal && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 sm:p-6"
          onClick={() => setShowCreateModal(false)}
        >
          <div
            className="bg-[#0F1117] border border-border rounded-lg p-4 sm:p-6 w-full max-w-md shadow-xl max-h-[90vh] overflow-y-auto"
            onClick={(e) => e.stopPropagation()}
          >
            <h3 className="text-lg font-semibold text-white mb-4">{t('skillList.createTitle')}</h3>
            <p className="text-xs text-text-muted mb-3">
              {t('skillList.createDescription')}
            </p>
            <input
              type="text"
              value={newSkillId}
              onChange={(e) => setNewSkillId(e.target.value)}
              placeholder={t('skillList.createPlaceholder')}
              className="w-full px-3 py-2 bg-surface border border-border rounded text-white text-sm font-mono placeholder-text-muted focus:outline-none focus:ring-1 focus:ring-primary mb-3"
              autoFocus
            />
            {(() => {
              const id = newSkillId.trim();
              const entry = id ? validationMap[id] : null;
              const formatCheck = id ? validateSkillIdFormat(id, t) : null;
              if (entry) {
                if (entry.status === 'checking') {
                  return <p className="text-sm mb-3 text-text-muted">{t('skillList.validating')}</p>;
                }
                if (entry.status === 'valid') {
                  return <p className="text-sm mb-3 text-green-400">{t('skillList.idAvailable')}</p>;
                }
                return <p className="text-sm mb-3 text-amber-400">{entry.message}</p>;
              }
              if (formatCheck && !formatCheck.valid) {
                return <p className="text-sm mb-3 text-amber-400">{formatCheck.message}</p>;
              }
              return null;
            })()}
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowCreateModal(false)}
                className="px-4 py-2 border border-border rounded text-text-muted hover:text-white"
              >
                {t('common.cancel')}
              </button>
              <button
                type="button"
                onClick={handleConfirmCreate}
                disabled={!newSkillId.trim() || !validateSkillIdFormat(newSkillId.trim(), t).valid}
                className="px-4 py-2 bg-primary text-white rounded hover:opacity-90 disabled:opacity-50"
              >
                {t('common.create')}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
