export type PageKind =
  | "maps_place"
  | "maps_search"
  | "instagram"
  | "facebook"
  | "tiktok"
  | "website"
  | "unknown"

export type CollectionTask = {
  id: string
  type: string
  query?: string
  url?: string
  category?: string
  maps_url?: string
  place?: Record<string, unknown>
  profiles?: Array<{ platform: string; url: string }>
  size?: number
  radius_km?: number
  center?: { lat: number; lng: number }
  pins?: Array<{ row: number; col: number; lat: number; lng: number }>
}

export type CollectionPlan = {
  mode: string
  tasks: CollectionTask[]
  grid_size?: number
  grid_radius_km?: number
}

export type DraftBundle = {
  name: string
  area: string
  category: string
  website: string
  country: string
  instagram: string
  facebook: string
  tiktok: string
  grid_size: number
  grid_radius_km: number
  maps_discovery?: Record<string, unknown>
  gbp?: Record<string, unknown>
  social?: Record<string, unknown>
  website_rendered?: Record<string, unknown>
  city_rankings?: Record<string, unknown>
  geo_grid?: Record<string, unknown>
}

export type RunnerState = {
  jobId: string | null
  status: "idle" | "running" | "paused" | "done" | "error"
  message: string
  step: string
}
