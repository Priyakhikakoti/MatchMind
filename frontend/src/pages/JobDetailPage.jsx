import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import LoadingSpinner from "../components/LoadingSpinner";
import StatusBanner from "../components/StatusBanner";
import { api } from "../services/api";

export default function JobDetailPage({ activeCandidate }) {
  const { jobId } = useParams();
  const [job, setJob] = useState(null);
  const [comparison, setComparison] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setError("");
      try {
        if (activeCandidate) {
          const comp = await api.compareCandidateToJob(
            activeCandidate.candidate_id,
            jobId,
            true
          );
          if (active) {
            setComparison(comp);
            setJob(comp.job);
          }
        } else {
          const jobData = await api.getJob(jobId);
          if (active) setJob(jobData);
        }
      } catch (err) {
        if (active) setError(err.message);
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [jobId, activeCandidate?.candidate_id]);

  if (loading) return <LoadingSpinner label="Loading job details and match signals..." />;
  if (error) return <StatusBanner type="error" message={error} />;
  if (!job) return <div className="empty-state">Job not found.</div>;

  return (
    <div>
      <div style={{ marginBottom: "14px" }}>
        <Link to="/search" className="btn btn-secondary btn-sm">
          ← Back to Search
        </Link>
      </div>

      <div className="card" style={{ marginBottom: "18px" }}>
        <div className="job-card-header">
          <div>
            <div style={{ display: "flex", gap: "8px", alignItems: "center", marginBottom: "8px", flexWrap: "wrap" }}>
              <span className="pill">{job.job_id}</span>
              {job.is_sample_data && <span className="pill warning">Sample Demo Job</span>}
              <span className="pill">{job.employment_type}</span>
            </div>
            <h1 className="page-title" style={{ marginBottom: "4px" }}>
              {job.title}
            </h1>
            <div className="job-meta">
              <strong>{job.company}</strong>
              <span>•</span>
              <span>{job.location}</span>
              <span>•</span>
              <span>{job.experience_level}</span>
              {job.date_posted && (
                <>
                  <span>•</span>
                  <span>Posted {job.date_posted}</span>
                </>
              )}
            </div>
          </div>

          {comparison && (
            <div className="score-badge">
              <div style={{ fontSize: "1.2rem" }}>
                {Math.round(comparison.breakdown.final_score * 100)}%
              </div>
              <div style={{ fontSize: "0.75rem" }}>Relevance</div>
            </div>
          )}
        </div>

        <h3 style={{ marginTop: "20px", marginBottom: "8px", fontSize: "1rem" }}>Description</h3>
        <p style={{ margin: 0, whiteSpace: "pre-wrap", color: "var(--text)" }}>
          {job.description}
        </p>

        <h3 style={{ marginTop: "20px", marginBottom: "8px", fontSize: "1rem" }}>Required Skills</h3>
        <div className="skill-tags">
          {(job.required_skills || []).map((skill) => {
            const matched = comparison?.matched_skills.includes(skill);
            const missing = comparison?.missing_skills.includes(skill);
            return (
              <span key={skill} className={`skill-tag ${matched ? "matched" : missing ? "missing" : ""}`}>
                {matched ? "✓ " : missing ? "+ " : ""}
                {skill}
              </span>
            );
          })}
        </div>
      </div>

      {!activeCandidate ? (
        <div className="banner info">
          Create or select a <Link to="/profile" style={{ textDecoration: "underline" }}>Candidate Profile</Link>{" "}
          to see personalized match breakdown, skill gaps, and AI explanation.
        </div>
      ) : (
        comparison && (
          <div className="card">
            <h2 className="card-title">
              Match Explanation for {comparison.candidate_name}
            </h2>
            <p style={{ margin: "0 0 14px", fontSize: "0.85rem", color: "var(--text-muted)" }}>
              {comparison.disclaimer}
            </p>

            <div className="grid-4" style={{ marginBottom: "18px" }}>
              {[
                ["Semantic Fit", comparison.breakdown.semantic_score],
                ["Skills Overlap", comparison.breakdown.skills_overlap_score],
                ["Experience Fit", comparison.breakdown.experience_score],
                ["Location Match", comparison.breakdown.location_score],
              ].map(([label, val]) => (
                <div key={label} style={{ padding: "12px", background: "var(--surface-subtle)", borderRadius: "10px" }}>
                  <div className="stat-label">{label}</div>
                  <div style={{ fontSize: "1.25rem", fontWeight: 700, margin: "4px 0 6px" }}>
                    {Math.round(val * 100)}%
                  </div>
                  <div className="progress-track">
                    <div className="progress-fill" style={{ width: `${Math.round(val * 100)}%` }} />
                  </div>
                </div>
              ))}
            </div>

            <div className="grid-2" style={{ marginBottom: "14px" }}>
              <div>
                <h4 style={{ margin: "0 0 6px", color: "var(--success)" }}>Matched Skills</h4>
                {comparison.matched_skills.length === 0 ? (
                  <p style={{ margin: 0, fontSize: "0.88rem", color: "var(--text-muted)" }}>None directly matched.</p>
                ) : (
                  <div className="skill-tags">
                    {comparison.matched_skills.map((s) => (
                      <span key={s} className="skill-tag matched">✓ {s}</span>
                    ))}
                  </div>
                )}
              </div>

              <div>
                <h4 style={{ margin: "0 0 6px", color: "var(--warning)" }}>Missing / To Strengthen</h4>
                {comparison.missing_skills.length === 0 ? (
                  <p style={{ margin: 0, fontSize: "0.88rem", color: "var(--text-muted)" }}>No missing listed skills!</p>
                ) : (
                  <div className="skill-tags">
                    {comparison.missing_skills.map((s) => (
                      <span key={s} className="skill-tag missing">+ {s}</span>
                    ))}
                  </div>
                )}
              </div>
            </div>

            <div style={{ fontSize: "0.9rem", color: "var(--text-muted)", marginBottom: "12px" }}>
              <div><strong>Experience:</strong> {comparison.experience_assessment}</div>
              <div><strong>Location:</strong> {comparison.location_assessment}</div>
            </div>

            {comparison.llm_explanation && (
              <div className={`banner ${comparison.llm_available ? "info" : "warning"}`} style={{ marginBottom: 0 }}>
                <strong>Gemini Assessment:</strong> {comparison.llm_explanation}
              </div>
            )}
          </div>
        )
      )}
    </div>
  );
}
