import React, { useEffect, useState, useCallback, useRef, useMemo } from 'react';
import { createRoot } from 'react-dom/client';
import {
  LayoutDashboard, BriefcaseBusiness, Users, FileUp, Trophy, Settings,
  Bell, ArrowUpRight, Activity, CheckCircle2, AlertCircle,
  RefreshCw, Menu, X, ExternalLink, FileText, ShieldCheck,
  ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight, ChevronDown, LogIn, LogOut, Plus, KeyRound, Eye, EyeOff,
  Search, Star, XCircle, RotateCcw, Square, Play
} from 'lucide-react';
import './styles.css';

const API_BASE = (import.meta.env.VITE_API_BASE_URL || 'https://ai-resume-screening-system-f30v.onrender.com').replace(/\/$/, '');

// Ranking runs in small batches so the server (512 MB on Render's free tier) never scores the whole pool at once.
const RANK_BATCH_SIZE = 25;
const RANK_BATCH_PAUSE_MS = 400;
const RANKINGS_LIMIT = 500;
const STATUS_LABELS = { new: 'New', shortlisted: 'Shortlisted', rejected: 'Rejected' };

const PAGE_SIZE = 20;
// Sorting candidates by name needs every match at once, so they are fetched in one request and paged in the browser.
const SORT_FETCH_LIMIT = 2000;
const MAX_UPLOAD_BYTES = 5 * 1024 * 1024;

// recruiter: true = only shown to signed-in recruiters (the backend also refuses these to anyone else)
// candidate: true = only shown to signed-in candidate accounts
const nav = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'jobs', label: 'Jobs', icon: BriefcaseBusiness },
  { id: 'upload', label: 'Upload resume', recruiterLabel: 'Add Candidate', icon: FileUp },
  { id: 'applications', label: 'My applications', icon: FileText, candidate: true },
  { id: 'candidates', label: 'Candidates', icon: Users, recruiter: true },
  { id: 'rankings', label: 'Rankings', icon: Trophy, recruiter: true },
];

// ---------------------------------------------------------------- API helper

class ApiError extends Error {
  constructor(message, status) { super(message); this.status = status; }
}

function errorMessage(data, status) {
  const detail = data && data.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail) && detail.length) {
    return detail.map(d => `${(d.loc || []).slice(1).join('.') || 'request'}: ${d.msg}`).join('; ');
  }
  if (status === 401) return 'Please sign in to do this.';
  return `Request failed (HTTP ${status})`;
}

async function api(path, { method = 'GET', token, json, form, params } = {}) {
  const url = new URL(`${API_BASE}${path}`);
  if (params) Object.entries(params).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') url.searchParams.set(k, v); });

  const headers = {};
  let body;
  if (token) headers.Authorization = `Bearer ${token}`;
  if (json !== undefined) { headers['Content-Type'] = 'application/json'; body = JSON.stringify(json); }
  if (form) body = form; // the browser sets the multipart Content-Type

  let res;
  try {
    res = await fetch(url, { method, headers, body });
  } catch {
    throw new ApiError('Could not reach the API. It may be waking up — try again in a minute.', 0);
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(errorMessage(data, res.status), res.status);
  return data;
}

function readStored(key) { try { return localStorage.getItem(key) || ''; } catch { return ''; } }
function writeStored(key, value) { try { value ? localStorage.setItem(key, value) : localStorage.removeItem(key); } catch { /* storage unavailable */ } }

// 0 years means the job is open to freshers; null means the JD never said
const experienceLabel = min => min === 0 ? 'Freshers welcome' : min != null ? `${fmt(min)}+ years` : 'Not stated';
const skillName = s => (s && typeof s === 'object') ? (s.normalized || s.raw || '') : String(s || '');
const fmt = n => (n === null || n === undefined || Number.isNaN(Number(n))) ? '—' : Number(n).toFixed(Number.isInteger(Number(n)) ? 0 : 2);

// ---------------------------------------------------------------- App shell

function App() {
  const [page, setPage] = useState('overview');
  const [health, setHealth] = useState({ api: 'checking', ml: 'checking', cleaning: 'checking' });
  const [healthError, setHealthError] = useState('');
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notice, setNotice] = useState('');
  const [token, setToken] = useState(() => readStored('rs_token'));
  const [email, setEmail] = useState(() => readStored('rs_email'));
  const [role, setRole] = useState(() => readStored('rs_role') || 'recruiter');   // sessions saved before candidate accounts existed are recruiters
  const isRecruiter = !!token && role !== 'candidate';
  const isCandidate = !!token && role === 'candidate';
  const [rankingJobId, setRankingJobId] = useState('');
  const [applyJobId, setApplyJobId] = useState('');
  const [afterLogin, setAfterLogin] = useState('overview');
  const [loginMode, setLoginMode] = useState('login');
  const [rankingNav, setRankingNav] = useState(0);   // bumps each time Rankings is opened for a specific job

  async function checkHealth() {
    setHealth({ api: 'checking', ml: 'checking', cleaning: 'checking' });
    setHealthError('');
    try {
      const [main, cleaning] = await Promise.all([api('/health'), api('/health/cleaning')]);
      setHealth({
        api: main.status === 'ok' ? 'online' : 'warning',
        ml: main.ml_pipeline || 'unknown',
        cleaning: cleaning.cleaning_pipeline || 'unknown'
      });
    } catch (e) {
      setHealth({ api: 'offline', ml: 'unknown', cleaning: 'unknown' });
      setHealthError(e.message || 'Could not reach the API. Check the URL and CORS settings.');
    }
  }

  useEffect(() => { checkHealth(); }, []);

  function signIn(newToken, newEmail, newRole = 'recruiter') {
    setToken(newToken); setEmail(newEmail); setRole(newRole);
    writeStored('rs_token', newToken); writeStored('rs_email', newEmail); writeStored('rs_role', newRole);
    setNotice(`Signed in as ${newEmail}.`);
    const recruiterPages = ['candidates', 'rankings'], candidatePages = ['applications'];
    if (newRole === 'candidate') setPage(recruiterPages.includes(afterLogin) || afterLogin === 'login' ? 'applications' : afterLogin);
    else setPage(candidatePages.includes(afterLogin) || afterLogin === 'login' ? 'overview' : afterLogin);
  }
  const signOut = useCallback((message = 'Signed out.') => {
    setToken(''); setEmail(''); setRole('recruiter');
    writeStored('rs_token', ''); writeStored('rs_email', ''); writeStored('rs_role', '');
    setNotice(message);
  }, []);
  // Called when a protected request returns 401 (missing or expired token)
  const onAuthError = useCallback(() => signOut('Your session has expired. Please sign in again.'), [signOut]);

  function go(id) { setPage(id); setMobileOpen(false); setNotice(''); }
  function goSignIn(returnTo, mode = 'login') { setAfterLogin(returnTo || page); setLoginMode(mode); go('login'); }
  function openRankings(jobId) { setRankingJobId(jobId); setRankingNav(n => n + 1); go('rankings'); }
  function applyToJob(jobId) { setApplyJobId(jobId); go('upload'); }

  const current = nav.find(n => n.id === page);
  // auth.token is the recruiter's token only, so every recruiter-only screen stays hidden from candidate accounts.
  // auth.userToken is whoever is signed in (candidate or recruiter).
  const auth = { token: isRecruiter ? token : '', userToken: token, email, role, isCandidate, onAuthError, goSignIn };

  return <div className="app-shell">
    <aside className={`sidebar ${mobileOpen ? 'sidebar-open' : ''}`}>
      <div className="brand">
        <div className="brand-mark"><ShieldCheck size={21}/></div>
        <div><div className="brand-name">ResumeScreen<span>.</span></div><div className="brand-sub">AI HIRING WORKSPACE</div></div>
        <button className="mobile-close" onClick={() => setMobileOpen(false)} aria-label="Close menu"><X size={18}/></button>
      </div>
      <div className="workspace-label">WORKSPACE</div>
      <nav>{nav.filter(item => (!item.recruiter || isRecruiter) && (!item.candidate || isCandidate)).map(item => {
        const Icon = item.icon;
        return <button key={item.id} className={`nav-item ${page === item.id ? 'active' : ''}`} onClick={() => go(item.id)}>
          <Icon size={18}/><span>{isRecruiter && item.recruiterLabel ? item.recruiterLabel : item.label}</span>
        </button>;
      })}</nav>
      <div className="sidebar-bottom">
        <div className="api-mini"><span className={`status-dot ${health.api === 'online' ? 'good' : health.api === 'checking' ? 'pending' : 'bad'}`}/><div><b>Backend API</b><small>{health.api === 'online' ? 'Connected' : health.api === 'checking' ? 'Checking…' : 'Connection issue'}</small></div><button title="Refresh health" onClick={checkHealth}><RefreshCw size={14}/></button></div>
        {isRecruiter && <a className="docs-link" href={`${API_BASE}/docs`} target="_blank" rel="noreferrer">API Documentation <ExternalLink size={14}/></a>}
        <div className="user-row">
          <div className="avatar">{email ? email[0].toUpperCase() : '?'}</div>
          <div className="user-text"><b>{email || 'Not signed in'}</b><small>{isRecruiter ? 'Recruiter' : isCandidate ? 'Candidate' : 'Sign in or create an account'}</small></div>
          {token
            ? <button className="user-action" title="Sign out" onClick={() => signOut()}><LogOut size={16}/></button>
            : <button className="user-action" title="Sign in" onClick={() => goSignIn(page)}><LogIn size={16}/></button>}
        </div>
      </div>
    </aside>

    {mobileOpen && <button className="scrim" onClick={() => setMobileOpen(false)} aria-label="Close navigation"/>}
    <main className="main">
      <header className="topbar">
        <button className="mobile-menu" onClick={() => setMobileOpen(true)} aria-label="Open menu"><Menu size={20}/></button>
        <div className="breadcrumb">Workspace <span>/</span> <b>{page === 'login' ? 'Sign in' : (isRecruiter && current?.recruiterLabel) || current?.label || 'Overview'}</b></div>
        <div className="top-actions"><div className="env-pill"><span/> DEVELOPMENT</div>{isRecruiter && <NotificationBell key={email} auth={auth} email={email} openRankings={openRankings}/>}{token
          ? <AccountMenu email={email} token={token} roleLabel={isRecruiter ? 'Recruiter' : isCandidate ? 'Candidate' : ''} onSignOut={() => signOut()} onSignIn={() => goSignIn(page)} onAuthError={onAuthError}/>
          : <div className="auth-buttons"><button className="btn secondary" onClick={() => goSignIn(page === 'login' ? afterLogin : page, 'login')}>Log In</button><button className="btn primary" onClick={() => goSignIn(page === 'login' ? afterLogin : page, 'signup')}>Sign Up</button></div>}</div>
      </header>

      <div className="content">
        {notice && <div className="notice"><CheckCircle2 size={16}/>{notice}<button onClick={() => setNotice('')}><X size={15}/></button></div>}
        {page === 'overview' && <Overview health={health} error={healthError} refresh={checkHealth} go={go} isRecruiter={isRecruiter} isCandidate={isCandidate}/>}
        {page === 'jobs' && <JobsPage auth={auth} openRankings={openRankings} applyToJob={applyToJob} setNotice={setNotice}/>}
        {page === 'candidates' && (isRecruiter ? <CandidatesPage auth={auth}/> : <RecruiterOnly auth={auth} returnTo="candidates"/>)}
        {page === 'upload' && <UploadPage initialJobId={applyJobId} isRecruiter={isRecruiter} openRankings={openRankings} auth={auth} go={go}/>}
        {page === 'applications' && (isCandidate ? <MyApplicationsPage auth={auth} go={go}/> : <SignInPrompt auth={auth}/>)}
        {page === 'rankings' && (isRecruiter ? <RankingsPage key={rankingNav} auth={auth} initialJobId={rankingJobId}/> : <RecruiterOnly auth={auth} returnTo="rankings"/>)}
        {page === 'login' && <LoginPage key={loginMode} initialMode={loginMode} onSignedIn={signIn}/>}
      </div>
      <footer className="footer"><span>ResumeScreen <b>·</b> AI Hiring Workspace</span><span>Connected API: <a href={`${API_BASE}/docs`} target="_blank" rel="noreferrer">Render <ArrowUpRight size={12}/></a></span></footer>
    </main>
  </div>;
}

// ---------------------------------------------------------------- Shared pieces

function PageHeading({ eyebrow, title, description, action, brand }) {
  return <div className="page-heading"><div>{brand}<div className="eyebrow">{eyebrow}</div><h1>{title}</h1><p>{description}</p></div>{action}</div>;
}

// The (imaginary) company that posts the jobs, shown above each job title and on the add-JD panel
const COMPANY_NAME = 'BrightPath';
const COMPANY_SUFFIX = 'Technologies';

function CompanyLogo({ size = 44 }) {
  return <svg width={size} height={size} viewBox="0 0 80 80" role="img" aria-label={`${COMPANY_NAME} ${COMPANY_SUFFIX} logo`}>
    <rect x="2" y="2" width="76" height="76" rx="20" fill="#04342C"/>
    <circle cx="56" cy="24" r="15" fill="#EF9F27" opacity="0.25"/>
    <circle cx="56" cy="24" r="10" fill="#EF9F27"/>
    <path d="M2 56 C18 44 30 46 42 52 S66 50 78 42 L78 58 Q78 78 58 78 L22 78 Q2 78 2 58 Z" fill="#1D9E75"/>
    <path d="M2 66 C20 58 36 64 50 66 S70 60 78 56 L78 58 Q78 78 58 78 L22 78 Q2 78 2 58 Z" fill="#0F6E56"/>
    <path d="M20 76 C26 64 36 62 40 56 S48 40 54 30" fill="none" stroke="#FAEEDA" strokeWidth="4" strokeLinecap="round" strokeDasharray="1 7"/>
  </svg>;
}

function CompanyBrand({ size = 44 }) {
  return <div className="company-brand">
    <CompanyLogo size={size}/>
    <div><b>{COMPANY_NAME}</b><small>{COMPANY_SUFFIX}</small></div>
  </div>;
}
function ErrorBox({ message }) {
  return message ? <div className="error-box"><AlertCircle size={17}/><span>{message}</span></div> : null;
}
function Loading({ text = 'Loading…' }) {
  return <div className="loading-row"><RefreshCw size={15} className="spin"/>{text}</div>;
}
function Chips({ items, tone = '' , empty = 'None' }) {
  const list = (items || []).map(skillName).filter(Boolean);
  if (!list.length) return <span className="muted-text">{empty}</span>;
  return <div className="chips">{list.map((s, i) => <span key={`${s}-${i}`} className={`chip ${tone}`}>{s}</span>)}</div>;
}
function Pager({ skip, count, total, onPage, loading }) {
  const pageNo = Math.floor(skip / PAGE_SIZE) + 1;
  const pages = total != null ? Math.max(1, Math.ceil(total / PAGE_SIZE)) : null;
  const [typed, setTyped] = useState(String(pageNo));
  useEffect(() => { setTyped(String(pageNo)); }, [pageNo]);
  const goTo = n => onPage((Math.min(Math.max(1, n), pages || n) - 1) * PAGE_SIZE);
  const atEnd = pages != null ? pageNo >= pages : count < PAGE_SIZE;

  function jump(e) {
    e.preventDefault();
    const n = parseInt(typed, 10);
    if (Number.isNaN(n) || n === pageNo) { setTyped(String(pageNo)); return; }
    goTo(n);
  }

  if (pages === 1) return total > 0 ? <div className="pager"><span>{total} total</span></div> : null;
  return <div className="pager">
    {total != null && <span className="pager-total">{total} total</span>}
    <button className="btn secondary icon-only" title="First page" aria-label="First page" disabled={pageNo === 1 || loading} onClick={() => onPage(0)}><ChevronsLeft size={14}/></button>
    <button className="btn secondary" disabled={pageNo === 1 || loading} onClick={() => onPage(Math.max(0, skip - PAGE_SIZE))}><ChevronLeft size={14}/> Previous</button>
    {pages != null
      ? <form className="pager-jump" onSubmit={jump} noValidate>Page
          <input type="number" min="1" max={pages} value={typed} onChange={e => setTyped(e.target.value)} onBlur={jump} disabled={loading} aria-label="Page number"/>
          of {pages}</form>
      : <span>Page {pageNo}</span>}
    <button className="btn secondary" disabled={atEnd || loading} onClick={() => onPage(skip + PAGE_SIZE)}>Next <ChevronRight size={14}/></button>
    {pages != null && <button className="btn secondary icon-only" title="Last page" aria-label="Last page" disabled={atEnd || loading} onClick={() => goTo(pages)}><ChevronsRight size={14}/></button>}
  </div>;
}
function BackLink({ onClick, label }) {
  return <button className="back-link" onClick={onClick}><ChevronLeft size={15}/> {label}</button>;
}
function ScoreBar({ value }) {
  const v = Math.max(0, Math.min(100, Number(value) || 0));
  return <div className="score-bar"><span style={{ width: `${v}%` }}/></div>;
}

function RecruiterOnly({ auth, returnTo }) {
  return <div className="placeholder-card">
    <div className="placeholder-icon"><ShieldCheck size={26}/></div>
    <h2>Recruiters only</h2>
    <p>Candidate profiles and rankings are visible to signed-in recruiters only.</p>
    <button className="btn primary" onClick={() => auth.goSignIn(returnTo)}><LogIn size={15}/> Sign in as a recruiter</button>
  </div>;
}

// Loads a page of records from a list endpoint (with the recruiter's token when given)
function usePagedList(path, auth, extraParams = {}) {
  const paramsKey = JSON.stringify(extraParams);
  const [skip, setSkip] = useState(0);
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(null);   // null = unknown (older backend without /count)
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const load = useCallback(async (newSkip) => {
    setLoading(true); setError('');
    try {
      const [data, count] = await Promise.all([
        api(path, { params: { ...extraParams, skip: newSkip, limit: PAGE_SIZE }, token: auth?.token }),
        api(`${path}/count`, { params: extraParams, token: auth?.token }).catch(() => null),
      ]);
      setItems(Array.isArray(data) ? data : []);
      setTotal(typeof count?.total === 'number' ? count.total : null);
      setSkip(newSkip);
    } catch (e) {
      if (e.status === 401 || e.status === 403) auth?.onAuthError();
      setError(e.message);
    }
    finally { setLoading(false); }
  }, [path, auth?.token, paramsKey]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { load(0); }, [load]);
  return { skip, items, total, loading, error, load };
}

// All jobs (up to 100) for dropdowns
function useJobOptions() {
  const [jobs, setJobs] = useState([]);
  const [error, setError] = useState('');
  useEffect(() => {
    api('/jobs', { params: { skip: 0, limit: 100 } })
      .then(d => setJobs(Array.isArray(d) ? d : []))
      .catch(e => setError(e.message));
  }, []);
  return { jobs, error };
}

// ---------------------------------------------------------------- Overview

function Overview({ health, error, refresh, go, isRecruiter, isCandidate }) {
  const mlLoaded = health.ml === 'loaded';
  const cleaningLoaded = health.cleaning === 'loaded';
  return <>
    <PageHeading eyebrow="YOUR WORKSPACE" title="Hiring Overview" description="A simple starting point for your AI-powered resume screening workflow."
      action={<button className="btn secondary" onClick={refresh}><RefreshCw size={15}/> Refresh Status</button>}/>
    <div className="welcome-banner"><div className="welcome-copy"><div className="welcome-label"><Activity size={14}/> SYSTEM OVERVIEW</div><h2>Build your shortlist<br/>with more confidence.</h2><p>Manage job descriptions, organize candidate resumes, and review screening results in one place.</p><button className="btn light" onClick={() => go('upload')}>Start with resumes <ArrowUpRight size={16}/></button></div><div className="banner-art"><div className="orbit orbit-one"/><div className="orbit orbit-two"/><div className="banner-card"><div className="banner-card-top"><span className="mini-square"><FileText size={17}/></span><span className="mini-status">API LINKED</span></div><div className="fake-line long"/><div className="fake-line medium"/><div className="fake-divider"/><div className="fake-result"><span/><div><b>Resume pipeline</b><small>Ready to connect</small></div></div></div><div className="banner-spark">✳</div></div></div>
    <ErrorBox message={error}/>
    <div className="status-strip">
      <span className="strip-label"><span className="live-dot"/> System status</span>
      <StatusPill title="Backend API" value={health.api === 'online' ? 'Operational' : health.api === 'checking' ? 'Checking…' : 'Unavailable'} detail={API_BASE.replace(/^https?:\/\//,'')} state={health.api === 'online' ? 'good' : health.api === 'checking' ? 'pending' : 'bad'} icon={Activity}/>
      <StatusPill title="ML Ranking" value={mlLoaded ? 'Loaded' : health.ml.includes('not loaded yet') ? 'Lazy Loaded' : health.ml === 'checking' ? 'Checking…' : health.ml} detail={mlLoaded ? 'Model pipeline is loaded' : 'Loads on first ranking request'} state={mlLoaded ? 'good' : 'pending'} icon={Trophy}/>
      <StatusPill title="Resume Cleaning" value={cleaningLoaded ? 'Loaded' : health.cleaning === 'checking' ? 'Checking…' : health.cleaning} detail={cleaningLoaded ? 'Cleaning pipeline is ready' : 'Health endpoint status'} state={cleaningLoaded ? 'good' : 'pending'} icon={FileText}/>
    </div>
    <div className="section-title next-title"><div><h2>Quick access</h2><p>Continue your screening workflow.</p></div></div>
    <div className={`quick-grid ${isRecruiter ? 'quick-four' : ''}`}>
      {isRecruiter ? <>
        <QuickCard icon={BriefcaseBusiness} number="01" title="Manage Jobs" desc="Review job descriptions and add new ones." onClick={() => go('jobs')}/>
        <QuickCard icon={FileUp} number="02" title="Add Candidates" desc="Upload a resume PDF to add a new candidate." onClick={() => go('upload')}/>
        <QuickCard icon={Users} number="03" title="Candidates" desc="Browse cleaned candidate profiles." onClick={() => go('candidates')}/>
        <QuickCard icon={Trophy} number="04" title="View Rankings" desc="See ranked candidates and explanations." onClick={() => go('rankings')}/>
      </> : <>
        <QuickCard icon={BriefcaseBusiness} number="01" title="Browse Jobs" desc="See open roles and what they require." onClick={() => go('jobs')}/>
        <QuickCard icon={FileUp} number="02" title="Apply with Your Resume" desc="Upload a PDF and see how well you match." onClick={() => go('upload')}/>
        {isCandidate
          ? <QuickCard icon={FileText} number="03" title="My Applications" desc="See every application you've made and your scores." onClick={() => go('applications')}/>
          : <QuickCard icon={FileText} number="03" title="Check an Application" desc="Look up your result with your application ID." onClick={() => go('upload')}/>}
      </>}
    </div>
  </>;
}

function StatusPill({ title, value, detail, state, icon: Icon }) {
  return <div className={`status-pill ${state}`} title={detail}><Icon size={14}/><span className="pill-title">{title}</span><b>{value}</b><span className="pill-dot"/></div>;
}
function QuickCard({ icon: Icon, number, title, desc, onClick }) {
  return <button className="quick-card" onClick={onClick}><div className="quick-top"><span className="quick-icon"><Icon size={19}/></span><span className="quick-number">{number}</span></div><h3>{title}</h3><p>{desc}</p><span className="quick-link">Open section <ArrowUpRight size={15}/></span></button>;
}

// ---------------------------------------------------------------- Notifications (recruiters only)

const NOTIF_LIMIT = 15;
const NOTIF_POLL_MS = 90 * 1000;

// "just now", "5 min ago", "3 h ago", "2 days ago", then the date
function timeAgo(value) {
  const t = new Date(value).getTime();
  if (Number.isNaN(t)) return '';
  const mins = Math.round((Date.now() - t) / 60000);
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins} min ago`;
  const hours = Math.round(mins / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  return days < 7 ? `${days} day${days === 1 ? '' : 's'} ago` : fmtDateTime(value);
}
const newer = (a, b) => new Date(a).getTime() > new Date(b || 0).getTime();

// New resume uploads (from candidates applying, or recruiters adding candidates), newest first.
// "Seen" is remembered per account in this browser: the badge counts uploads newer than the last time the bell was opened.
function NotificationBell({ auth, email, openRankings }) {
  const seenKey = `rs_notif_seen:${email}`;
  const [items, setItems] = useState([]);
  const [seen, setSeen] = useState(() => readStored(seenKey));
  const [highlightAfter, setHighlightAfter] = useState('');
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const names = useRef({});
  const titles = useRef({});
  const ref = useRef(null);
  const openRef = useRef(false);
  const { token, onAuthError } = auth;
  useEffect(() => { openRef.current = open; }, [open]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const uploads = await api('/uploads', { params: { upload_type: 'resume', limit: NOTIF_LIMIT }, token });
      const candidateIds = [...new Set(uploads.map(u => u.candidate_id).filter(id => id && !(id in names.current)))];
      const jobIds = [...new Set(uploads.map(u => u.applied_job_id).filter(id => id && !(id in titles.current)))];
      await Promise.all([
        ...candidateIds.map(id => api(`/candidates/${encodeURIComponent(id)}`, { token })
          .then(c => { names.current[id] = c.name; }).catch(() => { names.current[id] = ''; })),
        ...jobIds.map(id => api(`/jobs/${encodeURIComponent(id)}`)
          .then(j => { titles.current[id] = j.title; }).catch(() => { titles.current[id] = ''; })),
      ]);
      setItems(uploads);
      setError('');
      // While the list is open, everything in it has been seen
      if (openRef.current && uploads.length) { writeStored(seenKey, uploads[0].created_at); setSeen(uploads[0].created_at); }
      // First time on this browser: start from now, so old uploads don't all show up as new
      if (!readStored(seenKey) && uploads.length) { writeStored(seenKey, uploads[0].created_at); setSeen(uploads[0].created_at); }
    } catch (e) {
      if (e.status === 401) { onAuthError(); return; }
      setError(e.message);
    } finally { setLoading(false); }
  }, [token, onAuthError, seenKey]);

  useEffect(() => {
    load();
    const timer = setInterval(() => { if (document.visibilityState === 'visible') load(); }, NOTIF_POLL_MS);
    return () => clearInterval(timer);
  }, [load]);

  useEffect(() => {
    if (!open) return;
    const onDown = e => { if (ref.current && !ref.current.contains(e.target)) setOpen(false); };
    const onKey = e => { if (e.key === 'Escape') setOpen(false); };
    document.addEventListener('mousedown', onDown); document.addEventListener('keydown', onKey);
    return () => { document.removeEventListener('mousedown', onDown); document.removeEventListener('keydown', onKey); };
  }, [open]);

  const unread = items.filter(u => newer(u.created_at, seen)).length;

  function toggle() {
    if (open) { setOpen(false); return; }
    setHighlightAfter(seen);                       // highlight what was new before this opening
    if (items.length) { writeStored(seenKey, items[0].created_at); setSeen(items[0].created_at); }
    openRef.current = true;
    setOpen(true);
    load();
  }

  function describe(u) {
    const name = names.current[u.candidate_id] || 'A candidate';
    const job = titles.current[u.applied_job_id];
    if (u.status === 'failed') return { title: "A resume couldn't be processed", detail: u.filename || u.upload_id, bad: true };
    if (u.status === 'pending') return { title: 'A resume is waiting to be processed', detail: u.filename || u.upload_id };
    if (u.applied_job_id) return { title: `${name} applied for ${job || u.applied_job_id}`, detail: u.duplicate ? 'Updated an existing profile' : 'Scored and added to the rankings', jobId: u.applied_job_id };
    return { title: `${name} was added`, detail: 'No job selected' };
  }

  return <div className="notif-menu" ref={ref}>
    <button className="icon-btn bell-btn" onClick={toggle} title="Notifications" aria-haspopup="menu" aria-expanded={open}
      aria-label={unread ? `Notifications, ${unread} new` : 'Notifications'}>
      <Bell size={18}/>{unread > 0 && <span className="notif-badge">{unread > 9 ? '9+' : unread}</span>}
    </button>
    {open && <div className="notif-dropdown" role="menu">
      <div className="notif-head"><b>New Applications</b><button onClick={load} title="Refresh" disabled={loading}><RefreshCw size={13} className={loading ? 'spin' : ''}/></button></div>
      {error && <div className="notif-empty bad">{error}</div>}
      {!error && !items.length && <div className="notif-empty">{loading ? 'Loading…' : 'No resume uploads yet.'}</div>}
      {items.map(u => {
        const d = describe(u);
        const fresh = newer(u.created_at, highlightAfter);
        return <button key={u.upload_id} role="menuitem" className={`notif-item ${fresh ? 'fresh' : ''} ${d.bad ? 'bad' : ''}`}
          disabled={!d.jobId} onClick={() => { if (d.jobId) { setOpen(false); openRankings(d.jobId); } }}>
          <span className="notif-dot"/>
          <span className="notif-text"><b>{d.title}</b><small>{d.detail} · {timeAgo(u.created_at)}</small></span>
        </button>;
      })}
      {items.length > 0 && <div className="notif-foot">Latest {NOTIF_LIMIT} resume uploads · click one to open its job's rankings</div>}
    </div>}
  </div>;
}

// ---------------------------------------------------------------- Account menu (top right)

function AccountMenu({ email, token, roleLabel, onSignOut, onSignIn, onAuthError }) {
  const [open, setOpen] = useState(false);
  const [changing, setChanging] = useState(false);
  const ref = useRef(null);
  useEffect(() => {
    if (!open) return;
    const onDown = e => { if (ref.current && !ref.current.contains(e.target)) setOpen(false); };
    const onKey = e => { if (e.key === 'Escape') setOpen(false); };
    document.addEventListener('mousedown', onDown); document.addEventListener('keydown', onKey);
    return () => { document.removeEventListener('mousedown', onDown); document.removeEventListener('keydown', onKey); };
  }, [open]);
  return <div className="account-menu" ref={ref}>
    <button className="top-avatar" onClick={() => setOpen(o => !o)} aria-haspopup="menu" aria-expanded={open} title={email || 'Account'}>{email ? email[0].toUpperCase() : '?'}</button>
    {open && <div className="account-dropdown" role="menu">
      {token ? <>
        <div className="account-head"><div className="avatar">{email[0].toUpperCase()}</div><div><b>{email}</b><small>{roleLabel}</small></div></div>
        <button role="menuitem" onClick={() => { setOpen(false); setChanging(true); }}><KeyRound size={15}/> Change password</button>
        <button role="menuitem" className="danger" onClick={() => { setOpen(false); onSignOut(); }}><LogOut size={15}/> Sign out</button>
      </> : <>
        <div className="account-head"><div className="avatar">?</div><div><b>Not signed in</b><small>Sign in or create an account</small></div></div>
        <button role="menuitem" onClick={() => { setOpen(false); onSignIn(); }}><LogIn size={15}/> Sign in</button>
      </>}
    </div>}
    {changing && <ChangePasswordModal token={token} onClose={() => setChanging(false)} onAuthError={onAuthError}/>}
  </div>;
}

// Password box with an eye button that shows or hides just this one field
function PasswordInput(props) {
  const [visible, setVisible] = useState(false);
  return <span className="password-input">
    <input {...props} type={visible ? 'text' : 'password'}/>
    <button type="button" className="eye-btn" onClick={() => setVisible(v => !v)}
      aria-label={visible ? 'Hide password' : 'Show password'} title={visible ? 'Hide password' : 'Show password'}>
      {visible ? <EyeOff size={16}/> : <Eye size={16}/>}
    </button>
  </span>;
}

function ChangePasswordModal({ token, onClose, onAuthError }) {
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [confirm, setConfirm] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [done, setDone] = useState(false);
  useEffect(() => {
    const onKey = e => { if (e.key === 'Escape' && !busy) onClose(); };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [busy, onClose]);
  async function submit(e) {
    e.preventDefault(); setError('');
    if (next.length < 8) return setError('New password must be at least 8 characters.');
    if (next !== confirm) return setError("The new passwords don't match.");
    if (next === current) return setError('New password must be different from the current one.');
    setBusy(true);
    try {
      await api('/auth/change-password', { method: 'POST', token, json: { current_password: current, new_password: next } });
      setDone(true);
    } catch (err) {
      if (err.status === 401) { onClose(); onAuthError(); return; }
      setError(err.status === 404 ? "Password change isn't available on the server yet." : err.message);
    } finally { setBusy(false); }
  }
  return <div className="modal-backdrop" onMouseDown={e => { if (e.target === e.currentTarget && !busy) onClose(); }}>
    <div className="modal-card" role="dialog" aria-modal="true" aria-labelledby="cp-title">
      <div className="modal-head"><h2 id="cp-title"><KeyRound size={17}/> Change password</h2><button className="icon-btn" onClick={onClose} disabled={busy} aria-label="Close"><X size={18}/></button></div>
      {done ? <>
        <div className="notice"><CheckCircle2 size={15}/> Password Changed</div>
        <div className="modal-actions"><button className="btn primary" onClick={onClose}>Done</button></div>
      </> : <form onSubmit={submit} className="modal-form">
        <label className="field"><span>Current password</span><PasswordInput required value={current} onChange={e => setCurrent(e.target.value)} autoComplete="current-password" autoFocus/></label>
        <label className="field"><span>New password</span><PasswordInput required minLength={8} value={next} onChange={e => setNext(e.target.value)} autoComplete="new-password"/><small className="muted-text">At least 8 characters</small></label>
        <label className="field"><span>Confirm new password</span><PasswordInput required value={confirm} onChange={e => setConfirm(e.target.value)} autoComplete="new-password"/></label>
        <ErrorBox message={error}/>
        <div className="modal-actions"><button type="button" className="btn secondary" onClick={onClose} disabled={busy}>Cancel</button><button type="submit" className="btn primary" disabled={busy}>{busy ? 'Saving…' : 'Update password'}</button></div>
      </form>}
    </div>
  </div>;
}

// ---------------------------------------------------------------- Sign in

function LoginPage({ onSignedIn, initialMode = 'login' }) {
  const [mode, setMode] = useState(initialMode);
  const [accountType, setAccountType] = useState('candidate');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [inviteCode, setInviteCode] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const recruiterSignup = mode === 'signup' && accountType === 'recruiter';

  async function submit(e) {
    e.preventDefault();
    setBusy(true); setError('');
    try {
      if (mode === 'signup') {
        await api('/auth/signup', { method: 'POST', json: recruiterSignup
          ? { email, password, role: 'recruiter', invite_code: inviteCode }
          : { email, password, role: 'candidate' } });
      }
      const data = await api('/auth/login', { method: 'POST', json: { email, password } });
      onSignedIn(data.access_token, email.trim(), data.role || 'recruiter');
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }

  return <>
    <PageHeading eyebrow="ACCOUNT" title={mode === 'login' ? 'Sign in' : 'Create an account'}
      description={mode === 'login'
        ? 'Candidates and recruiters sign in here. You can still apply without an account; signing in keeps all your applications in one place.'
        : 'A candidate account keeps track of your applications and scores. A recruiter account needs an invite code.'}/>
    <form className="card form-card" onSubmit={submit}>
      {mode === 'signup' && <div className="tabs" role="tablist" aria-label="Account type">
        <button type="button" role="tab" aria-selected={accountType === 'candidate'} className={accountType === 'candidate' ? 'active' : ''} onClick={() => { setAccountType('candidate'); setError(''); }}>Candidate</button>
        <button type="button" role="tab" aria-selected={accountType === 'recruiter'} className={accountType === 'recruiter' ? 'active' : ''} onClick={() => { setAccountType('recruiter'); setError(''); }}>Recruiter</button>
      </div>}
      <label className="field"><span>Email</span><input type="email" required value={email} onChange={e => setEmail(e.target.value)} autoComplete="email"/></label>
      <label className="field"><span>Password</span><input type={showPassword ? 'text' : 'password'} required minLength={mode === 'signup' ? 8 : undefined} value={password} onChange={e => setPassword(e.target.value)} autoComplete={mode === 'login' ? 'current-password' : 'new-password'}/>{mode === 'signup' && <small className="muted-text">At least 8 characters</small>}</label>
      <label className="show-password"><input type="checkbox" checked={showPassword} onChange={e => setShowPassword(e.target.checked)}/> Show password</label>
      {recruiterSignup && <label className="field"><span>Recruiter invite code</span><input type="text" required value={inviteCode} onChange={e => setInviteCode(e.target.value)} autoComplete="off"/></label>}
      <ErrorBox message={error}/>
      <button className="btn primary full" type="submit" disabled={busy}>{busy ? 'Please wait…' : mode === 'login' ? 'Sign in' : `Create ${accountType} account and sign in`}</button>
      <button type="button" className="link-btn" onClick={() => { setMode(mode === 'login' ? 'signup' : 'login'); setError(''); setShowPassword(false); }}>
        {mode === 'login' ? "Don't have an account? Create one" : 'Already have an account? Sign in'}
      </button>
    </form>
  </>;
}

// ---------------------------------------------------------------- Candidate account: my applications

function SignInPrompt({ auth }) {
  return <div className="card inline-card">
    <div><b>Sign in to see your applications</b><p>Applications you make while signed in to a candidate account are listed here.</p></div>
    <button className="btn primary" onClick={() => auth.goSignIn('applications')}><LogIn size={15}/> Sign in</button>
  </div>;
}

function MyApplicationsPage({ auth, go }) {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [open, setOpen] = useState(null);

  useEffect(() => {
    api('/me/applications', { token: auth.userToken })
      .then(d => setItems(Array.isArray(d) ? d : []))
      .catch(e => { if (e.status === 401) auth.onAuthError(); setError(e.message); })
      .finally(() => setLoading(false));
  }, [auth.userToken]); // eslint-disable-line react-hooks/exhaustive-deps

  const statusText = a => a.status === 'failed' ? 'Could not be processed' : a.status === 'pending' ? 'Waiting to be processed' : a.match ? 'Scored' : 'Received';
  return <>
    <PageHeading eyebrow="YOUR ACCOUNT" title="My applications" description={`Every application made while signed in as ${auth.email}, with your own match score for each job.`}
      action={<button className="btn primary" onClick={() => go('jobs')}><BriefcaseBusiness size={15}/> Browse jobs</button>}/>
    <ErrorBox message={error}/>
    <div className="card table-card">
      <div className="table-head apps-cols"><span>JOB</span><span>SUBMITTED</span><span>STATUS</span><span>YOUR SCORE</span><span/></div>
      {loading ? <Loading/> : items.length === 0
        ? <div className="empty-row">No applications yet. Browse jobs and apply with your resume; it will appear here.</div>
        : items.map(a => <React.Fragment key={a.upload_id}>
            <button className={`table-row apps-cols ${open === a.upload_id ? 'open' : ''}`} onClick={() => setOpen(open === a.upload_id ? null : a.upload_id)}>
              <span><b>{a.applied_job_title || (a.applied_job_id ? `Job ${a.applied_job_id}` : 'No specific job')}</b><small>{a.upload_id}{a.filename ? ` · ${a.filename}` : ''}</small></span>
              <span>{a.created_at ? fmtDateTime(a.created_at) : '—'}</span>
              <span>{statusText(a)}</span>
              <span className="score-cell">{a.match ? <><b>{fmt(a.match.overall_score)}</b><ScoreBar value={a.match.overall_score}/></> : <small>—</small>}</span>
              <span className="row-arrow"><ChevronDown size={16}/></span>
            </button>
            {open === a.upload_id && <div className="app-detail"><ApplicationResult result={a} isRecruiter={false}/></div>}
          </React.Fragment>)}
    </div>
  </>;
}

// ---------------------------------------------------------------- Jobs

function JobsPage({ auth, openRankings, applyToJob, setNotice }) {
  const { skip, items, total, loading, error, load } = usePagedList('/jobs');
  const [selected, setSelected] = useState(null);
  const [showAdd, setShowAdd] = useState(false);

  if (selected) return <JobDetail jobId={selected} back={() => setSelected(null)} openRankings={openRankings} applyToJob={applyToJob} isRecruiter={!!auth.token}/>;

  return <>
    <PageHeading eyebrow={auth.token ? 'JOB MANAGEMENT' : 'OPEN ROLES'} title="Jobs"
      description={auth.token ? 'Job descriptions in the database. Open a job to see its requirements and ranked candidates.' : 'Open a job to see what it requires, then apply with your resume.'}
      action={auth.token && <button className="btn primary" onClick={() => setShowAdd(v => !v)}><Plus size={15}/> Add job description</button>}/>
    {showAdd && <AddJobCard auth={auth} onAdded={(jobId) => { setShowAdd(false); setNotice(`Job description processed. Job ID: ${jobId}`); load(0); }}/>}
    <ErrorBox message={error}/>
    <div className="card table-card">
      <div className="table-head jobs-cols"><span>JOB</span><span>REQUIRED SKILLS</span><span>EXPERIENCE</span><span/></div>
      {loading ? <Loading/> : items.length === 0 ? <div className="empty-row">No jobs found.</div> :
        items.map(job => <button key={job.job_id} className="table-row jobs-cols" onClick={() => setSelected(job.job_id)}>
          <span><b>{job.title}</b><small>{job.job_id}</small></span>
          <span className="cell-chips"><Chips items={(job.required_skills || []).slice(0, 4)} empty="—"/>{(job.required_skills || []).length > 4 && <small>+{job.required_skills.length - 4} more</small>}</span>
          <span>{experienceLabel(job.required_experience?.min_years)}</span>
          <span className="row-arrow"><ChevronRight size={16}/></span>
        </button>)}
    </div>
    <Pager skip={skip} count={items.length} total={total} onPage={load} loading={loading}/>
  </>;
}

function JobDetail({ jobId, back, openRankings, applyToJob, isRecruiter }) {
  const [job, setJob] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => { api(`/jobs/${encodeURIComponent(jobId)}`).then(setJob).catch(e => setError(e.message)); }, [jobId]);

  return <>
    <BackLink onClick={back} label="All jobs"/>
    <ErrorBox message={error}/>
    {!job && !error && <Loading/>}
    {job && <>
      <PageHeading brand={<CompanyBrand/>} eyebrow={`JOB · ${job.job_id}`} title={job.title} description={job.required_experience?.min_years === 0 ? 'Open to freshers, no prior work experience needed' : job.required_experience?.min_years != null ? `Requires ${fmt(job.required_experience.min_years)}+ years of experience` : 'Experience requirement not stated'}
        action={isRecruiter
          ? <button className="btn primary" onClick={() => openRankings(job.job_id)}><Trophy size={15}/> View rankings</button>
          : <button className="btn primary" onClick={() => applyToJob(job.job_id)}><FileUp size={15}/> Apply with your resume</button>}/>
      <div className="detail-grid">
        <div className="card">
          <h3 className="card-title">Description</h3>
          <p className="long-text">{job.description || 'No description.'}</p>
        </div>
        <div className="card">
          <h3 className="card-title">Required skills</h3><Chips items={job.required_skills} tone="strong"/>
          <h3 className="card-title spaced">Preferred skills</h3><Chips items={job.preferred_skills}/>
          <h3 className="card-title spaced">Education</h3>
          {(job.education || []).length ? job.education.map((e, i) => <p key={i} className="kv">{[e.degree, e.field].filter(Boolean).join(' in ') || e.raw_text}</p>) : <span className="muted-text">Not stated</span>}
          {job.required_experience?.raw_text && <><h3 className="card-title spaced">Experience requirement</h3><p className="kv">{job.required_experience.raw_text}</p></>}
        </div>
      </div>
    </>}
  </>;
}

function AddJobCard({ auth, onAdded }) {
  const [mode, setMode] = useState('pdf');
  const [file, setFile] = useState(null);
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  if (!auth.token) return <div className="card inline-card">
    <div><b>Sign in to add job descriptions</b><p>Adding a job description is a recruiter action.</p></div>
    <button className="btn primary" onClick={() => auth.goSignIn('jobs')}><LogIn size={15}/> Sign in</button>
  </div>;

  function pick(e) {
    const f = e.target.files?.[0] || null; setError('');
    if (f && !f.name.toLowerCase().endsWith('.pdf')) { e.target.value = ''; setFile(null); setError('Please choose a PDF file.'); return; }
    if (f && f.size > MAX_UPLOAD_BYTES) { e.target.value = ''; setFile(null); setError('File is too large (max 5 MB).'); return; }
    setFile(f);
  }

  async function submit() {
    setBusy(true); setError('');
    const form = new FormData();
    if (mode === 'pdf') form.append('file', file); else form.append('text', text.trim());
    try {
      const data = await api('/uploads/job', { method: 'POST', token: auth.token, form });
      if (data.status === 'processed') onAdded(data.job_id);
      else if (data.status === 'failed') setError(data.error || 'The job description could not be processed.');
      else setError('Saved, but cleaning is not available on the server right now. It will be processed later.');
    } catch (e) {
      if (e.status === 401) auth.onAuthError();
      setError(e.message);
    } finally { setBusy(false); }
  }

  const ready = mode === 'pdf' ? !!file : text.trim().length > 0;
  return <div className="card add-card">
    <div className="add-card-brand"><CompanyBrand size={38}/><span>New job description for {COMPANY_NAME} {COMPANY_SUFFIX}</span></div>
    <div className="tabs">
      <button className={mode === 'pdf' ? 'active' : ''} onClick={() => { setMode('pdf'); setError(''); }}>Upload PDF</button>
      <button className={mode === 'text' ? 'active' : ''} onClick={() => { setMode('text'); setError(''); }}>Paste text</button>
    </div>
    {mode === 'pdf'
      ? <label className="drop-zone small-zone"><input type="file" accept=".pdf,application/pdf" onChange={pick} disabled={busy}/><span className="drop-icon"><FileUp size={20}/></span><b>{file ? file.name : 'Click to select a job description PDF'}</b><small>PDF only · max 5 MB</small></label>
      : <label className="field"><span>Job description</span><textarea rows={8} value={text} onChange={e => setText(e.target.value)} placeholder="Paste the full job description, including required and preferred skills" disabled={busy}/></label>}
    <ErrorBox message={error}/>
    <button className="btn primary full" disabled={!ready || busy} onClick={submit}>{busy ? 'Processing… (the first request can take up to a minute)' : 'Add job description'}</button>
  </div>;
}

// ---------------------------------------------------------------- Candidates

function CandidatesPage({ auth }) {
  const [typed, setTyped] = useState('');
  const [query, setQuery] = useState('');
  const [sort, setSort] = useState('added');   // added = order they were added (server pages); az / za = by name
  const paged = usePagedList('/candidates', auth, { q: query });
  const byName = useCandidatesByName(sort, query, auth);
  const { skip, items, total, loading, error, load } = sort === 'added' ? paged : byName;
  const [selected, setSelected] = useState(null);

  // Search a moment after the recruiter stops typing
  useEffect(() => {
    const t = setTimeout(() => setQuery(typed.trim()), 350);
    return () => clearTimeout(t);
  }, [typed]);

  if (selected) return <CandidateDetail candidateId={selected} back={() => setSelected(null)} auth={auth}/>;

  return <>
    <PageHeading eyebrow="CANDIDATE DATABASE" title="Candidates" description="Cleaned candidate profiles extracted from uploaded resumes."/>
    <form className="card toolbar search-bar" role="search" onSubmit={e => { e.preventDefault(); setQuery(typed.trim()); }}>
      <label className="field grow"><span>Search candidates</span>
        <span className="search-input"><Search size={15}/><input type="search" value={typed} onChange={e => setTyped(e.target.value)} placeholder="Name, candidate ID or skill, e.g. Python"/></span>
      </label>
      <label className="field sort-field"><span>Sort by</span>
        <select value={sort} onChange={e => setSort(e.target.value)}>
          <option value="added">Default</option>
          <option value="az">Name A → Z</option>
          <option value="za">Name Z → A</option>
        </select>
      </label>
      {query && <small className="muted-text search-count">{total === null ? '' : `${total} match${total === 1 ? '' : 'es'} for “${query}”`}</small>}
    </form>
    <ErrorBox message={error}/>
    <div className="card table-card">
      <div className="table-head cand-cols"><span>CANDIDATE</span><span>TOP SKILLS</span><span>EXPERIENCE ENTRIES</span><span>RESUME UPLOADED</span><span/></div>
      {loading ? <Loading/> : items.length === 0 ? <div className="empty-row">{query ? `No candidates match “${query}”.` : 'No candidates yet. Upload a resume to add one.'}</div> :
        items.map(c => <button key={c.candidate_id} className="table-row cand-cols" onClick={() => setSelected(c.candidate_id)}>
          <span><b>{c.name}</b><small>{c.candidate_id}</small></span>
          <span className="cell-chips"><Chips items={(c.skills || []).slice(0, 5)} empty="—"/>{(c.skills || []).length > 5 && <small>+{c.skills.length - 5} more</small>}</span>
          <span>{(c.experience || []).length}</span>
          <span className="uploaded-cell">{c.uploaded_at ? fmtDateTime(c.uploaded_at) : <small>Bulk import</small>}</span>
          <span className="row-arrow"><ChevronRight size={16}/></span>
        </button>)}
    </div>
    <Pager skip={skip} count={items.length} total={total} onPage={load} loading={loading}/>
  </>;
}

// Candidates in name order: every match is fetched once, then sorted and paged here.
// The backend pages candidates in the order they were added, so no server change is needed.
function useCandidatesByName(sort, query, auth) {
  const active = sort !== 'added';
  const [all, setAll] = useState([]);
  const [skip, setSkip] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => {
    if (!active) return undefined;
    let alive = true;
    setLoading(true); setError(''); setSkip(0);
    api('/candidates', { params: { q: query, skip: 0, limit: SORT_FETCH_LIMIT }, token: auth.token })
      .then(d => { if (alive) setAll(Array.isArray(d) ? d : []); })
      .catch(e => {
        if (!alive) return;
        if (e.status === 401 || e.status === 403) auth.onAuthError();
        setError(e.message); setAll([]);
      })
      .finally(() => { if (alive) setLoading(false); });
    return () => { alive = false; };
  }, [active, query, auth.token]); // eslint-disable-line react-hooks/exhaustive-deps
  const ordered = useMemo(() => sortByName(all, c => c.name, sort === 'za' ? -1 : 1), [all, sort]);
  return { skip, items: ordered.slice(skip, skip + PAGE_SIZE), total: ordered.length, loading, error, load: setSkip };
}

// Case-insensitive name order; blank names always go last; ties broken by candidate ID.
function sortByName(list, nameOf, dir = 1) {
  const key = x => (nameOf(x) || '').trim().toLowerCase();
  return [...list].sort((a, b) => {
    const ka = key(a), kb = key(b);
    if (!ka || !kb) return (!ka) - (!kb);
    return dir * ka.localeCompare(kb) || String(a.candidate_id).localeCompare(String(b.candidate_id));
  });
}

function CandidateDetail({ candidateId, back, auth }) {
  const [c, setC] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => {
    api(`/candidates/${encodeURIComponent(candidateId)}`, { token: auth.token })
      .then(setC)
      .catch(e => { if (e.status === 401 || e.status === 403) auth.onAuthError(); setError(e.message); });
  }, [candidateId]); // eslint-disable-line react-hooks/exhaustive-deps

  return <>
    <BackLink onClick={back} label="All candidates"/>
    <ErrorBox message={error}/>
    {!c && !error && <Loading/>}
    {c && <>
      <PageHeading eyebrow={`CANDIDATE · ${c.candidate_id}`} title={c.name} description={c.summary || 'No summary.'}/>
      <p className="uploaded-line">{c.uploaded_at ? <>Resume uploaded on <b>{fmtDateTime(c.uploaded_at)}</b></> : 'Added by bulk import (no resume upload)'}</p>
      <div className="detail-grid">
        <div className="card">
          <h3 className="card-title">Experience</h3>
          {(c.experience || []).length ? c.experience.map((x, i) => <div key={i} className="entry">
            <b>{[x.title, x.company].filter(Boolean).join(' · ') || 'Role'}</b>
            {x.duration && <small>{x.duration}</small>}
            {x.description && <p>{x.description}</p>}
          </div>) : <span className="muted-text">None listed</span>}
          <h3 className="card-title spaced">Projects</h3>
          {(c.projects || []).length ? c.projects.map((p, i) => <div key={i} className="entry">
            <b>{p.title || 'Project'}</b>
            {p.description && <p>{p.description}</p>}
            {(p.technologies || []).length > 0 && <Chips items={p.technologies}/>}
          </div>) : <span className="muted-text">None listed</span>}
        </div>
        <div className="card">
          <h3 className="card-title">Skills</h3><Chips items={c.skills} tone="strong"/>
          <h3 className="card-title spaced">Education</h3>
          {(c.education || []).length ? c.education.map((e, i) => <p key={i} className="kv">{[[e.degree, e.field].filter(Boolean).join(' in '), e.institution, e.year].filter(Boolean).join(', ') || e.raw_text}</p>) : <span className="muted-text">None listed</span>}
          <h3 className="card-title spaced">Certifications</h3>
          {(c.certifications || []).length ? c.certifications.map((x, i) => <p key={i} className="kv">{[x.name, x.issuer, x.year].filter(Boolean).join(', ') || x.raw_text}</p>) : <span className="muted-text">None listed</span>}
        </div>
      </div>
    </>}
  </>;
}

// ---------------------------------------------------------------- Upload resumes

function UploadPage({ initialJobId, isRecruiter, openRankings, auth, go }) {
  const { jobs, error: jobsError } = useJobOptions();
  const [file, setFile] = useState(null);
  const [jobId, setJobId] = useState(initialJobId || '');
  const [uploading, setUploading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [consent, setConsent] = useState(false);
  const [jobMissing, setJobMissing] = useState(false);
  const [retentionDays, setRetentionDays] = useState(null);

  useEffect(() => {
    api('/privacy').then(d => setRetentionDays(d?.retention_days || null)).catch(() => {});
  }, []);

  function pickFile(e) {
    const picked = e.target.files?.[0] || null;
    setResult(null); setError('');
    if (!picked) { setFile(null); return; }
    if (!picked.name.toLowerCase().endsWith('.pdf')) { setFile(null); e.target.value = ''; setError('Please choose a PDF file. Other formats are not supported.'); return; }
    if (picked.size > MAX_UPLOAD_BYTES) { setFile(null); e.target.value = ''; setError('File is too large (max 5 MB).'); return; }
    setFile(picked);
  }

  async function upload() {
    if (!jobId) {   // every application must be for a job
      setJobMissing(true); setResult(null);
      setError(isRecruiter ? 'Please select the job this candidate is applying for.' : "Please select the job you're applying for.");
      return;
    }
    setUploading(true); setError(''); setResult(null);
    const form = new FormData();
    form.append('file', file);
    if (jobId) form.append('job_id', jobId);
    form.append('consent', consent ? 'true' : 'false');
    try {
      // A signed-in candidate's token attaches the application to their account
      setResult(await api('/uploads/resume', { method: 'POST', form, token: auth.isCandidate ? auth.userToken : undefined }));
    } catch (e) { if (e.status === 401 && auth.isCandidate) auth.onAuthError(); setError(e.message); }
    finally { setUploading(false); }
  }

  return <>
    {isRecruiter
      ? <PageHeading eyebrow="ADD CANDIDATE" title="Add a candidate" description="Upload a candidate's resume yourself, for example a referral, a walk-in or a resume received by email, and see how they match a job."/>
      : <PageHeading eyebrow="APPLY" title="Upload your resume" description="Choose the job you're applying for and upload your resume. You'll see how well your resume matches the job and why."/>}
    <div className="upload-layout">
      <div className="upload-card">
        <div className="upload-icon"><FileUp size={25}/></div>
        <h2>{isRecruiter ? "Upload the candidate's resume" : 'Apply with your resume'}</h2>
        <p>Choose a text-based PDF resume (max 5 MB). Scanned or image-only PDFs cannot be read.</p>
        <label className={`field ${jobMissing ? 'invalid' : ''}`}><span>{isRecruiter ? 'Job the candidate is applying for' : "Job you're applying for"} (required)</span>
          <select value={jobId} required aria-invalid={jobMissing} onChange={e => { setJobId(e.target.value); setResult(null); if (e.target.value) { setJobMissing(false); setError(''); } }} disabled={uploading}>
            <option value="">Select a job…</option>
            {jobs.map(j => <option key={j.job_id} value={j.job_id}>{j.title} ({j.job_id})</option>)}
          </select>
          {jobMissing && <small className="field-error">{isRecruiter ? 'Please select the job this candidate is applying for.' : "Please select the job you're applying for."}</small>}
        </label>
        {jobsError && <small className="muted-text">Could not load jobs: {jobsError}</small>}
        <label className="drop-zone spaced-field">
          <input type="file" accept=".pdf,application/pdf" onChange={pickFile} disabled={uploading}/>
          <span className="drop-icon"><FileUp size={21}/></span>
          <b>{file ? file.name : isRecruiter ? "Click to select the candidate's resume" : 'Click to select your resume'}</b>
          <small>{file ? `${(file.size / 1024).toFixed(0)} KB · Ready to upload` : 'PDF only · One file'}</small>
          <span className="browse-btn">Browse files</span>
        </label>
        {!isRecruiter && (auth.isCandidate
          ? <p className="account-note"><CheckCircle2 size={14}/> Signed in as {auth.email}. This application will be saved under <button type="button" className="link-btn inline" onClick={() => go('applications')}>My applications</button>.</p>
          : <p className="account-note">Want to keep track of your applications? <button type="button" className="link-btn inline" onClick={() => auth.goSignIn('upload')}>Sign in or create an account</button> first. It's optional.</p>)}
        <label className="consent">
          <input type="checkbox" checked={consent} onChange={e => setConsent(e.target.checked)} disabled={uploading}/>
          <span>{isRecruiter
            ? 'The candidate has agreed to their resume being processed and stored by BrightPath for recruitment.'
            : 'I agree to my resume being processed and stored by BrightPath for recruitment.'}
            {' '}{retentionDays ? `Resumes are deleted after ${retentionDays} days.` : 'Resumes are kept until a recruiter deletes them.'}</span>
        </label>
        {file && <button className="btn primary full" onClick={upload} disabled={uploading || !consent} title={consent ? '' : 'Tick the consent box first'}>{uploading ? 'Uploading and scoring… (the first request can take a minute or two)' : isRecruiter ? 'Add candidate' : 'Upload resume'}</button>}
        <div className="spaced-field"><ErrorBox message={error}/></div>
        {result && <ApplicationResult result={result} isRecruiter={isRecruiter}/>}
        {isRecruiter && result?.match && <button className="btn secondary full" onClick={() => openRankings(result.match.job_id)}><Trophy size={15}/> View rankings for {result.match.job_title}</button>}
      </div>
      <div className="upload-side">
        <div className="side-heading"><ShieldCheck size={17}/> How it works</div>
        <div className="side-point"><span>01</span><div><b>Upload</b><p>{isRecruiter ? "The candidate's resume PDF is sent to the screening system, which reads its text." : 'Your resume PDF is sent to the screening system, which reads its text.'}</p></div></div>
        <div className="side-point"><span>02</span><div><b>Profile</b><p>{isRecruiter ? 'Their skills, education and experience are extracted and the candidate is added to Candidates.' : 'Your skills, education and experience are extracted automatically.'}</p></div></div>
        <div className="side-point"><span>03</span><div><b>Match score</b><p>{isRecruiter ? 'They are scored for the job you selected and placed in its rankings straight away.' : 'You see your score for the job you selected, and what matched or is missing.'}</p></div></div>
        <CheckApplication isRecruiter={isRecruiter}/>
      </div>
    </div>
  </>;
}

// e.g. "22 Oct 2026, 7:22 pm" in the viewer's own time zone
function fmtDateTime(value) {
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleString('en-IN', { day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit', hour12: true });
}

// The candidate's own outcome: processing status plus, if they applied to a job, their score and explanation
function ApplicationResult({ result, isRecruiter }) {
  if (result.status === 'failed') return <ErrorBox message={result.error || (isRecruiter ? 'The resume could not be processed.' : 'Your resume could not be processed.')}/>;
  if (result.status === 'pending') return <ErrorBox message={isRecruiter ? "The resume was saved but couldn't be processed right now. It will be processed later." : "Your resume was saved but couldn't be processed right now. It will be processed later."}/>;
  return <div className="application-result">
    <div className="notice"><CheckCircle2 size={16}/>{isRecruiter
      ? `${result.duplicate ? 'Candidate updated' : 'Candidate added'}${result.candidate_id ? ` (${result.candidate_id})` : ''}.`
      : result.duplicate ? 'Resume received. It replaces your earlier resume.' : 'Resume received.'}</div>
    {result.duplicate && isRecruiter && <p className="muted-text dup-note">This resume matches a candidate who was already in the system (same email address or identical resume), so their existing profile was updated instead of adding a second one.</p>}
    <div className="receipt"><span>{isRecruiter ? 'Application ID' : 'Your application ID'}</span><b>{result.upload_id}</b>
      {result.created_at && <small className="submitted-at">{isRecruiter ? 'Added on' : 'Submitted on'} {fmtDateTime(result.created_at)}</small>}
      <small>{isRecruiter ? 'Share it with the candidate if they should be able to check their result.' : 'Save it to check your result later.'}</small></div>
    {result.match ? <MatchCard match={result.match} isRecruiter={isRecruiter}/>
      : result.match_error ? <ErrorBox message={result.match_error}/>
      : !result.applied_job_id && <p className="muted-text">{isRecruiter ? 'Choose a job before uploading to see how well this candidate matches it.' : 'Choose a job before uploading to see how well your resume matches it.'}</p>}
  </div>;
}

function MatchCard({ match, isRecruiter }) {
  const b = match.score_breakdown || {};
  const ex = match.explanation || {};
  const parts = [['Required skills', b.required_skills], ['Preferred skills', b.preferred_skills], ['Experience', b.experience],
    ['Education', b.education], ['Keyword similarity', b.tfidf_similarity], ['Semantic similarity', b.semantic_similarity]];
  return <div className="match-card">
    <div className="match-head">
      <div><small>{isRecruiter ? 'Match for' : 'Your match for'}</small><b>{match.job_title}</b></div>
      <div className="match-score"><b>{fmt(match.overall_score)}</b><small>/ 100</small></div>
    </div>
    <ScoreBar value={match.overall_score}/>
    <h3 className="card-title spaced">Score breakdown</h3>
    {parts.map(([label, v]) => <div key={label} className="breakdown-row"><span>{label}</span><ScoreBar value={v}/><b>{fmt(v)}</b></div>)}
    <h3 className="card-title spaced">Strengths</h3>
    {(ex.strengths || []).length ? <ul className="plain-list">{ex.strengths.map((s, i) => <li key={i}>{s}</li>)}</ul> : <span className="muted-text">None</span>}
    <h3 className="card-title spaced">{isRecruiter ? 'Matched skills' : 'Skills you matched'}</h3>
    <Chips items={[...(match.matched_required_skills || []), ...(match.matched_preferred_skills || [])]} tone="strong"/>
    <h3 className="card-title spaced">{isRecruiter ? 'Skill gaps' : 'Skills to develop'}</h3>
    <Chips items={ex.skill_gaps || []} tone="gap" empty={isRecruiter ? 'None — every listed skill matched' : 'None — you matched every listed skill'}/>
  </div>;
}

function CheckApplication({ isRecruiter }) {
  const [id, setId] = useState('');
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  async function check(e) {
    e.preventDefault();
    setBusy(true); setError(''); setResult(null);
    try { setResult(await api(`/uploads/${encodeURIComponent(id.trim())}`)); }
    catch (err) { setError(err.status === 404 ? 'No application found with that ID.' : err.message); }
    finally { setBusy(false); }
  }
  return <form className="check-app" onSubmit={check}>
    <div className="side-heading"><FileText size={17}/> {isRecruiter ? 'Look up an application' : 'Check an earlier application'}</div>
    <label className="field"><span>Application ID</span><input value={id} onChange={e => setId(e.target.value)} placeholder="UPL-…" required/></label>
    <button className="btn secondary full" type="submit" disabled={busy}>{busy ? 'Checking…' : 'Check result'}</button>
    <ErrorBox message={error}/>
    {result && <ApplicationResult result={result} isRecruiter={isRecruiter}/>}
  </form>;
}

// ---------------------------------------------------------------- Rankings

function RankingsPage({ auth, initialJobId }) {
  const { jobs, error: jobsError } = useJobOptions();
  const [jobId, setJobId] = useState(initialJobId || '');
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [open, setOpen] = useState(null);
  const [statusFilter, setStatusFilter] = useState('all');
  const [minScore, setMinScore] = useState('');
  const [maxScore, setMaxScore] = useState('');
  const [nameFilter, setNameFilter] = useState('');
  const [sortBy, setSortBy] = useState('score');   // score = high to low (rank order) / score_asc / az / za

  // Default to the first job once the list arrives
  useEffect(() => { if (!jobId && jobs.length) setJobId(jobs[0].job_id); }, [jobs, jobId]);

  const load = useCallback(async (id) => {
    if (!id) return;
    setLoading(true); setError(''); setOpen(null);
    try {
      const data = await api(`/jobs/${encodeURIComponent(id)}/rankings`, { params: { limit: RANKINGS_LIMIT }, token: auth.token });
      setRows(Array.isArray(data) ? data : []);
    } catch (e) {
      if (e.status === 401 || e.status === 403) auth.onAuthError();
      setError(e.message); setRows([]);
    }
    finally { setLoading(false); }
  }, [auth.token]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { load(jobId); }, [jobId, load]);

  async function setStatus(candidateId, status) {
    setError('');
    try {
      await api(`/jobs/${encodeURIComponent(jobId)}/rankings/${encodeURIComponent(candidateId)}/status`, { method: 'PATCH', json: { status }, token: auth.token });
      setRows(rs => rs.map(r => r.candidate_id === candidateId ? { ...r, status } : r));
    } catch (e) {
      if (e.status === 401 || e.status === 403) auth.onAuthError();
      setError(e.message);
    }
  }

  const job = jobs.find(j => j.job_id === jobId);
  const counts = rows.reduce((acc, r) => { const s = r.status || 'new'; acc[s] = (acc[s] || 0) + 1; return acc; }, {});
  const min = minScore === '' ? null : Number(minScore);
  const max = maxScore === '' ? null : Number(maxScore);
  const name = nameFilter.trim().toLowerCase();
  const matching = rows.filter(r => (statusFilter === 'all' || (r.status || 'new') === statusFilter)
    && (min === null || Number(r.overall_score) >= min)
    && (max === null || Number(r.overall_score) <= max)
    && (!name || `${r.candidate_name} ${r.candidate_id}`.toLowerCase().includes(name)));
  // Rank numbers always come from the score; sorting by name only changes the order shown
  const shown = sortBy === 'score' ? matching
    : sortBy === 'score_asc' ? [...matching].reverse()
    : sortByName(matching, r => r.candidate_name, sortBy === 'za' ? -1 : 1);
  const filtering = statusFilter !== 'all' || min !== null || max !== null || name;

  return <>
    <PageHeading eyebrow="MATCH ANALYSIS" title="Candidate Rankings" description="Candidates ranked for a job, with the score breakdown and the reasons behind each score. Shortlist or reject candidates as you review them."/>
    <div className="card toolbar">
      <label className="field grow"><span>Job</span>
        <select value={jobId} onChange={e => setJobId(e.target.value)}>
          {!jobs.length && <option value="">{jobsError ? 'Could not load jobs' : 'Loading jobs…'}</option>}
          {jobs.map(j => <option key={j.job_id} value={j.job_id}>{j.title} ({j.job_id})</option>)}
        </select>
      </label>
      <button className="btn secondary" onClick={() => load(jobId)} disabled={loading || !jobId}><RefreshCw size={14}/> Refresh</button>
    </div>
    {jobId && <BatchRanker key={jobId} jobId={jobId} auth={auth} onDone={() => load(jobId)}/>}
    <ErrorBox message={error}/>

    <div className="card toolbar filters">
      <div className="status-tabs" role="tablist" aria-label="Filter by status">
        {['all', 'new', 'shortlisted', 'rejected'].map(s => <button key={s} type="button" role="tab" aria-selected={statusFilter === s}
          className={`status-tab ${statusFilter === s ? 'active' : ''}`} onClick={() => setStatusFilter(s)}>
          {s === 'all' ? 'All' : STATUS_LABELS[s]} <small>{s === 'all' ? rows.length : (counts[s] || 0)}</small></button>)}
      </div>
      <label className="field small-field"><span>Minimum Score</span>
        <input type="number" min="0" max="100" step="5" value={minScore} onChange={e => setMinScore(e.target.value)} placeholder="Any"/></label>
      <label className="field small-field"><span>Maximum Score</span>
        <input type="number" min="0" max="100" step="5" value={maxScore} onChange={e => setMaxScore(e.target.value)} placeholder="Any"/></label>
      <label className="field grow"><span>Find in Results</span>
        <span className="search-input"><Search size={15}/><input type="search" value={nameFilter} onChange={e => setNameFilter(e.target.value)} placeholder="Candidate name or ID"/></span></label>
      <label className="field sort-field"><span>Sort By</span>
        <select value={sortBy} onChange={e => setSortBy(e.target.value)}>
          <option value="score">Score ↓</option>
          <option value="score_asc">Score ↑</option>
          <option value="az">Name A → Z</option>
          <option value="za">Name Z → A</option>
        </select>
      </label>
    </div>

    <div className="card table-card">
      <div className="table-head rank-cols"><span>RANK</span><span>CANDIDATE</span><span>OVERALL</span><span>REQUIRED SKILLS</span><span>STATUS</span><span/></div>
      {loading ? <Loading text="Loading rankings…"/> : rows.length === 0
        ? <div className="empty-row">{jobId ? `No ranking results yet for ${job ? job.title : 'this job'}. Use “Rank Candidates” above to score them.` : 'Choose a job.'}</div>
        : shown.length === 0 ? <div className="empty-row">No ranked candidates match these filters.</div>
        : shown.map(r => <React.Fragment key={r.candidate_id}>
            <button className={`table-row rank-cols ${open === r.candidate_id ? 'open' : ''}`} onClick={() => setOpen(open === r.candidate_id ? null : r.candidate_id)}>
              <span className="rank-no">#{r.rank}</span>
              <span><b>{r.candidate_name}</b><small>{r.candidate_id}{r.uploaded_at && ` · Uploaded ${fmtDateTime(r.uploaded_at)}`}</small></span>
              <span className="score-cell"><b>{fmt(r.overall_score)}</b><ScoreBar value={r.overall_score}/></span>
              <span>{fmt(r.score_breakdown?.required_skills)}%</span>
              <span><StatusBadge status={r.status}/></span>
              <span className="row-arrow"><ChevronDown size={16}/></span>
            </button>
            {open === r.candidate_id && <RankingDetail r={r} onStatus={s => setStatus(r.candidate_id, s)}/>}
          </React.Fragment>)}
    </div>
    {!loading && rows.length > 0 && <p className="muted-text table-foot">Showing {shown.length} of {rows.length} ranked candidates{filtering ? ' (filtered)' : ''}{rows.length >= RANKINGS_LIMIT ? `, top ${RANKINGS_LIMIT} by score` : ''}.</p>}
  </>;
}

function StatusBadge({ status }) {
  const s = status || 'new';
  return <span className={`status-badge ${s}`}>{STATUS_LABELS[s] || s}</span>;
}

// Scores candidates for one job a batch at a time, with a progress bar and a Stop button.
function BatchRanker({ jobId, auth, onDone }) {
  const [scope, setScope] = useState('unranked');
  const [unranked, setUnranked] = useState(null);
  const [maxCount, setMaxCount] = useState('');   // blank = no limit
  const [progress, setProgress] = useState(null);   // { done, total, failed, running, message }
  const stopRef = useRef(false);

  const countUnranked = useCallback(() => {
    api('/candidates/ids', { params: { unranked_for: jobId }, token: auth.token })
      .then(d => setUnranked(d.total)).catch(() => setUnranked(null));
  }, [jobId, auth.token]);
  useEffect(() => { countUnranked(); }, [countUnranked]);

  async function run() {
    stopRef.current = false;
    setProgress({ done: 0, total: 0, failed: 0, running: true, message: 'Finding candidates…' });
    let ids;
    try {
      const d = await api('/candidates/ids', { params: scope === 'unranked' ? { unranked_for: jobId } : {}, token: auth.token });
      ids = d.candidate_ids || [];
    } catch (e) {
      if (e.status === 401 || e.status === 403) auth.onAuthError();
      setProgress({ done: 0, total: 0, failed: 0, running: false, message: e.message, error: true });
      return;
    }
    if (!ids.length) { setProgress({ done: 0, total: 0, failed: 0, running: false, message: 'Every candidate is already ranked for this job.' }); return; }
    const cap = parseInt(maxCount, 10);
    if (cap > 0) ids = ids.slice(0, cap);   // rank only this many, then stop on its own

    let done = 0, failed = 0, lastError = '';
    for (let i = 0; i < ids.length; i += RANK_BATCH_SIZE) {
      if (stopRef.current) break;
      const batch = ids.slice(i, i + RANK_BATCH_SIZE);
      setProgress({ done, total: ids.length, failed, running: true, message: `Scoring candidates ${i + 1}–${i + batch.length} of ${ids.length}…` });
      let ok = false;
      for (let attempt = 0; attempt < 2 && !ok; attempt++) {   // one retry: the first request can hit a sleeping server
        try {
          await api(`/jobs/${encodeURIComponent(jobId)}/rank`, { method: 'POST', json: { candidate_ids: batch }, params: { limit: 1 }, token: auth.token });
          ok = true;
        } catch (e) {
          if (e.status === 401 || e.status === 403) { auth.onAuthError(); stopRef.current = true; lastError = e.message; break; }
          lastError = e.message;
          if (attempt === 0) await new Promise(r => setTimeout(r, 2000));
        }
      }
      done += batch.length;
      if (!ok) failed += batch.length;
      await new Promise(r => setTimeout(r, RANK_BATCH_PAUSE_MS));
    }
    const stopped = stopRef.current && done < ids.length;
    setProgress({ done, total: ids.length, failed, running: false, error: failed > 0,
      message: `${stopped ? 'Stopped' : 'Finished'}: ${done - failed} of ${ids.length} candidates scored${failed ? `, ${failed} failed (${lastError})` : ''}.` });
    countUnranked();
    onDone();
  }

  const pct = progress?.total ? Math.round((progress.done / progress.total) * 100) : 0;
  return <div className="card batch-ranker">
    <div className="batch-head">
      <div><b>Rank Candidates</b><p className="muted-text">Scores run in batches of {RANK_BATCH_SIZE} so the server stays within its memory limit. Set “How Many” to stop after that many candidates, or stop at any time; finished batches are kept.</p></div>
      <div className="batch-controls">
        <select value={scope} onChange={e => setScope(e.target.value)} disabled={progress?.running} aria-label="Which candidates to rank">
          <option value="unranked">Only unranked candidates{unranked !== null ? ` (${unranked})` : ''}</option>
          <option value="all">All candidates (re-score everyone)</option>
        </select>
        <label className="batch-limit">How Many
          <input type="number" min="1" step="25" value={maxCount} onChange={e => setMaxCount(e.target.value)}
            disabled={progress?.running} placeholder="All" aria-label="How many candidates to rank (blank for all)"/>
        </label>
        {progress?.running
          ? <button className="btn secondary" onClick={() => { stopRef.current = true; }}><Square size={14}/> Stop</button>
          : <button className="btn primary" onClick={run} disabled={scope === 'unranked' && unranked === 0}><Play size={14}/> Rank Candidates</button>}
      </div>
    </div>
    {progress && <div className="batch-progress" aria-live="polite">
      {progress.total > 0 && <div className="progress-track" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct}><div className="progress-fill" style={{ width: `${pct}%` }}/></div>}
      <small className={progress.error ? 'error-text' : 'muted-text'}>{progress.message}{progress.running && progress.total > 0 ? ` ${pct}%` : ''}</small>
    </div>}
  </div>;
}

function RankingDetail({ r, onStatus }) {
  const b = r.score_breakdown || {};
  const parts = [
    ['Required skills', b.required_skills], ['Preferred skills', b.preferred_skills],
    ['Experience', b.experience], ['Education', b.education],
    ['TF-IDF similarity', b.tfidf_similarity], ['Semantic similarity', b.semantic_similarity],
  ];
  const ex = r.explanation || {};
  const status = r.status || 'new';
  return <div className="rank-detail">
    {onStatus && <div className="status-actions">
      <span>Status: <StatusBadge status={status}/></span>
      {status !== 'shortlisted' && <button className="btn primary" onClick={() => onStatus('shortlisted')}><Star size={14}/> Shortlist</button>}
      {status !== 'rejected' && <button className="btn secondary" onClick={() => onStatus('rejected')}><XCircle size={14}/> Reject</button>}
      {status !== 'new' && <button className="btn secondary" onClick={() => onStatus('new')}><RotateCcw size={14}/> Reset to new</button>}
    </div>}
    <div>
      <h3 className="card-title">Score breakdown</h3>
      {parts.map(([label, v]) => <div key={label} className="breakdown-row"><span>{label}</span><ScoreBar value={v}/><b>{fmt(v)}</b></div>)}
      <p className="kv">Resume uploaded: {r.uploaded_at ? fmtDateTime(r.uploaded_at) : 'bulk import (no upload)'}</p>
      <p className="kv">Experience: {fmt(r.candidate_experience)} years ({r.required_experience ? `job asks for ${fmt(r.required_experience)}+` : 'no minimum required for this job'})</p>
    </div>
    <div>
      <h3 className="card-title">Strengths</h3>
      {(ex.strengths || []).length ? <ul className="plain-list">{ex.strengths.map((s, i) => <li key={i}>{s}</li>)}</ul> : <span className="muted-text">None</span>}
      <h3 className="card-title spaced">Matched skills</h3>
      <Chips items={[...(r.matched_required_skills || []), ...(r.matched_preferred_skills || [])]} tone="strong"/>
      <h3 className="card-title spaced">Skill gaps</h3>
      <Chips items={ex.skill_gaps || []} tone="gap"/>
    </div>
  </div>;
}

createRoot(document.getElementById('root')).render(<App />);
