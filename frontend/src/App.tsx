import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  api,
  type Application,
  type ApplicationStatus,
  type DiscoveryResult,
  type DiscoverySource,
  type Job,
  type Profile,
  type Summary,
} from './api';

type View = 'overview' | 'jobs' | 'pipeline' | 'profile';

const VIEW_TITLES: Record<View, string> = {
  overview: 'Overview',
  jobs: 'Jobs',
  pipeline: 'Pipeline',
  profile: 'Profile',
};

/** Comma-separated input for the string-list fields the API stores as JSON. */
const splitList = (value: string) =>
  value.split(',').map((part) => part.trim()).filter(Boolean);

const PIPELINE: { status: ApplicationStatus; label: string }[] = [
  { status: 'discovered', label: 'Discovered' },
  { status: 'preparing', label: 'Preparing' },
  { status: 'awaiting_approval', label: 'Awaiting approval' },
  { status: 'submitted', label: 'Submitted' },
  { status: 'interview', label: 'Interview' },
  { status: 'offer', label: 'Offer' },
  { status: 'rejected', label: 'Rejected' },
];

function useAsync<T>(load: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const run = useCallback(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    load()
      .then((value) => {
        if (!cancelled) setData(value);
      })
      .catch((cause: unknown) => {
        if (!cancelled) setError(cause instanceof Error ? cause.message : String(cause));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  useEffect(run, [run]);
  return { data, error, loading, reload: run };
}

const money = (value: number | null) =>
  value == null ? '—' : `$${Math.round(value / 1000)}k`;

/** One dash when there is no salary, never a "— – —" range of two misses. */
const salaryRange = (min: number | null, max: number | null) => {
  if (min == null && max == null) return '—';
  if (min != null && max != null) return `${money(min)}–${money(max)}`;
  return min != null ? `${money(min)}+` : `up to ${money(max)}`;
};

function StatusPill({ status }: { status: string | null }) {
  const key = status ?? 'discovered';
  return <span className={`pill pill-${key}`}>{key.replace(/_/g, ' ')}</span>;
}

function Kpi({ label, value, note }: { label: string; value: string | number; note?: string }) {
  return (
    <div className="kpi">
      <span className="kpi-label">{label}</span>
      <strong className="kpi-value">{value}</strong>
      {note ? <span className="kpi-note">{note}</span> : null}
    </div>
  );
}

function Empty({ title, hint }: { title: string; hint: string }) {
  return (
    <div className="empty">
      <p className="empty-title">{title}</p>
      <p className="muted">{hint}</p>
    </div>
  );
}

function ErrorBanner({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="error" role="alert">
      <div>
        <p className="error-title">The backend did not answer</p>
        <p className="muted small">{message}</p>
      </div>
      <button className="btn" type="button" onClick={onRetry}>
        Retry
      </button>
    </div>
  );
}

function DiscoveryPanel({ onImported }: { onImported: () => void }) {
  const sources = useAsync<{ sources: DiscoverySource[] }>(() => api.discoverySources(), []);
  const [selected, setSelected] = useState<Record<string, boolean>>({});
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<DiscoveryResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const list = sources.data?.sources ?? [];
  const key = (source: DiscoverySource, index: number) => `${index}:${source.url}`;
  const chosen = list.filter((source, index) => selected[key(source, index)]);

  const run = async () => {
    setRunning(true);
    setError(null);
    setResult(null);
    try {
      const value = await api.runDiscovery(chosen);
      setResult(value);
      onImported();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause));
    } finally {
      setRunning(false);
    }
  };

  return (
    <section className="panel">
      <header className="panel-head">
        <h2>Discovery</h2>
        <p className="muted small">
          Public job-board and ATS APIs. Pick the boards to query; results are deduplicated before they land.
        </p>
      </header>

      {sources.loading ? <p className="muted">Loading sources…</p> : null}
      {sources.error ? <ErrorBanner message={sources.error} onRetry={sources.reload} /> : null}

      {list.length > 0 ? (
        <>
          <div className="source-list">
            {list.map((source, index) => {
              const id = key(source, index);
              return (
                <label className="source-option" key={id} htmlFor={id}>
                  <input
                    id={id}
                    type="checkbox"
                    checked={Boolean(selected[id])}
                    onChange={(event) =>
                      setSelected((current) => ({ ...current, [id]: event.target.checked }))
                    }
                  />
                  <span>
                    <strong>{source.company ?? source.name ?? source.kind}</strong>
                    <span className="muted small block">{source.kind}</span>
                  </span>
                </label>
              );
            })}
          </div>
          <div className="actions">
            <button
              className="btn"
              type="button"
              disabled={running || chosen.length === 0}
              onClick={() => void run()}
            >
              {running ? 'Running…' : chosen.length ? `Run ${chosen.length} selected` : 'Run discovery'}
            </button>
            <button
              className="btn btn-quiet"
              type="button"
              disabled={running || list.length === 0}
              onClick={() =>
                setSelected(Object.fromEntries(list.map((source, index) => [key(source, index), true])))
              }
            >
              Select all
            </button>
            <button className="btn btn-quiet" type="button" disabled={running} onClick={() => setSelected({})}>
              Clear
            </button>
          </div>
        </>
      ) : null}

      {error ? <p className="notice">{error}</p> : null}
      {result ? (
        <p className="notice">
          Imported {result.imported} new listing{result.imported === 1 ? '' : 's'}, skipped {result.duplicates}{' '}
          duplicate{result.duplicates === 1 ? '' : 's'}, {result.failed} source
          {result.failed === 1 ? '' : 's'} failed.           {result.total_found} found in total.
          {result.scoring_error ? ` ${result.scoring_error}` : ''}
        </p>
      ) : null}
    </section>
  );
}

function Overview({ summary, onImported }: { summary: Summary; onImported: () => void }) {
  const rate = summary.response_rate;
  return (
    <>
      <div className="kpis">
        <Kpi label="Jobs tracked" value={summary.total_jobs ?? 0} note={`${summary.matching_jobs ?? 0} scored`} />
        <Kpi label="Applications" value={summary.applications ?? 0} note={`${summary.recent_applications ?? 0} this week`} />
        <Kpi label="Submitted" value={summary.submitted ?? 0} note={`${summary.interviews ?? 0} interview rounds`} />
        <Kpi label="Response rate" value={rate == null ? '—' : `${rate}%`} note={`${summary.offers ?? 0} offers`} />
      </div>
      <section className="panel">
        <header className="panel-head">
          <h2>Where things stand</h2>
          <p className="muted small">
            Nothing is submitted automatically. Every application stops at “awaiting approval”.
          </p>
        </header>
        <div className="funnel">
          {(['submitted', 'interviews', 'offers', 'rejected'] as const).map((key) => (
            <div className="funnel-row" key={key}>
              <span>{key[0].toUpperCase() + key.slice(1)}</span>
              <div className="bar" aria-hidden="true">
                <i style={{ width: `${Math.min(100, (Number(summary[key] ?? 0) / Math.max(1, summary.applications ?? 1)) * 100)}%` }} />
              </div>
              <strong>{summary[key] ?? 0}</strong>
            </div>
          ))}
        </div>
      </section>
      <DiscoveryPanel onImported={onImported} />
      <section className="panel">
        <header className="panel-head">
          <h2>Next</h2>
        </header>
        <p className="muted">
          {summary.upcoming_follow_ups
            ? `${summary.upcoming_follow_ups} follow-up${summary.upcoming_follow_ups === 1 ? '' : 's'} due.`
            : 'No follow-ups scheduled. Discovery is the next useful step.'}
        </p>
      </section>
    </>
  );
}

function JobsView({ onSaved }: { onSaved: () => void }) {
  const [search, setSearch] = useState('');
  const [query, setQuery] = useState('');
  const [sort, setSort] = useState('recent');
  const [minScore, setMinScore] = useState(0);
  const [saving, setSaving] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const { data, error, loading, reload } = useAsync(
    () => api.jobs({ search: query, limit: 60, sort, minScore }),
    [query, sort, minScore],
  );

  const add = async (job: Job) => {
    setSaving(job.id);
    setNotice(null);
    try {
      await api.createApplication({
        company: job.company ?? 'Unknown company',
        job_title: job.title ?? 'Untitled role',
        job_url: job.url,
        source: job.source,
        match_score: job.match_score,
        status: 'discovered',
      });
      setNotice(`Added “${job.title ?? 'role'}” to the pipeline.`);
      onSaved();
    } catch (cause) {
      setNotice(cause instanceof Error ? cause.message : String(cause));
    } finally {
      setSaving(null);
    }
  };

  return (
    <section className="panel">
      <header className="panel-head row">
        <div>
          <h2>Jobs</h2>
          <p className="muted small">{data ? `${data.length} listings` : 'Loading listings'}</p>
        </div>
        <form
          className="search"
          onSubmit={(event) => {
            event.preventDefault();
            setQuery(search.trim());
          }}
        >
          <input
            type="search"
            placeholder="Search title, company, location"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            aria-label="Search jobs"
          />
          <button className="btn" type="submit">
            Search
          </button>
        </form>
      </header>

      <div className="filters">
        <label>
          <span>Sort</span>
          <select value={sort} onChange={(event) => setSort(event.target.value)}>
            <option value="recent">Newest</option>
            <option value="match">Best match</option>
            <option value="salary">Salary</option>
            <option value="company">Company</option>
          </select>
        </label>
        <label>
          <span>Minimum match</span>
          <select value={minScore} onChange={(event) => setMinScore(Number(event.target.value))}>
            <option value={0}>Any</option>
            <option value={20}>20+</option>
            <option value={30}>30+</option>
            <option value={40}>40+</option>
          </select>
        </label>
      </div>

      {notice ? <p className="notice">{notice}</p> : null}
      {loading ? <p className="muted">Loading…</p> : null}
      {error ? <ErrorBanner message={error} onRetry={reload} /> : null}

      {!loading && !error && data && data.length === 0 ? (
        <Empty
          title="No listings yet"
          hint="Run a discovery source from the backend, or import a job board export."
        />
      ) : null}

      {data && data.length > 0 ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Role</th>
                <th scope="col">Company</th>
                <th scope="col">Location</th>
                <th scope="col">Salary</th>
                <th scope="col">Match</th>
                <th scope="col"><span className="sr">Actions</span></th>
              </tr>
            </thead>
            <tbody>
              {data.map((job) => (
                <tr key={job.id}>
                  <td>
                    <a href={job.url ?? '#'} target="_blank" rel="noopener noreferrer">
                      {job.title ?? 'Untitled role'}
                    </a>
                    <span className="source">{job.source ?? 'unknown source'}</span>
                  </td>
                  <td>{job.company ?? '—'}</td>
                  <td>{job.remote ? 'Remote' : job.location ?? '—'}</td>
                  <td className="nowrap">{salaryRange(job.salary_min, job.salary_max)}</td>
                  <td className="score-cell">
                    <span className="score">{job.match_score == null ? '—' : Math.round(job.match_score)}</span>
                    {job.match_evidence && job.match_evidence.length > 0 ? (
                      <details className="evidence">
                        <summary>{job.match_evidence.length} reason{job.match_evidence.length === 1 ? '' : 's'}</summary>
                        <ul>
                          {job.match_evidence.map((reason) => (
                            <li key={reason}>{reason}</li>
                          ))}
                        </ul>
                      </details>
                    ) : null}
                  </td>
                  <td className="right">
                    <button
                      className="btn btn-quiet"
                      type="button"
                      disabled={saving === job.id}
                      onClick={() => void add(job)}
                    >
                      {saving === job.id ? 'Adding…' : 'Track'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </section>
  );
}

function PipelineView({ apps, onChange }: { apps: Application[]; onChange: () => void }) {
  const [moving, setMoving] = useState<string | null>(null);
  const columns = useMemo(
    () =>
      PIPELINE.map((column) => ({
        ...column,
        items: apps.filter((app) => (app.status ?? 'discovered') === column.status),
      })),
    [apps],
  );

  const move = async (app: Application, status: ApplicationStatus) => {
    setMoving(app.id);
    try {
      await api.setStatus(app.id, status);
      onChange();
    } finally {
      setMoving(null);
    }
  };

  if (apps.length === 0) {
    return (
      <section className="panel">
        <header className="panel-head"><h2>Pipeline</h2></header>
        <Empty title="The pipeline is empty" hint="Track a job from the Jobs view to start it here." />
      </section>
    );
  }

  return (
    <section className="panel">
      <header className="panel-head">
        <h2>Pipeline</h2>
        <p className="muted small">Change a stage only when you have actually done it.</p>
      </header>
      <div className="board">
        {columns.map((column) => (
          <div className="column" key={column.status}>
            <h3>
              {column.label} <span className="count">{column.items.length}</span>
            </h3>
            {column.items.map((app) => (
              <article className="card" key={app.id}>
                <p className="card-title">{app.job_title ?? 'Untitled role'}</p>
                <p className="muted small">{app.company ?? 'Unknown company'}</p>
                <div className="card-foot">
                  <StatusPill status={app.status} />
                  <select
                    aria-label={`Move ${app.job_title ?? 'application'}`}
                    value={app.status ?? 'discovered'}
                    disabled={moving === app.id}
                    onChange={(event) => void move(app, event.target.value as ApplicationStatus)}
                  >
                    {PIPELINE.map((option) => (
                      <option key={option.status} value={option.status}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </div>
              </article>
            ))}
            {column.items.length === 0 ? <p className="column-empty">—</p> : null}
          </div>
        ))}
      </div>
    </section>
  );
}

function ProfileView({ onSaved }: { onSaved: () => void }) {
  const loaded = useAsync<Profile>(() => api.profile(), []);
  const [form, setForm] = useState<Profile>({});
  const [status, setStatus] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (loaded.data) setForm(loaded.data);
  }, [loaded.data]);

  const field = (key: keyof Profile) => (form[key] as string | null | undefined) ?? '';
  const set = (key: keyof Profile, value: string) =>
    setForm((current) => ({ ...current, [key]: value }));

  const save = async (rescore: boolean) => {
    setBusy(true);
    setStatus(null);
    try {
      await api.saveProfile(form);
      if (rescore) {
        // Rescore everything: a profile edit invalidates scores computed with the
        // previous skills, and unscored_only would silently keep the stale ones.
        const result = await api.rescore(false);
        setStatus(`Saved. ${result.message}`);
        onSaved();
      } else {
        setStatus('Saved.');
      }
    } catch (cause) {
      setStatus(cause instanceof Error ? cause.message : String(cause));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="panel">
      <header className="panel-head">
        <h2>Profile</h2>
        <p className="muted small">
          Every match score is computed from these fields. Nothing is invented: if a skill is not here,
          it cannot score.
        </p>
      </header>

      {loaded.loading ? <p className="muted">Loading profile…</p> : null}
      {loaded.error ? <ErrorBanner message={loaded.error} onRetry={loaded.reload} /> : null}

      <form
        className="form-grid"
        onSubmit={(event) => {
          event.preventDefault();
          void save(true);
        }}
      >
        <label>
          <span>Full name</span>
          <input value={field('full_name')} onChange={(e) => set('full_name', e.target.value)} />
        </label>
        <label>
          <span>Email</span>
          <input value={field('email')} onChange={(e) => set('email', e.target.value)} />
        </label>
        <label>
          <span>Current location</span>
          <input value={field('location')} onChange={(e) => set('location', e.target.value)} />
        </label>
        <label>
          <span>Remote preference</span>
          <select
            value={field('remote_preference')}
            onChange={(e) => set('remote_preference', e.target.value)}
          >
            <option value="">No preference</option>
            <option value="remote">Remote only</option>
            <option value="hybrid">Hybrid</option>
            <option value="onsite">On-site</option>
          </select>
        </label>
        <label>
          <span>Experience level</span>
          <select
            value={field('experience_level')}
            onChange={(e) => set('experience_level', e.target.value)}
          >
            <option value="">Not set</option>
            <option value="junior">Junior</option>
            <option value="mid">Mid</option>
            <option value="senior">Senior</option>
            <option value="lead">Lead</option>
          </select>
        </label>
        <label>
          <span>Minimum salary</span>
          <input
            inputMode="numeric"
            value={form.min_salary ?? ''}
            onChange={(e) =>
              setForm((current) => ({
                ...current,
                min_salary: e.target.value ? Number(e.target.value) : null,
              }))
            }
          />
        </label>
        <label className="wide">
          <span>Skills (comma separated)</span>
          <input
            value={(form.skills ?? []).join(', ')}
            placeholder="python, django, postgres, rest apis"
            onChange={(e) => setForm((c) => ({ ...c, skills: splitList(e.target.value) }))}
          />
        </label>
        <label className="wide">
          <span>Desired roles</span>
          <input
            value={(form.desired_roles ?? []).join(', ')}
            placeholder="backend engineer, platform engineer"
            onChange={(e) => setForm((c) => ({ ...c, desired_roles: splitList(e.target.value) }))}
          />
        </label>
        <label className="wide">
          <span>Preferred locations</span>
          <input
            value={(form.preferred_locations ?? []).join(', ')}
            placeholder="remote, bangalore"
            onChange={(e) => setForm((c) => ({ ...c, preferred_locations: splitList(e.target.value) }))}
          />
        </label>
        <div className="actions wide">
          <button className="btn" type="submit" disabled={busy}>
            {busy ? 'Saving…' : 'Save and rescore jobs'}
          </button>
          <button className="btn btn-quiet" type="button" disabled={busy} onClick={() => void save(false)}>
            Save only
          </button>
        </div>
      </form>

      {status ? <p className="notice">{status}</p> : null}
    </section>
  );
}

export default function App() {
  const [view, setView] = useState<View>('overview');
  const summary = useAsync<Summary>(() => api.summary(), []);
  const applications = useAsync<Application[]>(() => api.applications(), []);

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">JH</span>
          <span>
            <strong>Job Hunter OS</strong>
            <span className="muted small block">local-first</span>
          </span>
        </div>
        <nav aria-label="Views">
          {(['overview', 'jobs', 'pipeline', 'profile'] as View[]).map((item) => (
            <button
              key={item}
              type="button"
              className={view === item ? 'nav-item active' : 'nav-item'}
              aria-current={view === item ? 'page' : undefined}
              onClick={() => setView(item)}
            >
              {VIEW_TITLES[item]}
            </button>
          ))}
        </nav>
        <p className="sidebar-note muted small">
          Your data stays on this machine. Nothing is submitted without your approval.
        </p>
      </aside>

      <main className="content">
        <header className="topbar">
          <div>
            <h1>{VIEW_TITLES[view]}</h1>
            <p className="muted small">
              {applications.data
                ? `${applications.data.length} application${applications.data.length === 1 ? '' : 's'} tracked`
                : 'loading'}
            </p>
          </div>
          <button className="btn btn-quiet" type="button" onClick={() => {
            summary.reload();
            applications.reload();
          }}>
            Refresh
          </button>
        </header>

        {summary.error && view === 'overview' ? (
          <ErrorBanner message={summary.error} onRetry={summary.reload} />
        ) : null}

        {view === 'overview' && summary.data ? (
          <Overview
            summary={summary.data}
            onImported={() => {
              summary.reload();
            }}
          />
        ) : null}
        {view === 'overview' && summary.loading ? <p className="muted">Loading summary…</p> : null}

        {view === 'jobs' ? <JobsView onSaved={applications.reload} /> : null}

        {view === 'pipeline' ? (
          applications.error ? (
            <ErrorBanner message={applications.error} onRetry={applications.reload} />
          ) : (
            <PipelineView apps={applications.data ?? []} onChange={applications.reload} />
          )
        ) : null}
        {view === 'profile' ? (
          <ProfileView
            onSaved={() => {
              summary.reload();
            }}
          />
        ) : null}
      </main>
    </div>
  );
}
