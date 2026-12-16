// Single source of truth for call-reason presentation. Keys match VALID_CATEGORIES
// in app/services/call_classifier.py. Never show raw enum values in the UI.
export const REASONS = {
  NEW_APPOINTMENT:      { label: 'New appointment',      color: '#1f7a63' },
  EXISTING_APPOINTMENT: { label: 'Existing appointment', color: '#4d7ea0' },
  GENERAL_ENQUIRY:      { label: 'General enquiry',      color: '#b98a3a' },
  HUMAN_CALLBACK:       { label: 'Callback requested',   color: '#7c67a8' },
  TOOTH_PAIN_URGENT:    { label: 'Urgent tooth pain',    color: '#d9803f' },
  EMERGENCY:            { label: 'Emergency',            color: '#c8404f' },
  OTHER:                { label: 'Other',                color: '#8a9a94' },
};
export const REASON_KEYS = Object.keys(REASONS);
export const URGENT = new Set(['TOOTH_PAIN_URGENT', 'EMERGENCY']);
export const reasonLabel = (k) => (k && REASONS[k] ? REASONS[k].label : 'Not classified');
export const reasonColor = (k) => (k && REASONS[k] ? REASONS[k].color : '#8a9a94');
