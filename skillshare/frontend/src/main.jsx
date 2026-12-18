import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "bootstrap/dist/css/bootstrap.min.css";
import "./styles.css";

async function api(path, method = "GET", body) {
  const token = sessionStorage.getItem("token");
  const res = await fetch("/api/" + path, { method, headers: { "Content-Type": "application/json", ...(token && { Authorization: "Token " + token }) }, body: body && JSON.stringify(body) });
  const data = res.status === 204 ? null : await res.json().catch(() => ({ detail: "Server error. Is Django running?" }));
  if (!res.ok) {
    if (res.status === 401 && token) {
      sessionStorage.removeItem("token");
      const expired = new Error("Your session expired. Please sign in again.");
      expired.authExpired = true;
      throw expired;
    }
    throw new Error(data?.error?.message || Object.values(data || {}).flat().map(x => typeof x === "string" ? x : JSON.stringify(x)).join(" "));
  }
  return data;
}

function Form({ fields, initial = {}, label, onSave }) {
  const [v, set] = useState(initial), [saving, setSaving] = useState(false);
  return <form className="row g-2 mb-3" onSubmit={async e => { e.preventDefault(); if (saving) return; setSaving(true); try { if (await onSave(v)) set(initial); } finally { setSaving(false); } }}>
    {fields.map(([name, text, type, optional]) => <div className="col-md" key={name}>
      {Array.isArray(type)
        ? <select className="form-select" aria-label={text} required value={v[name] || ""} onChange={e => set({ ...v, [name]: e.target.value })}><option value="">{text}</option>{type.map(o => <option key={o}>{o}</option>)}</select>
        : <input className="form-control" aria-label={text} placeholder={text} type={type || "text"} required={!optional} value={v[name] || ""} onChange={e => set({ ...v, [name]: e.target.value })} />}
    </div>)}
    <div className="col-md-auto"><button className="btn btn-success w-100" disabled={saving}>{saving ? "Saving…" : label}</button></div>
  </form>;
}

const levels = ["Beginner", "Intermediate", "Expert"];
const categories = ["coding", "languages", "academics", "music", "design", "repairs", "cooking", "fitness", "career", "other"];
const skillFields = [["title", "Skill"], ["category", "Category", categories], ["level", "Level", levels], ["description", "Description"], ["exchange_mode", "Exchange mode", ["swap", "credits", "free", "mentor"]], ["delivery_mode", "Delivery mode", ["in_person", "online", "hybrid"]], ["duration_minutes", "Duration (minutes)", "number"], ["tags", "Tags (comma separated)", "text", true]];
const Card = ({ title, sub, children }) => <div className="card mb-2"><div className="card-body"><h5>{title}</h5><p className="text-muted mb-2">{sub}</p>{children}</div></div>;

function App() {
  const [me, setMe] = useState(null), [tab, setTab] = useState("Dashboard"), [error, setError] = useState(""), [loading, setLoading] = useState(false), [authMode, setAuthMode] = useState("login");
  const [data, setData] = useState({ skills: [], browseSkills: [], requests: [], messages: [], unread: 0, circles: [], events: [], credits: { balance: 0, entries: [] }, reports: [], disputes: [], reviews: [] });
  const [q, setQ] = useState(""), [level, setLevel] = useState(""), [category, setCategory] = useState(""), [mode, setMode] = useState(""), [delivery, setDelivery] = useState(""), [edit, setEdit] = useState(null), [to, setTo] = useState(null);
  const [draft, setDraft] = useState(null);

  const run = async fn => { try { setError(""); await fn(); return true; } catch (e) { if (e.authExpired) setMe(null); setError(e.message); return false; } };
  const load = () => run(async () => {
    setLoading(true);
    try {
      const user = await api("me/");
      const allSkills = api("skills/");
      const filteredSkills = q || level || category || mode || delivery ? api(`skills/?q=${encodeURIComponent(q)}&level=${level}&category=${encodeURIComponent(category)}&mode=${mode}&delivery=${delivery}`) : allSkills;
      const [skills, browseSkills, requests, messages, unread, stats, circles, events, credits, reports, disputes, reviews] = await Promise.all([
        allSkills, filteredSkills, api("requests/"), api("messages/"), api("messages/unread_count/"), user.is_staff ? api("stats/") : null,
        api("circles/"), api("events/"), api("v2/credits/"), api("reports/"), api("disputes/"), api("reviews/"),
      ]);
      setMe(user); setData({ skills, browseSkills, requests, messages, unread: unread.unread, stats, circles, events, credits, reports, disputes, reviews });
    } finally { setLoading(false); }
  });
  const act = (path, method, body) => run(async () => { await api(path, method, body); await load(); });
  useEffect(() => { if (sessionStorage.getItem("token")) load(); }, [q, level, category, mode, delivery]);
  const alert = error && <div className="alert alert-danger" role="alert">{error}</div>;

  const signIn = v => run(async () => { sessionStorage.setItem("token", (await api("login/", "POST", v)).token); await load(); });
  if (!me && loading) return <main className="container py-5 text-center"><div className="spinner-border text-success" role="status"><span className="visually-hidden">Loading account…</span></div></main>;
  if (!me) return <main className="auth-stage">
    <section className="auth-copy">
      <div className="brand-lockup"><span className="brand-mark">S</span><span>SkillShare <span style={{color:"#8f9bb2",fontWeight:500}}> / LOCAL LEARNING</span></span></div>
      <div className="eyebrow" style={{marginTop:54}}>A little knowledge goes a long way</div>
      <h1 className="hero-title">Trade skills.<br/><span>Find your people.</span></h1>
      <p className="hero-description">A more human way to learn nearby. Share what you know, discover something new, and make progress together.</p>
      <div className="hero-orbit" aria-label="Featured skills">
        <div className="orbit-glow" />
        <div className="float-card card-one"><span className="skill-symbol">✳</span><strong>Street photography</strong><small>Learn to see your city differently</small><div className="mini-meta" style={{marginTop:14}}>CREATIVE · 45 MIN</div></div>
        <div className="float-card card-two"><span className="skill-symbol" style={{color:"#c5adff",background:"rgba(168,140,255,.13)"}}>⌘</span><strong>Build with Python</strong><small>From first script to real projects</small><div className="mini-meta" style={{marginTop:14}}>TECH · BEGINNER FRIENDLY</div></div>
      </div>
    </section>
    <section className="auth-panel">
      <div className="eyebrow">YOUR NEXT CHAPTER STARTS HERE</div>
      <h2 style={{marginTop:14}}>{authMode === "login" ? "Welcome back" : "Make something new"}</h2>
      <p className="text-muted">{authMode === "login" ? "Pick up where your curiosity left off." : "Join your neighborhood learning circle."}</p>
      {alert}
      <div className="auth-switch"><button type="button" className={authMode === "login" ? "active" : ""} onClick={() => {setAuthMode("login");setError("");}}>Sign in</button><button type="button" className={authMode === "register" ? "active" : ""} onClick={() => {setAuthMode("register");setError("");}}>Create account</button></div>
      {authMode === "login"
        ? <Form label="Continue" fields={[["username", "Username"], ["password", "Password", "password"]]} onSave={signIn} />
        : <Form label="Create your account" fields={[["username", "Username"], ["email", "Email", "email"], ["password", "Password", "password"]]} onSave={async v => (await run(() => api("register/", "POST", v))) && signIn(v)} />}
      <p className="auth-footnote">Keep it kind, curious, and respectful. Great things happen when neighbors share what they know.</p>
    </section>
  </main>;

  const mine = data.skills.filter(s => s.owner === me.user);
  const skill = s => <Card key={s.id} title={s.title} sub={`${s.category}, ${s.level}, ${s.exchange_mode}, ${s.delivery_mode}, ${s.duration_minutes} min, by ${s.owner_name} ${s.location && "in " + s.location}`}>
    <p>{s.description}</p>
    {s.owner === me.user || me.is_staff ? <>
      <button className="btn btn-sm btn-outline-primary me-2" onClick={() => { setEdit(s); setTab("Dashboard"); }}>Edit</button>
      <button className="btn btn-sm btn-outline-danger" onClick={() => act(`skills/${s.id}/`, "DELETE")}>Delete</button></>
      : <Form label="Request exchange" fields={[["note", "What can you offer in return?"]]} onSave={v => act("requests/", "POST", { ...v, skill: s.id })} />}
  </Card>;

  return <div className="app-shell">
    <nav className="navbar navbar-dark app-header"><div className="container"><span className="navbar-brand"><span className="brand-mark" style={{display:"inline-grid",width:32,height:32,borderRadius:10,marginRight:9,fontSize:15}}>S</span>SkillShare</span>
      <div className="d-flex align-items-center gap-3"><span className="mini-meta d-none d-sm-inline">LEARNING IN YOUR ORBIT</span><button className="btn btn-outline-light btn-sm" onClick={async () => { try { await api("me/", "DELETE"); } finally { sessionStorage.clear(); setMe(null); } }}>Sign out · {me.username}</button></div></div></nav>
    <main className="container app-main">
      <ul className="nav nav-pills app-nav mb-4">{["Dashboard", "Browse", "Requests", "Messages", "Profile", "Credits", "Circles", "Events", "Safety", ...(me.is_staff ? ["Admin"] : [])].map(t => <li key={t}><button className={"nav-link " + (t === tab ? "active" : "")} onClick={() => { setTab(t); if (t === "Messages") run(async () => { await api("messages/mark_read/", "POST"); await load(); }); }}>{t}{t === "Messages" && data.unread > 0 ? ` · ${data.unread}` : ""}</button></li>)}</ul>
      {alert}
      {tab === "Dashboard" && <>
        <section className="dashboard-hero">
          <div className="eyebrow">YOUR LOCAL LEARNING SPACE</div>
          <h1>Good to see you, {me.username}.</h1>
          <p>Every skill you share creates another way for someone nearby to grow. What are you curious about today?</p>
          <div className="stat-row"><div className="stat-chip"><b>{mine.length}</b> shared skills</div><div className="stat-chip"><b>{data.requests.filter(r => r.status === "pending").length}</b> open requests</div><div className="stat-chip"><b>{data.unread}</b> unread messages</div></div>
        </section>
        <h4 className="section-title">{edit ? "Refine your listing" : "Share something you know"}</h4>
        <Form key={edit?.id || (draft ? "draft" : "new")} fields={skillFields} initial={edit || draft || {}} label={edit ? "Save changes" : "Add skill"} onSave={async v => { const ok = await act(edit ? `skills/${edit.id}/` : "skills/", edit ? "PUT" : "POST", v); if (ok) { setEdit(null); setDraft(null); } return ok; }} />
        <Form label="Draft from notes" fields={[["notes", "Describe what you can teach", "text"]]} onSave={async v => { const result = await run(async () => setDraft(await api("v2/ai/draft-skill/", "POST", v))); return result; }} />
        {draft && <p className="text-success">Draft ready for review. Edit the fields above and explicitly choose Add skill to publish.</p>}
        <p>{data.requests.filter(r => r.status === "pending").length} pending requests, {data.unread} unread messages</p>
        <h4 className="section-title">Your skill shelf</h4>{mine.length ? <div className="row g-3">{mine.map(s => <div className="col-lg-6" key={s.id}>{skill(s)}</div>)}</div> : <div className="empty-state">Your first skill listing will live here. Start with something you enjoy teaching.</div>}</>}
      {tab === "Browse" && <>
        <div className="row g-2 mb-3"><div className="col-md-4"><input className="form-control" placeholder="Search skill, category or location" value={q} onChange={e => setQ(e.target.value)} /></div>
          <div className="col-md-2"><select className="form-select" aria-label="Filter by level" value={level} onChange={e => setLevel(e.target.value)}><option value="">All levels</option>{levels.map(l => <option key={l}>{l}</option>)}</select></div>
          <div className="col-md-2"><select className="form-select" aria-label="Filter by category" value={category} onChange={e => setCategory(e.target.value)}><option value="">All categories</option>{categories.map(c => <option key={c}>{c}</option>)}</select></div>
          <div className="col-md-2"><select className="form-select" aria-label="Filter by exchange mode" value={mode} onChange={e => setMode(e.target.value)}><option value="">Any exchange</option>{["swap", "credits", "free", "mentor"].map(v => <option key={v}>{v}</option>)}</select></div>
          <div className="col-md-2"><select className="form-select" aria-label="Filter by delivery" value={delivery} onChange={e => setDelivery(e.target.value)}><option value="">Any format</option>{["in_person", "online", "hybrid"].map(v => <option key={v}>{v}</option>)}</select></div></div>
        {data.browseSkills.length ? <div className="row g-3">{data.browseSkills.map(s => <div className="col-lg-6" key={s.id}>{skill(s)}</div>)}</div> : <div className="empty-state">No matches in this orbit yet. Try another filter or widen your search.</div>}</>}
      {tab === "Requests" && (data.requests.length ? data.requests.map(r => { const incoming = r.owner === me.user; const other = incoming ? [r.sender, r.sender_name] : [r.owner, r.owner_name];
        return <Card key={r.id} title={r.skill_title} sub={`${incoming ? "From" : "To"} ${other[1]}: ${r.status}`}><p>{r.note}</p>
          {incoming && r.status === "pending" && ["accepted", "rejected"].map(st => <button key={st} className="btn btn-sm btn-outline-success me-2" onClick={() => act(`requests/${r.id}/`, "PATCH", { status: st })}>{st === "accepted" ? "Accept" : "Reject"}</button>)}
          {((!incoming && r.status === "pending") || r.status === "accepted" || r.status === "scheduled") && <button className="btn btn-sm btn-outline-danger me-2" onClick={() => act(`requests/${r.id}/cancel/`, "POST", { reason: "Cancelled by participant" })}>Cancel</button>}
          {incoming && r.status === "accepted" && <Form label="Schedule" fields={[["scheduled_for", "Session date and time", "datetime-local"]]} onSave={v => act(`requests/${r.id}/schedule/`, "POST", v)} />}
          {["accepted", "scheduled"].includes(r.status) && <button className="btn btn-sm btn-outline-success me-2" onClick={() => act(`requests/${r.id}/confirm_complete/`, "POST")}>Confirm completed</button>}
          {["accepted", "scheduled", "completed"].includes(r.status) && <button className="btn btn-sm btn-primary" onClick={() => { setTo(other); setTab("Messages"); }}>Message</button>}
          {["accepted", "scheduled", "completed"].includes(r.status) && <Form label="Open dispute" fields={[["reason", "Reason", ["no_show", "unsafe_behavior", "misrepresented_skill", "credit_dispute", "other"]], ["details", "Details", "text", true]]} onSave={v => act("disputes/", "POST", { ...v, request: r.id })} />}
          {r.status === "completed" && !data.reviews.some(review => review.request === r.id && review.reviewer === me.user) && <Form label="Review (1–5)" fields={[["rating", "Rating", "number"], ["comment", "Comment", "text", true]]} onSave={v => act("reviews/", "POST", { ...v, request: r.id })} />}</Card>; }) : <p>No requests yet. Find a skill on Browse.</p>)}
      {tab === "Messages" && <>
        <button className="btn btn-sm btn-outline-secondary mb-2" onClick={load}>Refresh</button>
        {data.messages.length ? data.messages.map(m => <Card key={m.id} sub={`${m.sender_name} to ${m.receiver_name}`}><p>{m.body}</p>
          <button className="btn btn-sm btn-link" onClick={() => m.sender === me.user ? act(`messages/${m.id}/`, "DELETE") : setTo([m.sender, m.sender_name])}>{m.sender === me.user ? "Delete" : "Reply"}</button></Card>) : <p>No messages yet. Start an accepted exchange to coordinate.</p>}
        {to ? <Form label={"Send to " + to[1]} fields={[["body", "Message"]]} onSave={v => act("messages/", "POST", { ...v, receiver: to[0] })} /> : <p>Choose Reply, or Message on a request.</p>}</>}
      {tab === "Profile" && <Form key={me.user} label="Save profile" initial={me} fields={[["city", "City", "text", true], ["area_label", "Neighborhood (not street address)", "text", true], ["geohash_6", "Coarse geohash (optional)", "text", true], ["radius_km", "Approximate radius (km)", "number"], ["location_visibility", "Location visibility", ["area_only", "city_only", "online_only"]], ["bio", "Bio", "text", true]]} onSave={async v => { await act("me/", "PATCH", v); return false; }} />}
      {tab === "Credits" && <><h4>Balance: {data.credits.balance} time credits</h4>{data.credits.entries.map(entry => <Card key={entry.id} title={`${entry.amount} credits · ${entry.entry_type}`} sub={entry.note} />)}</>}
      {tab === "Circles" && <><Form label="Create circle" fields={[["topic", "Topic"], ["area_label", "Area", "text", true], ["starts_at", "Starts at", "datetime-local"], ["capacity", "Capacity", "number"], ["is_online", "Online?", ["true", "false"]]]} onSave={v => act("circles/", "POST", { ...v, is_online: v.is_online === "true" })} />{data.circles.map(circle => <Card key={circle.id} title={circle.topic} sub={`${circle.confirmed_count}/${circle.capacity} members · ${circle.starts_at}`}><button className="btn btn-sm btn-primary me-2" onClick={() => act(`circles/${circle.id}/join/`, "POST")}>Join / waitlist</button><button className="btn btn-sm btn-outline-secondary" onClick={() => act(`circles/${circle.id}/leave/`, "POST")}>Leave</button></Card>)}</>}
      {tab === "Events" && <><Form label="Create event" fields={[["title", "Title"], ["description", "Description", "text", true], ["area_label", "Area", "text", true], ["starts_at", "Starts at", "datetime-local"], ["capacity", "Capacity", "number"]]} onSave={v => act("events/", "POST", v)} />{data.events.map(event => <Card key={event.id} title={event.title} sub={`${event.confirmed_count}/${event.capacity} attendees · ${event.starts_at}`}><p>{event.description}</p><button className="btn btn-sm btn-primary me-2" onClick={() => act(`events/${event.id}/register/`, "POST")}>Register / waitlist</button><button className="btn btn-sm btn-outline-secondary" onClick={() => act(`events/${event.id}/unregister/`, "POST")}>Cancel registration</button></Card>)}</>}
      {tab === "Safety" && <><Form label="Report issue" fields={[["target_type", "Content type", ["user", "skill", "message", "event"]], ["target_id", "Content ID", "number"], ["reason", "Reason", ["spam", "unsafe_behavior", "harassment", "scam", "other"]], ["details", "Details", "text", true]]} onSave={v => act("reports/", "POST", v)} />{data.reports.map(report => <Card key={report.id} title={`${report.reason} · ${report.status}`} sub={report.details} />)}</>}
      {tab === "Admin" && data.stats && <>{Object.entries(data.stats).flatMap(([group, values]) => Object.entries(values).filter(([, value]) => typeof value !== "object").map(([key, value]) => <Card key={`${group}-${key}`} title={value} sub={`${group}: ${key}`} />))}<h4>Open safety reports</h4>{data.reports.map(report => <Card key={report.id} title={`${report.reason} · ${report.status}`} sub={report.details}><button className="btn btn-sm btn-success" onClick={() => act(`reports/${report.id}/`, "PATCH", { status: "resolved", resolution_notes: "Reviewed by staff" })}>Resolve</button></Card>)}<a href="http://127.0.0.1:8000/admin/">Manage all records in Django admin</a></>}
    </main></div>;
}
const root = createRoot(document.getElementById("root"));
root.render(<App />);
// Unmount before Vite replaces the entry module during development.
if (import.meta.hot) import.meta.hot.dispose(() => root.unmount());
