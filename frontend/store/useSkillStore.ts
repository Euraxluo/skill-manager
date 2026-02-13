import { create } from 'zustand';
import { SkillDefinition } from '../types';

export const createDraftKey = (namespace: string | undefined, id: string): string => {
  const ns = (namespace || 'default').trim() || 'default';
  return `${ns}:${id}`;
};

interface SkillStore {
  drafts: Record<string, SkillDefinition>; // namespace:id -> draft
  addDraft: (skill: SkillDefinition) => void;
  updateDraft: (id: string, updates: Partial<SkillDefinition>, namespace?: string) => void;
  removeDraft: (id: string, namespace?: string) => void;
  getDraft: (id: string, namespace?: string) => SkillDefinition | undefined;
  
  // Selection
  selectedSkillId: string | null;
  setSelectedSkillId: (id: string | null) => void;
}

export const useSkillStore = create<SkillStore>((set, get) => ({
  drafts: {},
  selectedSkillId: null,
  
  addDraft: (skill) => set((state) => ({
    drafts: { ...state.drafts, [createDraftKey(skill.namespace, skill.id)]: skill }
  })),

  updateDraft: (id, updates, namespace = 'default') => set((state) => {
    const key = createDraftKey(namespace, id);
    const current = state.drafts[key];
    if (!current) return state;
    return {
      drafts: {
        ...state.drafts,
        [key]: { ...current, ...updates }
      }
    };
  }),

  removeDraft: (id, namespace = 'default') => set((state) => {
    const key = createDraftKey(namespace, id);
    const { [key]: _, ...rest } = state.drafts;
    return { drafts: rest };
  }),

  getDraft: (id, namespace = 'default') => {
    return get().drafts[createDraftKey(namespace, id)];
  },

  setSelectedSkillId: (id) => set({ selectedSkillId: id })
}));
