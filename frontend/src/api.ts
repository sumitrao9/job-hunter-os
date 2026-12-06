/** Thin typed client for the FastAPI backend. No caching, no hidden retries. */

export interface Job {
  id: string;
  title: string | null;
  company: string | null;
  location: string | null;
  remote: boolean | null;
  salary_min: number | null;
  salary_max: number | null;
  url: string | null;
  source: string | null;
  match_score: number | null;
  match_evidence: string[] | null;
  status: string | null;
  is_saved: boolean | null;
  created_at: string | null;
}

export type ApplicationStatus =
  | 'discovered'
  | 'preparing'
  | 'awaiting_approval'
  | 'submitted'
  | 'interview'
  | 'offer'
  | 'rejected'
  | 'withdrawn';

export interface Application {
  id: string;
  job_id: string | null;
  company: string | null;
  job_title: string | null;
  job_url: string | null;
  source: string | null;
  match_score: number | null;
  status: ApplicationStatus | null;
  notes: string | null;
  follow_up_date: string | null;
  created_at: string | null;
}

export interface DiscoverySource {
  kind: string;
  company?: string | null;
  url: string;
  name?: string | null;
}

export interface DiscoveryResult {
  imported: number;
  duplicates: number;
  failed: number;
  total_found: number;
  scored?: number;
  scoring_error?: string;
  sources?: { source?: string; status?: string; error?: string; jobs_found?: number }[];
}

export interface Profile {
  full_name?: string | null;
  email?: string | null;
  location?: string | null;
  preferred_locations?: string[] | null;
  skills?: string[] | null;
  desired_roles?: string[] | null;
  min_salary?: number | null;
  preferred_salary?: number | null;
  remote_preference?: string | null;
  experience_level?: string | null;
  search_keywords?: string[] | null;
}

export interface Summary {
  total_jobs?: number;
  matching_jobs?: number;
  applications?: number;
  submitted?: number;
  interviews?: number;
  offers?: number;
  rejected?: number;
  response_rate?: number;
  recent_applications?: number;
  upcoming_follow_ups?: number;
}

const BASE = import.meta.env.VITE_API_BASE ?? '';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    ...init,
  });
  if (!response.ok) {
    const body = await response.text().catch(() => '');
    throw new Error(`${response.status} ${response.statusText}${body ? `: ${body.slice(0, 200)}` : ''}`);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const api = {
  summary: () => request<Summary>('/api/dashboard/summary'),
  jobs: (params: { search?: string; limit?: number; sort?: string; minScore?: number } = {}) => {
    const query = new URLSearchParams();
    if (params.search) query.set('search', params.search);
    if (params.limit) query.set('limit', String(params.limit));
    if (params.sort) query.set('sort', params.sort);
    if (params.minScore) query.set('min_score', String(params.minScore));
    const suffix = query.toString();
    return request<Job[]>(`/api/jobs/${suffix ? `?${suffix}` : ''}`);
  },
  applications: () => request<Application[]>('/api/applications/'),
  createApplication: (body: {
    company: string;
    job_title: string;
    job_url?: string | null;
    source?: string | null;
    match_score?: number | null;
    status?: ApplicationStatus;
  }) => request<Application>('/api/applications/', { method: 'POST', body: JSON.stringify(body) }),
  setStatus: (id: string, status: ApplicationStatus) =>
    request<Application>(`/api/applications/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ status }),
    }),
  profile: () => request<Profile>('/api/profile/'),
  saveProfile: (profile: Profile) =>
    request<Profile>('/api/profile/', { method: 'POST', body: JSON.stringify(profile) }),
  rescore: (unscoredOnly: boolean) =>
    request<{ scored: number; message: string }>('/api/discovery/score', {
      method: 'POST',
      body: JSON.stringify({ unscored_only: unscoredOnly, limit: 500 }),
    }),
  discoverySources: () => request<{ sources: DiscoverySource[] }>('/api/discovery/sources'),
  runDiscovery: (sources: DiscoverySource[]) =>
    request<DiscoveryResult>('/api/discovery/run', {
      method: 'POST',
      body: JSON.stringify({ sources, score: true }),
    }),
  health: () => request<{ status: string }>('/api/health/quick'),
};
