import { NavLink } from "react-router-dom";

export default function Navbar({ health, activeCandidate }) {
  return (
    <header className="navbar">
      <div className="navbar-inner">
        <NavLink to="/" className="brand">
          <span className="brand-mark">M</span>
          <span>MatchMind AI</span>
        </NavLink>

        <nav className="nav-links" aria-label="Main navigation">
          <NavLink to="/" end className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
            Home
          </NavLink>
          <NavLink to="/profile" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
            Profile &amp; Resume
          </NavLink>
          <NavLink to="/search" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
            AI Job Search
          </NavLink>
          <NavLink to="/recommended" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
            Recommended Jobs
          </NavLink>
          <NavLink to="/assistant" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
            AI Assistant
          </NavLink>
          <NavLink to="/evaluation" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
            Evaluation
          </NavLink>
        </nav>

        <div className="nav-status">
          {activeCandidate && (
            <span className="pill accent" title="Active Candidate Profile">
              {activeCandidate.full_name}
            </span>
          )}
          {health ? (
            <span
              className={`pill ${health.gemini_configured ? "success" : "warning"}`}
              title="Google Gemini API status"
            >
              {health.gemini_configured ? "Gemini Ready" : "Local Mode (No API Key)"}
            </span>
          ) : (
            <span className="pill">Connecting...</span>
          )}
        </div>
      </div>
    </header>
  );
}
