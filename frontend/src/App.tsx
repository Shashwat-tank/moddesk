import { NavLink, Navigate, Route, Routes } from "react-router-dom";
import { SessionProvider, useSession } from "./session";
import LoginPage from "./pages/Login";
import QueuePage from "./pages/Queue";
import PostsPage from "./pages/Posts";
import PostPage from "./pages/PostView";
import DashboardPage from "./pages/Dashboard";
import ModelsPage from "./pages/Models";
import PlaygroundPage from "./pages/Playground";
import AuditPage from "./pages/Audit";

function Shell() {
  const { me, pending, modelVersion, signOut } = useSession();
  if (!me) return <LoginPage />;
  return (
    <div className="shell">
      <nav className="nav" aria-label="Main">
        <div className="brand"><span className="brand-mark" aria-hidden />ModDesk</div>
        <NavLink to="/queue">Review queue {pending > 0 && <span className="count">{pending}</span>}</NavLink>
        <NavLink to="/posts">All posts</NavLink>
        <NavLink to="/dashboard">Dashboard</NavLink>
        <NavLink to="/models">Models</NavLink>
        <NavLink to="/playground">Try the model</NavLink>
        <NavLink to="/audit">Audit log</NavLink>
        <div className="nav-foot">
          <div>{me.username} <span className="tiny">({me.role})</span></div>
          <div className="tiny" style={{ color: "var(--nav-ink)" }}>Model {modelVersion}</div>
          <button onClick={signOut}>Sign out</button>
        </div>
      </nav>
      <main className="main">
        <Routes>
          <Route path="/" element={<Navigate to="/queue" replace />} />
          <Route path="/queue" element={<QueuePage />} />
          <Route path="/posts" element={<PostsPage />} />
          <Route path="/posts/:id" element={<PostPage />} />
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/models" element={<ModelsPage />} />
          <Route path="/playground" element={<PlaygroundPage />} />
          <Route path="/audit" element={<AuditPage />} />
          <Route path="*" element={<Navigate to="/queue" replace />} />
        </Routes>
      </main>
    </div>
  );
}

export default function App() {
  return <SessionProvider><Shell /></SessionProvider>;
}
