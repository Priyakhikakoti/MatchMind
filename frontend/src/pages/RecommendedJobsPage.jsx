import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import JobCard from "../components/JobCard";
import LoadingSpinner from "../components/LoadingSpinner";
import StatusBanner from "../components/StatusBanner";
import { api } from "../services/api";

export default function RecommendedJobsPage({ activeCandidate }) {
  const [weights, setWeights] = useState({
    semantic_weight: 0.45,
    skills_weight: 0.3,
    experience_weight: 0.15,
    location_weight: 0.1,
  });
  const [locationFilter, setLocationFilter] = useState("");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const runRanking = async () => {
    if (!activeCandidate) return;
    setLoading(true);
    setError("");
    try {
      const res = await api.rankJobs({
        candidate_id: activeCandidate.candidate_id,
        top_k: 10,
        location: locationFilter || null,
        weights,
      });
      setData(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (activeCandidate) {
      runRanking();
    }
  }, [activeCandidate?.candidate_id]);

  if (!activeCandidate) {
    return (
      <div className="empty-state">
        <h2>No Active Candidate Profile</h2>
        <p>Create or select a candidate profile first to compute personalized job rankings.</p>
        <Link to="/profile" className="btn btn-primary">
          Go to Profile &amp; Resume
        </Link>
      </div>
    );
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Recommended Jobs for {activeCandidate.full_name}</h1>
          <p className="page-subtitle">
            Multi-signal ranking combining semantic similarity, skills overlap, experience fit, and
            location preferences. Adjust weights below to inspect how rankings respond.
          </p>
        </div>
      </div>

      {error && <StatusBanner type="error" message={error} />}

      <div className="card" style={{ marginBottom: "20px" }}>
        <h3 className="card-title">Configurable Ranking Weights</h3>
        <div className="grid-4" style={{ marginTop: "12px" }}>
          {[
            ["semantic_weight", "Semantic Similarity"],
            ["skills_weight", "Skills Overlap"],
            ["experience_weight", "Experience Fit"],
            ["location_weight", "Location Match"],
          ].map(([key, label]) => (
            <div key={key} className="form-group">
              <label htmlFor={key}>
                {label}: <strong>{weights[key].toFixed(2)}</strong>
              </label>
              <input
                id={key}
                type="range"
                min="0"
                max="1"
                step="0.05"
                value={weights[key]}
                onChange={(e) =>
                  setWeights((prev) => ({ ...prev, [key]: parseFloat(e.target.value) }))
                }
              />
            </div>
          ))}
        </div>

        <div style={{ marginTop: "14px", display: "flex", gap: "12px", alignItems: "flex-end", flexWrap: "wrap" }}>
          <div className="form-group" style={{ minWidth: "240px" }}>
            <label htmlFor="rank-loc">Filter by Location (optional)</label>
            <input
              id="rank-loc"
              type="text"
              value={locationFilter}
              onChange={(e) => setLocationFilter(e.target.value)}
              placeholder="e.g. Remote"
            />
          </div>
          <button type="button" className="btn btn-primary" onClick={runRanking} disabled={loading}>
            {loading ? "Ranking..." : "Recalculate Rankings"}
          </button>
        </div>
      </div>

      {data && <StatusBanner type="info" message={data.disclaimer} />}
      {loading && <LoadingSpinner label="Scoring candidate profile against job embeddings..." />}

      {data && !loading && (
        <div className="grid-2">
          {data.results.length === 0 ? (
            <div className="empty-state">No jobs matched the active location filter.</div>
          ) : (
            data.results.map((item) => (
              <div key={item.job.job_id} style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
                <JobCard
                  job={item.job}
                  score={item.breakdown.final_score}
                  scoreLabel={`#${item.rank} Rank`}
                  matchedSkills={item.matched_skills}
                  missingSkills={item.missing_skills}
                  explanation={
                    `Semantic ${Math.round(item.breakdown.semantic_score * 100)}% • ` +
                    `Skills ${Math.round(item.breakdown.skills_overlap_score * 100)}% • ` +
                    `Experience ${Math.round(item.breakdown.experience_score * 100)}% • ` +
                    `Location ${Math.round(item.breakdown.location_score * 100)}%`
                  }
                />
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
}
