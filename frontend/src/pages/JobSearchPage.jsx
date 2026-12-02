import { useEffect, useState } from "react";
import JobCard from "../components/JobCard";
import LoadingSpinner from "../components/LoadingSpinner";
import StatusBanner from "../components/StatusBanner";
import { api } from "../services/api";

const EXAMPLE_QUERIES = [
  "Build conversational assistants that call APIs and retrieve documents by meaning",
  "Design Python REST microservices with relational database models and unit tests",
  "Create accessible React SaaS interfaces and design systems",
  "Automate Kubernetes deployments and observability alerts",
];

export default function JobSearchPage({ onHealthRefresh }) {
  const [query, setQuery] = useState(EXAMPLE_QUERIES[0]);
  const [location, setLocation] = useState("");
  const [experienceLevel, setExperienceLevel] = useState("");
  const [comparison, setComparison] = useState(null);
  const [allJobs, setAllJobs] = useState([]);
  const [loading, setLoading] = useState(false);
  const [loadingJobs, setLoadingJobs] = useState(true);
  const [error, setError] = useState("");
  const [banner, setBanner] = useState(null);

  const fetchAllJobs = async () => {
    setLoadingJobs(true);
    try {
      const jobs = await api.listJobs();
      setAllJobs(jobs);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingJobs(false);
    }
  };

  useEffect(() => {
    fetchAllJobs();
  }, []);

  const runSearch = async (e) => {
    if (e) e.preventDefault();
    if (!query.trim()) return;
    setLoading(true);
    setError("");
    try {
      const res = await api.compareSearch({
        query: query.trim(),
        top_k: 5,
        location: location || null,
        experience_level: experienceLevel || null,
      });
      setComparison(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleCsvImport = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBanner(null);
    try {
      const res = await api.importJobsCsv(file);
      setBanner({
        type: "success",
        message: `CSV import complete: ${res.imported_count} added, ${res.updated_count} updated, ${res.skipped_count} unchanged, ${res.embeddings_generated} embeddings generated.`,
      });
      await fetchAllJobs();
      if (onHealthRefresh) onHealthRefresh();
    } catch (err) {
      setBanner({ type: "error", message: err.message });
    } finally {
      e.target.value = "";
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">AI Job Search (Semantic vs. Keyword Baseline)</h1>
          <p className="page-subtitle">
            Search jobs using natural language. Compare Sentence Transformer vector retrieval side
            by side with exact lexical keyword matching.
          </p>
        </div>
        <label className="btn btn-secondary" style={{ cursor: "pointer" }}>
          Import Jobs CSV
          <input
            type="file"
            accept=".csv,text/csv"
            onChange={handleCsvImport}
            style={{ display: "none" }}
          />
        </label>
      </div>

      {banner && <StatusBanner type={banner.type} message={banner.message} />}
      {error && <StatusBanner type="error" message={error} />}

      <form className="card" onSubmit={runSearch} style={{ marginBottom: "20px" }}>
        <div className="form-grid">
          <div className="form-group full">
            <label htmlFor="search-query">Natural-Language Search Query</label>
            <input
              id="search-query"
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Describe the kind of engineering work you want..."
            />
          </div>
          <div className="form-group">
            <label htmlFor="filter-loc">Location Filter (optional)</label>
            <input
              id="filter-loc"
              type="text"
              value={location}
              onChange={(e) => setLocation(e.target.value)}
              placeholder="e.g. Remote, Bengaluru, San Francisco"
            />
          </div>
          <div className="form-group">
            <label htmlFor="filter-exp">Experience Level (optional)</label>
            <select
              id="filter-exp"
              value={experienceLevel}
              onChange={(e) => setExperienceLevel(e.target.value)}
            >
              <option value="">All Levels</option>
              <option value="Internship">Internship</option>
              <option value="Entry-Level">Entry-Level</option>
              <option value="Mid-Level">Mid-Level</option>
              <option value="Senior">Senior</option>
            </select>
          </div>
        </div>

        <div style={{ marginTop: "14px", display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "10px", alignItems: "center" }}>
          <div style={{ display: "flex", flexWrap: "wrap", gap: "6px" }}>
            {EXAMPLE_QUERIES.map((q) => (
              <button
                key={q}
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => setQuery(q)}
              >
                {q.slice(0, 38)}...
              </button>
            ))}
          </div>
          <button type="submit" className="btn btn-primary" disabled={loading}>
            {loading ? "Searching..." : "Compare Semantic vs Keyword"}
          </button>
        </div>
      </form>

      {loading && <LoadingSpinner label="Encoding query and searching FAISS index..." />}

      {comparison && !loading && (
        <div>
          <StatusBanner type="info" message={comparison.explanation} />
          <div className="grid-2" style={{ marginBottom: "28px" }}>
            <div>
              <h2 style={{ fontSize: "1.1rem", margin: "0 0 12px" }}>
                Semantic Search (FAISS Cosine Similarity)
              </h2>
              {comparison.semantic_results.length === 0 ? (
                <div className="empty-state">No semantic matches found for these filters.</div>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
                  {comparison.semantic_results.map((item) => (
                    <JobCard
                      key={`sem-${item.job.job_id}`}
                      job={item.job}
                      score={item.score}
                      scoreLabel={`#${item.rank} Cosine`}
                    />
                  ))}
                </div>
              )}
            </div>

            <div>
              <h2 style={{ fontSize: "1.1rem", margin: "0 0 12px" }}>
                Keyword Baseline (Exact Token Overlap)
              </h2>
              {comparison.keyword_results.length === 0 ? (
                <div className="empty-state">
                  No exact keyword overlap matched. Notice how semantic search still retrieves
                  relevant roles!
                </div>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
                  {comparison.keyword_results.map((item) => (
                    <JobCard
                      key={`kw-${item.job.job_id}`}
                      job={item.job}
                      score={item.score}
                      scoreLabel={`#${item.rank} Keyword`}
                      explanation={
                        item.matched_terms.length > 0
                          ? `Matched tokens: ${item.matched_terms.join(", ")}`
                          : null
                      }
                    />
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      <div>
        <h2 style={{ fontSize: "1.15rem", margin: "12px 0" }}>
          All Seeded &amp; Imported Jobs ({allJobs.length})
        </h2>
        {loadingJobs ? (
          <LoadingSpinner label="Loading job catalog..." />
        ) : allJobs.length === 0 ? (
          <div className="empty-state">No jobs in database yet.</div>
        ) : (
          <div className="grid-2">
            {allJobs.map((job) => (
              <JobCard key={job.job_id} job={job} />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
