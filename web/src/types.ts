// Box wrapping ONLY the 60m RF-probability cells the model flagged (P >= 0.40),
// snapped to the grid. No smoothed outline — contains exactly the flagged tiles.
export interface FlaggedBox {
  north: number; south: number; east: number; west: number
  width_m: number
  height_m: number
  n_cells: number
  cell_size_m: number
  area_m2: number
  max_probability: number
  refined?: boolean              // true once a human has resized/moved it
  source?: 'machine' | 'human'   // who set the current extent
}

// Confidence tier for the dataset (see expert tiered-dataset design).
export type Tier = 'S' | 'A' | 'B' | 'C' | 'N'

export interface Detection {
  id: string
  chip_id: string
  lat: number
  lng: number
  confidence: number
  category: string
  label: string
  region: string
  elevation_m: number
  area_sq_m: number
  imagery_date: string
  thumbnail: string | null
  annotated_chip_url: string | null
  raw_chip_url: string | null
  bbox_pixels: number[]
  cluster_id: number
  notes: string
  status: 'pending' | 'confirmed' | 'dismissed' | 'flagged'
  review_notes: string
  reviewed_at: string | null
  reviewer_decision_reason: string
  flagged_bbox?: FlaggedBox
  tier?: Tier
}

export interface CategoryConfig {
  icon: string
  color: string
  bg: string
  label: string
}

export interface StatusConfig {
  label: string
  color: string
  bg: string
}
