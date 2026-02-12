import React, { useState, useEffect, useMemo } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { api } from '../lib/api';
import { SkillDefinition } from '../types';
import { cn } from '../lib/utils';
import { Search, Plus, Terminal, Filter, X } from 'lucide-react';

export const SkillList = () => {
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
      const tokens = s.when_to_use.toLowerCase()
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
        setLoadError(e instanceof Error ? e.message : "Failed to load skills");
        setSkills([]);
      } finally {
        setLoading(false);
      }
    };

    const timer = setTimeout(fetchSkills, 300);
    return () => clearTimeout(timer);
  }, [query, namespace]);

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
      const text = skill.when_to_use.toLowerCase();
      return selectedKeywords.some(k => text.includes(k));
    });
  }, [skills, selectedKeywords]);

  const [showCreateModal, setShowCreateModal] = useState(false);
  const [newSkillId, setNewSkillId] = useState('');
  const [validateResult, setValidateResult] = useState<{ valid: boolean; available: boolean; message: string } | null>(null);
  const [isValidating, setIsValidating] = useState(false);

  const handleCreateNew = () => {
    setNewSkillId('');
    setValidateResult(null);
    setShowCreateModal(true);
  };

  const handleValidateId = async () => {
    const id = newSkillId.trim();
    if (!id) {
      setValidateResult({ valid: false, available: false, message: '请输入 Skill ID' });
      return;
    }
    setIsValidating(true);
    setValidateResult(null);
    try {
      const res = await api.validateSkillId(id, namespace);
      setValidateResult(res);
    } catch (e) {
      setValidateResult({
        valid: false,
        available: false,
        message: e instanceof Error ? e.message : '校验请求失败',
      });
    } finally {
      setIsValidating(false);
    }
  };

  const handleConfirmCreate = () => {
    const id = newSkillId.trim();
    if (!id || !validateResult?.valid || !validateResult?.available) return;
    setShowCreateModal(false);
    setNewSkillId('');
    setValidateResult(null);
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
      <header className="px-8 py-8 border-b border-border/40 bg-[#0F1117]">
        <div className="max-w-7xl mx-auto w-full">
          <div className="flex items-center justify-between mb-6">
            <h1 className="text-2xl font-mono font-medium text-white tracking-tight">SKILLS INDEX</h1>
            <div className="flex items-center gap-3">
              <label className="flex items-center gap-2 text-xs font-mono uppercase text-text-muted">
                NS
                <select
                  value={namespace}
                  onChange={(e) => handleNamespaceChange(e.target.value)}
                  className="bg-surface border border-border rounded px-2 py-1 text-xs normal-case text-text"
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
                className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-md text-sm font-medium hover:bg-primary-hover transition-colors shadow-sm"
              >
                <Plus className="w-4 h-4" />
                New Skill
              </button>
            </div>
          </div>

          <div className="flex flex-col gap-4">
            <div className="relative group w-full max-w-2xl">
              <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                <Search className="h-5 w-5 text-text-muted group-focus-within:text-primary transition-colors" />
              </div>
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                className="block w-full pl-10 pr-3 py-3 border border-border rounded-lg leading-5 bg-surface text-text placeholder-text-muted focus:outline-none focus:ring-1 focus:ring-primary focus:border-primary sm:text-sm transition-all shadow-sm"
                placeholder="Search skills via semantic meaning..."
              />
            </div>

            {/* Keyword Filter Bar */}
            <div className="flex items-center gap-2 flex-wrap">
              <div className="flex items-center gap-2 text-xs font-mono text-text-muted uppercase mr-2">
                <Filter className="w-3 h-3" />
                When To Use:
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
                  <X className="w-3 h-3" /> Clear
                </button>
              )}
            </div>
          </div>
        </div>
      </header>

      {/* List */}
      <div className="flex-1 overflow-y-auto px-8 py-6">
        <div className="max-w-7xl mx-auto w-full">
          {loading ? (
            <div className="space-y-4">
              {[1, 2, 3].map(i => (
                <div key={i} className="h-20 bg-surface/50 rounded animate-pulse" />
              ))}
            </div>
          ) : loadError ? (
            <div className="text-center py-20 text-amber-500">
              <Terminal className="w-12 h-12 mx-auto mb-4 opacity-80" />
              <p className="font-medium">加载失败</p>
              <p className="text-sm text-text-muted mt-2">{loadError}</p>
              <p className="text-xs text-text-muted mt-2">请确认后端已启动 (e.g. uv run python main.py)，且端口 8000 可访问</p>
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-1">
              <div className="grid grid-cols-12 px-4 py-2 text-xs font-mono text-text-muted uppercase tracking-wider mb-2">
                <div className="col-span-4">Skill & Description</div>
                <div className="col-span-4">When To Use</div>
                <div className="col-span-3">Tools Used</div>
                <div className="col-span-1 text-right">Ver</div>
              </div>

              {filteredSkills.map((skill) => (
                <div
                  key={skill.id}
                  onClick={() => {
                    const ns = skill.namespace || 'default';
                    navigate(`/skill/${skill.id}/edit?namespace=${encodeURIComponent(ns)}`);
                  }}
                  className="group grid grid-cols-12 items-start px-4 py-4 rounded-lg border border-transparent hover:bg-surface hover:border-border cursor-pointer transition-all gap-4"
                >
                  <div className="col-span-4">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-text group-hover:text-primary transition-colors text-base">{skill.name}</span>
                      {String(skill.version || '').trim().toLowerCase() === 'draft' && (
                        <span className="px-1.5 py-0.5 rounded bg-yellow-500/10 text-yellow-500 text-[10px] font-mono border border-yellow-500/20">DRAFT</span>
                      )}
                    </div>
                    <div className="text-sm text-text-muted mt-1 leading-relaxed line-clamp-2">{skill.description || 'No description'}</div>
                    <div className="mt-2 flex gap-2">
                      {(skill.tags || []).map(t => <span key={t} className="text-xs px-2 py-0.5 bg-white/5 rounded-md text-text-muted">{t}</span>)}
                    </div>
                  </div>

                  <div className="col-span-4">
                    <div className="text-xs text-text-muted leading-relaxed italic bg-black/20 p-2 rounded border border-white/5">
                      "{skill.when_to_use || 'No usage description'}"
                    </div>
                  </div>

                  <div className="col-span-3">
                    <div className="flex flex-wrap gap-1">
                      {(skill.allowed_tools || []).map(tool => (
                        <span key={tool} className="px-2 py-1 rounded bg-blue-500/10 text-blue-400 text-xs border border-blue-500/20 font-mono">
                          {tool}
                        </span>
                      ))}
                    </div>
                  </div>

                  <div className="col-span-1 text-right font-mono text-sm text-text-muted">
                    <span className="bg-surface px-2 py-1 rounded">{formatVersion(skill.version)}</span>
                  </div>
                </div>
              ))}

              {filteredSkills.length === 0 && (
                <div className="text-center py-20 text-text-muted">
                  <Terminal className="w-12 h-12 mx-auto mb-4 opacity-20" />
                  <p>{selectedKeywords.length > 0 ? "No skills found matching your filters." : "No skills in index yet."}</p>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* New Skill: enter skill id + validate */}
      {showCreateModal && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/60"
          onClick={() => setShowCreateModal(false)}
        >
          <div
            className="bg-[#0F1117] border border-border rounded-lg p-6 w-full max-w-md shadow-xl"
            onClick={(e) => e.stopPropagation()}
          >
            <h3 className="text-lg font-semibold text-white mb-4">新建 Skill</h3>
            <p className="text-xs text-text-muted mb-3">
              Skill ID 即路径标识，仅允许字母、数字、连字符(-)、下划线(_)，创建后不可修改。
            </p>
            <input
              type="text"
              value={newSkillId}
              onChange={(e) => {
                setNewSkillId(e.target.value);
                setValidateResult(null);
              }}
              placeholder="e.g. my-csv-analyzer"
              className="w-full px-3 py-2 bg-surface border border-border rounded text-white text-sm font-mono placeholder-text-muted focus:outline-none focus:ring-1 focus:ring-primary mb-3"
              autoFocus
            />
            {validateResult && (
              <p
                className={cn(
                  'text-sm mb-3',
                  validateResult.valid && validateResult.available
                    ? 'text-green-400'
                    : 'text-amber-400'
                )}
              >
                {validateResult.valid && validateResult.available
                  ? '该 ID 可用'
                  : validateResult.message}
              </p>
            )}
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowCreateModal(false)}
                className="px-4 py-2 border border-border rounded text-text-muted hover:text-white"
              >
                取消
              </button>
              <button
                type="button"
                onClick={handleValidateId}
                disabled={isValidating || !newSkillId.trim()}
                className="px-4 py-2 border border-primary/50 text-primary rounded hover:bg-primary/10 disabled:opacity-50"
              >
                {isValidating ? '校验中…' : '校验'}
              </button>
              <button
                type="button"
                onClick={handleConfirmCreate}
                disabled={!validateResult?.valid || !validateResult?.available}
                className="px-4 py-2 bg-primary text-white rounded hover:opacity-90 disabled:opacity-50"
              >
                创建
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
