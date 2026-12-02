import { useEffect, useState } from "react";
import LoadingSpinner from "../components/LoadingSpinner";
import StatusBanner from "../components/StatusBanner";
import { api } from "../services/api";

export default function EvaluationPage() {
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");

  const fetchLatest = async () => {
    setLoading(true);
    setError("");
    try {
      const data = await api.getLatestEvaluation();
      setReport(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchLatest();
  }, []);

  const handleRun = async () => {
    setRunning(true);
    setError("");
    try {
      const data = await api.runEvaluation();
      setReport(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setRunning(false);
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Offline Retrieval &amp; Guardrail Evaluation</h1>
          <p className="page-subtitle">
            Reproducible evaluation comparing Semantic Vector Search against Keyword Baseline using
            Precision@{report?.k || 5}, Recall@{report?.k || 5}, NDCG@{report?.k || 5}, Pydantic
            JSON validation, and hallucination checks.
          </p>
        </div>
        <button type="button" className="btn btn-primary" onClick={handleRun} disabled={running}>
          {running ? "Running Evaluation..." : "Re-Run Evaluation"}
        </button>
      </div>

      {error && <StatusBanner type="error" message={error} />}
      {loading && <LoadingSpinner label="Computing retrieval and guardrail metrics..." />}

      {report && !loading && (
        <div>
          <StatusBanner type="info" message={`${report.dataset_name} — ${report.notes}`} />

          <div className="grid-4" style={{ marginBottom: "20px" }}>
            <div className="card">
              <div className="stat-label">Semantic NDCG@{report.k}</div>
              <div className="stat-value">{report.semantic_summary.ndcg_at_k.toFixed(3)}</div>
              <div style={{ fontSize: "0.82rem", color: "var(--success)" }}>
                vs Keyword {report.keyword_summary.ndcg_at_k.toFixed(3)} (
                {report.semantic_vs_keyword_delta.ndcg_at_k_diff >= 0 ? "+" : ""}
                {report.semantic_vs_keyword_delta.ndcg_at_k_diff.toFixed(3)})
              </div>
            </div>
            <div className="card">
              <div className="stat-label">Semantic Recall@{report.k}</div>
              <div className="stat-value">{report.semantic_summary.recall_at_k.toFixed(3)}</div>
              <div style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                vs Keyword {report.keyword_summary.recall_at_k.toFixed(3)}
              </div>
            </div>
            <div className="card">
              <div className="stat-label">Pydantic JSON Compliance</div>
              <div className="stat-value">
                {Math.round(report.structured_output_pass_rate * 100)}%
              </div>
              <div style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                {report.structured_validation_results.length} schema checks
              </div>
            </div>
            <div className="card">
              <div className="stat-label">Hallucination Guard</div>
              <div className="stat-value">
                {Math.round(report.hallucination_guard_pass_rate * 100)}%
              </div>
              <div style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                {report.hallucination_guard_results.length} fabrication checks
              </div>
            </div>
          </div>

          <div className="card" style={{ marginBottom: "18px", overflowX: "auto" }}>
            <h3 className="card-title">Retrieval Comparison by Query</h3>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Case</th>
                  <th>Query</th>
                  <th>Semantic Top-{report.k}</th>
                  <th>Semantic P / R / NDCG</th>
                  <th>Keyword P / R / NDCG</th>
                </tr>
              </thead>
              <tbody>
                {report.retrieval_case_results.map((row) => (
                  <tr key={row.case_id}>
                    <td><strong>{row.case_id}</strong></td>
                    <td>{row.query}</td>
                    <td><code>{row.semantic_top_k_ids.join(", ")}</code></td>
                    <td>
                      {row.semantic_precision_at_k.toFixed(2)} /{" "}
                      {row.semantic_recall_at_k.toFixed(2)} /{" "}
                      <strong>{row.semantic_ndcg_at_k.toFixed(2)}</strong>
                    </td>
                    <td>
                      {row.keyword_precision_at_k.toFixed(2)} /{" "}
                      {row.keyword_recall_at_k.toFixed(2)} /{" "}
                      {row.keyword_ndcg_at_k.toFixed(2)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="grid-2">
            <div className="card">
              <h3 className="card-title">Structured JSON Schema Checks</h3>
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Case</th>
                    <th>Status</th>
                    <th>Detail</th>
                  </tr>
                </thead>
                <tbody>
                  {report.structured_validation_results.map((r) => (
                    <tr key={r.case_id}>
                      <td>{r.case_id}</td>
                      <td>
                        <span className={`pill ${r.passed ? "success" : "warning"}`}>
                          {r.passed ? "PASS" : "FAIL"}
                        </span>
                      </td>
                      <td>{r.detail}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="card">
              <h3 className="card-title">Hallucinated Job ID Detection Checks</h3>
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Case</th>
                    <th>Status</th>
                    <th>Detail</th>
                  </tr>
                </thead>
                <tbody>
                  {report.hallucination_guard_results.map((r) => (
                    <tr key={r.case_id}>
                      <td>{r.case_id}</td>
                      <td>
                        <span className={`pill ${r.passed ? "success" : "warning"}`}>
                          {r.passed ? "PASS" : "FAIL"}
                        </span>
                      </td>
                      <td>{r.detail}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
