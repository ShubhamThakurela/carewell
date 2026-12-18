export const departmentVisuals: Record<string, { icon: string; color: string }> = {
  'general-care': { icon: '+', color: '#E6F7F4' },
  'heart-health': { icon: '♡', color: '#FFF0EC' },
  digestive: { icon: '◉', color: '#F2EEFF' },
  'diabetes-care': { icon: '✳', color: '#EAF3FF' },
  'cold-flu': { icon: '☼', color: '#FFF5E7' },
  'skin-care': { icon: '✦', color: '#FCEFF5' },
  'family-care': { icon: '⌂', color: '#EEF7E8' },
  'bone-joints': { icon: '⌁', color: '#EAF5F7' },
  wellness: { icon: '✧', color: '#F1F1FF' },
};

export const DEFAULT_DEPARTMENT_VISUAL = departmentVisuals['general-care'];

export const categoryIcons = ['♡', '◉', '✳', '⌁', '✦', '⌂', '☼', '✧'];

export const CATALOG_PAGE_SIZE = 50;
export const SEARCH_DEBOUNCE_MS = 220;
export const DESKTOP_BREAKPOINT = 980;
export const COMPACT_BREAKPOINT = 600;

export const searchHints = ['Medicine name', 'Symptom', 'Condition', 'Salt or chemical'];

export const DOSAGE_FORM_OPTIONS = [
  'All', 'Tablet', 'Syrup', 'Injection', 'Device', 'Sachet', 'Capsule',
  'Drops', 'Spray', 'Cream', 'Ointment', 'Powder', 'Gel',
];

export const REGULATORY_OPTIONS = ['All', 'OTC', 'Rx', 'Unknown'];
