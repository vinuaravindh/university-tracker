import { Link, NavLink, Route, Routes } from "react-router-dom";
import Dashboard from "./pages/Dashboard";
import UniversityProfilePage from "./pages/UniversityProfile";
import InboxPage from "./pages/Inbox";

export default function App() {
  const navCls = ({ isActive }: { isActive: boolean }) =>
    `px-3 py-1.5 rounded-md text-sm font-medium ${
      isActive ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-200"
    }`;

  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl items-center gap-6 px-4 py-3">
          <Link to="/" className="text-lg font-semibold tracking-tight">
            🎓 UniTrack
          </Link>
          <nav className="flex gap-1">
            <NavLink to="/" end className={navCls}>
              Universities
            </NavLink>
            <NavLink to="/inbox" className={navCls}>
              Review inbox
            </NavLink>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-6">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/universities/:id" element={<UniversityProfilePage />} />
          <Route path="/inbox" element={<InboxPage />} />
        </Routes>
      </main>
    </div>
  );
}
