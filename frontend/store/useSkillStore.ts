import { create } from 'zustand';
import { SkillDefinition } from '../types';

interface SkillStore {
  drafts: Record<string, SkillDefinition>; // id -> draft
  addDraft: (skill: SkillDefinition) => void;
  updateDraft: (id: string, updates: Partial<SkillDefinition>) => void;
  removeDraft: (id: string) => void;
  
  // Selection
  selectedSkillId: string | null;
  setSelectedSkillId: (id: string | null) => void;
}

export const useSkillStore = create<SkillStore>((set) => ({
  drafts: {},
  selectedSkillId: null,
  
  addDraft: (skill) => set((state) => ({
    drafts: { ...state.drafts, [skill.id]: skill }
  })),

  updateDraft: (id, updates) => set((state) => {
    const current = state.drafts[id];
    if (!current) return state;
    return {
      drafts: {
        ...state.drafts,
        [id]: { ...current, ...updates }
      }
    };
  }),

  removeDraft: (id) => set((state) => {
    const { [id]: _, ...rest } = state.drafts;
    return { drafts: rest };
  }),

  setSelectedSkillId: (id) => set({ selectedSkillId: id })
}));
