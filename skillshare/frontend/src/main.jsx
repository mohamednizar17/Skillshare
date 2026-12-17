import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "bootstrap/dist/css/bootstrap.min.css";

async function api(path, method = "GET", body) {
  const token = sessionStorage.getItem("token");
  const res = await fetch("/api/" + path, { method, headers: { "Content-Type": "application/json", ...(token && { Authorization: "Token " + token }) }, body: body && JSON.stringify(body) });
  const data = res.status === 204 ? null : await res.json().catch(() => ({ detail: "Server error. Is Django running?" }));
  if (!res.ok) throw new Error(Object.values(data).flat().join(" "));
  return data;
}

function Form({ fields, initial = {}, label, onSave }) {
  const [v, set] = useState(initial);
  return <form className="row g-2 mb-3" onSubmit={async e => { e.preventDefault(); if (await onSave(v)) set(initial); }}>
    {fields.map(([name, text, type, optional]) => <div className="col-md" key={name}>
      {Array.isArray(type)
        ? <select className="form-select" aria-label={text} required value={v[name] || ""} onChange={e => set({ ...v, [name]: e.target.value })}><option value="">{text}</option>{type.map(o => <option key={o}>{o}</option>)}</select>
        : <input className="form-control" aria-label={text} placeholder={text} type={type || "text"} required={!optional} value={v[name] || ""} onChange={e => set({ ...v, [name]: e.target.value })} />}
    </div>)}
    <div className="col-md-auto"><button className="btn btn-success w-100">{label}</button></div>
  </form>;
}

const levels = ["Beginner", "Intermediate", "Expert"];
const skillFields = [["title", "Skill"], ["category", "Category"], ["level", "Level", levels], ["description", "Description"]];
const Card = ({ title, sub, children }) => <div className="card mb-2"><div className="card-body"><h5>{title}</h5><p className="text-muted mb-2">{sub}</p>{children}</div></div>;

function App() {
  const [me, setMe] = useState(null), [tab, setTab] = useState("Dashboard"), [error, setError] = useState("");
  const [data, setData] = useState({ skills: [], requests: [], messages: [] });
  const [q, setQ] = useState(""), [level, setLevel] = useState(""), [edit, setEdit] = useState(null), [to, setTo] = useState(null);

  const run = async fn => { try { setError(""); await fn(); return true; } catch (e) { setError(e.message); return false; } };
  const load = () => run(async () => {
    const user = await api("me/");
    const [skills, requests, messages, stats] = await Promise.all([api(`skills/?q=${encodeURIComponent(q)}&level=${level}`), api("requests/"), api("messages/"), user.is_staff ? api("stats/") : null]);
    setMe(user); setData({ skills, requests, messages, stats });
  });
  const act = (path, method, body) => run(async () => { await api(path, method, body); await load(); });
  useEffect(() => { if (sessionStorage.getItem("token")) load(); }, [q, level]);
  const alert = error && <div className="alert alert-danger" role="alert">{error}</div>;

  const signIn = v => run(async () => { sessionStorage.setItem("token", (await api("login/", "POST", v)).token); await load(); });
  if (!me) return <main className="container py-5" style={{ maxWidth: 800 }}>
    <h1>SkillShare</h1><p>Teach what you know. Learn from people nearby.</p>{alert}
    <h4>Log in</h4><Form label="Log in" fields={[["username", "Username"], ["password", "Password", "password"]]} onSave={signIn} />
    <h4>Create account</h4><Form label="Register" fields={[["username", "Username"], ["email", "Email", "email"], ["password", "Password", "password"]]} onSave={async v => (await run(() => api("register/", "POST", v))) && signIn(v)} />
  </main>;

  const mine = data.skills.filter(s => s.owner === me.user);
  const skill = s => <Card key={s.id} title={s.title} sub={`${s.category}, ${s.level}, by ${s.owner_name} ${s.location && "in " + s.location}`}>
    <p>{s.description}</p>
    {s.owner === me.user || me.is_staff ? <>
      <button className="btn btn-sm btn-outline-primary me-2" onClick={() => { setEdit(s); setTab("Dashboard"); }}>Edit</button>
      <button className="btn btn-sm btn-outline-danger" onClick={() => act(`skills/${s.id}/`, "DELETE")}>Delete</button></>
      : <Form label="Request exchange" fields={[["note", "What can you offer in return?"]]} onSave={v => act("requests/", "POST", { ...v, skill: s.id })} />}
  </Card>;

  return <>
    <nav className="navbar navbar-dark bg-success"><div className="container"><span className="navbar-brand">SkillShare</span>
      <button className="btn btn-outline-light btn-sm" onClick={async () => { await act("me/", "DELETE"); sessionStorage.clear(); location.reload(); }}>Log out {me.username}</button></div></nav>
    <main className="container py-3">
      <ul className="nav nav-pills mb-3">{["Dashboard", "Browse", "Requests", "Messages", "Profile", ...(me.is_staff ? ["Admin"] : [])].map(t => <li key={t}><button className={"nav-link " + (t === tab ? "active" : "")} onClick={() => setTab(t)}>{t}</button></li>)}</ul>
      {alert}
      {tab === "Dashboard" && <>
        <h4>{edit ? "Edit skill" : "Add a skill"}</h4>
        <Form key={edit?.id || "new"} fields={skillFields} initial={edit || {}} label={edit ? "Save changes" : "Add skill"} onSave={async v => { const ok = await act(edit ? `skills/${edit.id}/` : "skills/", edit ? "PUT" : "POST", v); if (ok) setEdit(null); return ok; }} />
        <p>{data.requests.filter(r => r.status === "pending").length} pending requests, {data.messages.length} messages</p>
        <h4>My skills</h4>{mine.length ? mine.map(skill) : <p>No skills to show. Add one above, or clear the search on Browse.</p>}</>}
      {tab === "Browse" && <>
        <div className="row g-2 mb-3"><div className="col-8"><input className="form-control" placeholder="Search skill, category or location" value={q} onChange={e => setQ(e.target.value)} /></div>
          <div className="col-4"><select className="form-select" value={level} onChange={e => setLevel(e.target.value)}><option value="">All levels</option>{levels.map(l => <option key={l}>{l}</option>)}</select></div></div>
        {data.skills.map(skill)}</>}
      {tab === "Requests" && (data.requests.length ? data.requests.map(r => { const incoming = r.owner === me.user; const other = incoming ? [r.sender, r.sender_name] : [r.owner, r.owner_name];
        return <Card key={r.id} title={r.skill_title} sub={`${incoming ? "From" : "To"} ${other[1]}: ${r.status}`}><p>{r.note}</p>
          {incoming && r.status === "pending" && ["accepted", "rejected"].map(st => <button key={st} className="btn btn-sm btn-outline-success me-2" onClick={() => act(`requests/${r.id}/`, "PATCH", { status: st })}>{st === "accepted" ? "Accept" : "Reject"}</button>)}
          {!incoming && <button className="btn btn-sm btn-outline-danger me-2" onClick={() => act(`requests/${r.id}/`, "DELETE")}>Cancel</button>}
          <button className="btn btn-sm btn-primary" onClick={() => { setTo(other); setTab("Messages"); }}>Message</button></Card>; }) : <p>No requests yet. Find a skill on Browse.</p>)}
      {tab === "Messages" && <>
        <button className="btn btn-sm btn-outline-secondary mb-2" onClick={load}>Refresh</button>
        {data.messages.map(m => <Card key={m.id} sub={`${m.sender_name} to ${m.receiver_name}`}><p>{m.body}</p>
          <button className="btn btn-sm btn-link" onClick={() => m.sender === me.user ? act(`messages/${m.id}/`, "DELETE") : setTo([m.sender, m.sender_name])}>{m.sender === me.user ? "Delete" : "Reply"}</button></Card>)}
        {to ? <Form label={"Send to " + to[1]} fields={[["body", "Message"]]} onSave={v => act("messages/", "POST", { ...v, receiver: to[0] })} /> : <p>Choose Reply, or Message on a request.</p>}</>}
      {tab === "Profile" && <Form label="Save profile" initial={me} fields={[["location", "Location", "text", true], ["bio", "Bio", "text", true]]} onSave={async v => { await act("me/", "PATCH", v); return false; }} />}
      {tab === "Admin" && data.stats && <>{Object.entries(data.stats).map(([k, v]) => <Card key={k} title={v} sub={"Total " + k} />)}<a href="http://127.0.0.1:8000/admin/">Manage all records in Django admin</a></>}
    </main></>;
}
createRoot(document.getElementById("root")).render(<App />);
