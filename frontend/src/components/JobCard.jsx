import { Link } from "react-router-dom";

export default function JobCard({
  job,
  score,
  scoreLabel = "Match",
  matchedSkills = [],
  missingSkills = [],
  explanation,
}) {
  return (
    <article className="job-card">
      <div className="job-card-header">
        <div>
          <h3 className="job-title">
            <Link to={`/jobs/${encodeURIComponent(job.job_id)}`}>{job.title}</Link>
          </h3>
          <div className="job-meta">
            <span>{job.company}</span>
            <span>•</span>
            <span>{job.location}</span>
            <span>•</span>
            <span>{job.experience_level}</span>
            <span>•</span>
            <span>{job.employment_type}</span>
          </div>
        </div>
        {typeof score === "number" && (
          <div className="score-badge" title="Relevance score (not a hiring probability)">
            <div>{Math.round(score * 100)}%</div>
            <div style={{ fontSize: "0.7rem", fontWeight: 500 }}>{scoreLabel}</div>
          </div>
        )}
      </div>

      <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center" }}>
        <span className="pill">{job.job_id}</span>
        {job.is_sample_data && (
          <span className="pill warning">Sample Demo Job</span>
        )}
      </div>

      <p style={{ margin: 0, fontSize: "0.9rem", color: "var(--text-muted)" }}>
        {job.description.length > 180
          ? `${job.description.slice(0, 180)}...`
          : job.description}
      </p>

      {explanation && (
        <div style={{ fontSize: "0.84rem", color: "var(--text)", background: "var(--surface-subtle)", padding: "8px 12px", borderRadius: "8px" }}>
          {explanation}
        </div>
      )}

      <div className="skill-tags">
        {(job.required_skills || []).map((skill) => {
          const isMatched = matchedSkills.includes(skill);
          const isMissing = missingSkills.includes(skill);
          const cls = isMatched ? "matched" : isMissing ? "missing" : "";
          return (
            <span key={skill} className={`skill-tag ${cls}`}>
              {isMatched ? "✓ " : isMissing ? "+ " : ""}
              {skill}
            </span>
          );
        })}
      </div>

      <div style={{ display: "flex", justifyContent: "flex-end", marginTop: "auto" }}>
        <Link className="btn btn-secondary btn-sm" to={`/jobs/${encodeURIComponent(job.job_id)}`}>
          View Details &amp; Match Explanation →
        </Link>
      </div>
    </article>
  );
}
