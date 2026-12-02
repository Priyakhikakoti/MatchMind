import { Link } from "react-router-dom";

export default function LandingPage({ health, activeCandidate }) {
  return (
    <div>
      <section className="hero">
        <span className="pill accent">Explainable AI Recruitment Engineering Project</span>
        <h1>MatchMind AI — Intelligent Job Matching &amp; Recruitment Assistant</h1>
        <p>
          Understand candidate resumes with Pydantic-validated structured extraction, search job
          descriptions by meaning using local Sentence Transformer embeddings and FAISS, rank
          matches with transparent signals, and explore recommendations with a tool-calling Gemini
          assistant.
        </p>
        <div className="btn-row">
          <Link to="/profile" className="btn btn-primary">
            {activeCandidate ? "Edit Candidate Profile" : "Create Candidate Profile & Upload Resume"}
          </Link>
          <Link to="/search" className="btn btn-secondary">
            Try Semantic vs Keyword Search
          </Link>
          <Link to="/assistant" className="btn btn-secondary">
            Open AI Assistant
          </Link>
        </div>
      </section>

      {health && (
        <div className="grid-4" style={{ marginBottom: "24px" }}>
          <div className="card">
            <div className="stat-label">Seeded Sample Jobs</div>
            <div className="stat-value">{health.sample_jobs_total}</div>
            <div style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
              Clearly labeled demo listings
            </div>
          </div>
          <div className="card">
            <div className="stat-label">FAISS Vector Index</div>
            <div className="stat-value">{health.faiss_index_size}</div>
            <div style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
              384-d all-MiniLM-L6-v2 vectors
            </div>
          </div>
          <div className="card">
            <div className="stat-label">Saved Candidates</div>
            <div className="stat-value">{health.candidates_total}</div>
            <div style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
              Stored locally in SQLite
            </div>
          </div>
          <div className="card">
            <div className="stat-label">Gemini LLM Status</div>
            <div className="stat-value" style={{ fontSize: "1.2rem", marginTop: "10px" }}>
              {health.gemini_configured ? "Connected" : "Local Fallback"}
            </div>
            <div style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
              Search &amp; ranking work offline too
            </div>
          </div>
        </div>
      )}

      <div className="grid-3">
        <div className="card">
          <h3 className="card-title">1. Resume Parsing &amp; Structured Profiles</h3>
          <p style={{ margin: 0, color: "var(--text-muted)", fontSize: "0.9rem" }}>
            Upload a PDF resume, extract raw text via <code>pypdf</code>, parse skills and
            experience into a strict Pydantic schema, and review/edit before saving to SQLite.
          </p>
        </div>
        <div className="card">
          <h3 className="card-title">2. Semantic Retrieval &amp; Multi-Signal Ranking</h3>
          <p style={{ margin: 0, color: "var(--text-muted)", fontSize: "0.9rem" }}>
            Compare dense cosine similarity via FAISS against a lexical keyword baseline, then rank
            roles using configurable weights for semantic fit, skills overlap, experience, and
            location.
          </p>
        </div>
        <div className="card">
          <h3 className="card-title">3. Tool-Calling Agent &amp; Evaluation</h3>
          <p style={{ margin: 0, color: "var(--text-muted)", fontSize: "0.9rem" }}>
            Gemini calls allowlisted backend tools with validated arguments, remembers preferences in
            candidate-isolated memory, and is benchmarked with Precision@K, Recall@K, and NDCG@K.
          </p>
        </div>
      </div>
    </div>
  );
}
