import type { CategoryConfig, StatusConfig } from './types'

export const STORAGE_KEY = 'hajar-surveyor.review-state.v2'

export const CATEGORY_CONFIG: Record<string, CategoryConfig> = {
  stone_settlement: { icon: '\u{1F3DB}', color: '#E8A838', bg: 'rgba(232,168,56,0.12)', label: 'Stone Settlement' },
  terraced_field: { icon: '\u{1F33E}', color: '#6BBF59', bg: 'rgba(107,191,89,0.12)', label: 'Terraced Field' },
  falaj_channel: { icon: '\u{1F4A7}', color: '#4A9BD9', bg: 'rgba(74,155,217,0.12)', label: 'Falaj Channel' },
  burial_cairn: { icon: '\u{2B24}', color: '#B07AA1', bg: 'rgba(176,122,161,0.12)', label: 'Burial Cairn' },
  watchtower: { icon: '\u{1F6E1}\u{FE0F}', color: '#FF6B6B', bg: 'rgba(255,107,107,0.12)', label: 'Watchtower' },
  rock_art_site: { icon: '\u{1FAA8}', color: '#FFD93D', bg: 'rgba(255,217,61,0.14)', label: 'Rock Art Area' },
  unknown: { icon: '\u{2753}', color: '#8A8A8A', bg: 'rgba(138,138,138,0.12)', label: 'Unknown' },
}

export const STATUS_CONFIG: Record<string, StatusConfig> = {
  pending: { label: 'PENDING', color: '#FFB547', bg: 'rgba(255,181,71,0.1)' },
  confirmed: { label: 'CONFIRMED', color: '#4ADE80', bg: 'rgba(74,222,128,0.1)' },
  dismissed: { label: 'FALSE POSITIVE', color: '#F87171', bg: 'rgba(248,113,113,0.1)' },
  flagged: { label: 'FLAG FOR SURVEY', color: '#A78BFA', bg: 'rgba(167,139,250,0.1)' },
}

export const DECISION_REASON_OPTIONS: Record<string, string[]> = {
  confirmed: ['clear structural pattern', 'matches known site morphology', 'strong context + geometry'],
  dismissed: ['natural geology', 'modern disturbance', 'low-confidence artifact', 'duplicate/overlap'],
  flagged: ['needs field verification', 'possible high-value site', 'insufficient imagery clarity'],
}
