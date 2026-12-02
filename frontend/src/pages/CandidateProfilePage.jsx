import { useEffect, useState } from "react";
import StatusBanner from "../components/StatusBanner";
import LoadingSpinner from "../components/LoadingSpinner";
import { api } from "../services/api";

const EMPTY_FORM = {
  full_name: "",
  email: "",
  summary: "",
  skills: "",
  programming_languages: "",
  education: "",
  experience: "",
  projects: "",
  preferred_roles: "",
  location_preferences: "",
  years_of_experience: 0,
  experience_level: "Entry-Level",
  raw_resume_text: "",
};

function candidateToForm(c) {
  if (!c) return EMPTY_FORM;
  return {
    full_name: c.full_name || "",
    email: c.email || "",
    summary: c.summary || "",
    skills: (c.skills || []).join(", "),
    programming_languages: (c.programming_languages || []).join(", "),
    education: (c.education || []).join("\n"),
    experience: (c.experience || []).join("\n"),
    projects: (c.projects || []).join("\n"),
    preferred_roles: (c.preferred_roles || []).join(", "),
    location_preferences: (c.location_preferences || []).join(", "),
    years_of_experience: c.years_of_experience ?? 0,
    experience_level: c.experience_level || "Entry-Level",
    raw_resume_text: c.raw_resume_text || "",
  };
}

function splitLines(text) {
  return text
    .split(/\n|;/)
    .map((s) => s.trim())
    .filter(Boolean);
}

function splitComma(text) {
  return text
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

export default function CandidateProfilePage({
  candidates,
  activeCandidate,
  activeCandidateId,
  setActiveCandidateId,
  refreshCandidates,
  onHealthRefresh,
}) {
  const [form, setForm] = useState(EMPTY_FORM);
  const [isCreatingNew, setIsCreatingNew] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [banner, setBanner] = useState(null);
  const [parsePreview, setParsePreview] = useState(null);

  useEffect(() => {
    if (!isCreatingNew && activeCandidate) {
      setForm(candidateToForm(activeCandidate));
    } else if (!activeCandidate) {
      setForm(EMPTY_FORM);
    }
  }, [activeCandidate, isCreatingNew]);

  const handleField = (field, value) => {
    setForm((prev) => ({ ...prev, [field]: value }));
  };

  const handleResumeUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setBanner(null);
    try {
      const res = await api.uploadResume(file);
      const p = res.extracted_profile;
      setParsePreview(res);
      setIsCreatingNew(true);
      setForm({
        full_name: p.full_name || "",
        email: p.email || "",
        summary: p.summary || "",
        skills: (p.skills || []).join(", "),
        programming_languages: (p.programming_languages || []).join(", "),
        education: (p.education || []).join("\n"),
        experience: (p.experience || []).join("\n"),
        projects: (p.projects || []).join("\n"),
        preferred_roles: (p.preferred_roles || []).join(", "),
        location_preferences: (p.location_preferences || []).join(", "),
        years_of_experience: p.years_of_experience ?? 0,
        experience_level: p.experience_level || "Entry-Level",
        raw_resume_text: res.raw_resume_text || "",
      });
      setBanner({
        type: res.warning ? "warning" : "success",
        message:
          res.warning ||
          `Extracted structured profile from ${res.filename} (${res.page_count} page(s)) using Gemini. Review and edit fields below before saving.`,
      });
    } catch (err) {
      setBanner({ type: "error", message: err.message });
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSaving(true);
    setBanner(null);
    const payload = {
      full_name: form.full_name.trim(),
      email: form.email.trim(),
      summary: form.summary.trim(),
      skills: splitComma(form.skills),
      programming_languages: splitComma(form.programming_languages),
      education: splitLines(form.education),
      experience: splitLines(form.experience),
      projects: splitLines(form.projects),
      preferred_roles: splitComma(form.preferred_roles),
      location_preferences: splitComma(form.location_preferences),
      years_of_experience: Number(form.years_of_experience) || 0,
      experience_level: form.experience_level,
      raw_resume_text: form.raw_resume_text,
    };

    try {
      let saved;
      if (isCreatingNew || !activeCandidateId) {
        saved = await api.createCandidate(payload);
        setIsCreatingNew(false);
      } else {
        saved = await api.updateCandidate(activeCandidateId, payload);
      }
      await refreshCandidates();
      setActiveCandidateId(saved.candidate_id);
      if (onHealthRefresh) onHealthRefresh();
      setBanner({
        type: "success",
        message: `Profile saved for ${saved.full_name} (${saved.candidate_id}) and profile embedding updated.`,
      });
    } catch (err) {
      setBanner({ type: "error", message: err.message });
    } finally {
      setSaving(false);
    }
  };

  const loadDemoCandidate = () => {
    setIsCreatingNew(true);
    setParsePreview(null);
    setForm({
      full_name: "Aarav Sharma",
      email: "aarav.sharma@example.com",
      summary:
        "Computer Science graduate focused on building Python REST APIs, semantic search pipelines, and React web apps.",
      skills: "FastAPI, SQLAlchemy, FAISS, Sentence Transformers, Pydantic, React, Docker, Pytest, Git",
      programming_languages: "Python, JavaScript, SQL, TypeScript",
      education: "B.Tech in Computer Science & Engineering (2026)",
      experience: "Software Engineering Intern — Built FastAPI microservices and SQLite retrieval prototypes",
      projects: "Semantic Job Matcher using all-MiniLM-L6-v2 and FAISS\nReact Resume Review Dashboard",
      preferred_roles: "Junior AI Application Engineer, Backend Software Engineer, AI Product Engineer",
      location_preferences: "Remote, Bengaluru",
      years_of_experience: 0.5,
      experience_level: "Entry-Level",
      raw_resume_text: "",
    });
    setBanner({
      type: "info",
      message: "Loaded a sample candidate draft into the editor. Click 'Save Profile' to persist it.",
    });
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Candidate Profile &amp; PDF Resume Upload</h1>
          <p className="page-subtitle">
            Upload a PDF resume to extract structured fields with Pydantic validation, review and
            edit them before saving, or switch between isolated candidate profiles.
          </p>
        </div>
        <div className="btn-row">
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => {
              setIsCreatingNew(true);
              setForm(EMPTY_FORM);
              setParsePreview(null);
            }}
          >
            + New Candidate
          </button>
          <button type="button" className="btn btn-secondary" onClick={loadDemoCandidate}>
            Fill Sample Profile
          </button>
        </div>
      </div>

      {banner && <StatusBanner type={banner.type} message={banner.message} />}

      <div className="grid-2" style={{ marginBottom: "18px" }}>
        <div className="card">
          <h3 className="card-title">Active Candidate Selector</h3>
          {candidates.length === 0 ? (
            <p style={{ margin: 0, color: "var(--text-muted)", fontSize: "0.9rem" }}>
              No saved candidates yet. Create one below or upload a PDF resume.
            </p>
          ) : (
            <div className="form-group">
              <label htmlFor="candidate-select">Select Profile (isolated memory &amp; rankings)</label>
              <select
                id="candidate-select"
                value={isCreatingNew ? "" : activeCandidateId}
                onChange={(e) => {
                  setIsCreatingNew(false);
                  setActiveCandidateId(e.target.value);
                }}
              >
                {isCreatingNew && <option value="">-- Creating New Candidate --</option>}
                {candidates.map((c) => (
                  <option key={c.candidate_id} value={c.candidate_id}>
                    {c.full_name} ({c.experience_level}) — {c.candidate_id}
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>

        <div className="card">
          <h3 className="card-title">Upload PDF Resume</h3>
          <p style={{ margin: "0 0 10px", fontSize: "0.86rem", color: "var(--text-muted)" }}>
            Max 5 MB selectable-text PDF. Extracted fields populate the review form below before
            saving.
          </p>
          <input
            type="file"
            accept=".pdf,application/pdf"
            onChange={handleResumeUpload}
            disabled={uploading}
          />
          {uploading && <LoadingSpinner label="Extracting text and parsing structured profile..." />}
        </div>
      </div>

      {parsePreview && (
        <div className="card" style={{ marginBottom: "18px" }}>
          <h3 className="card-title">
            Extracted Resume Preview ({parsePreview.extraction_method})
          </h3>
          <pre
            style={{
              margin: 0,
              padding: "12px",
              background: "var(--surface-subtle)",
              borderRadius: "8px",
              fontSize: "0.82rem",
              whiteSpace: "pre-wrap",
              maxHeight: "180px",
              overflowY: "auto",
            }}
          >
            {parsePreview.raw_text_preview}
          </pre>
        </div>
      )}

      <form className="card" onSubmit={handleSubmit}>
        <h3 className="card-title">
          {isCreatingNew || !activeCandidateId ? "Create Candidate Profile" : "Edit Saved Candidate Profile"}
        </h3>
        <div className="form-grid" style={{ marginTop: "14px" }}>
          <div className="form-group">
            <label htmlFor="full_name">Full Name *</label>
            <input
              id="full_name"
              type="text"
              required
              value={form.full_name}
              onChange={(e) => handleField("full_name", e.target.value)}
              placeholder="e.g. Aarav Sharma"
            />
          </div>
          <div className="form-group">
            <label htmlFor="email">Email</label>
            <input
              id="email"
              type="email"
              value={form.email}
              onChange={(e) => handleField("email", e.target.value)}
              placeholder="e.g. aarav@example.com"
            />
          </div>
          <div className="form-group">
            <label htmlFor="experience_level">Experience Level</label>
            <select
              id="experience_level"
              value={form.experience_level}
              onChange={(e) => handleField("experience_level", e.target.value)}
            >
              <option value="Internship">Internship</option>
              <option value="Entry-Level">Entry-Level</option>
              <option value="Mid-Level">Mid-Level</option>
              <option value="Senior">Senior</option>
              <option value="Lead">Lead</option>
            </select>
          </div>
          <div className="form-group">
            <label htmlFor="years_of_experience">Years of Experience</label>
            <input
              id="years_of_experience"
              type="number"
              min="0"
              max="60"
              step="0.5"
              value={form.years_of_experience}
              onChange={(e) => handleField("years_of_experience", e.target.value)}
            />
          </div>
          <div className="form-group full">
            <label htmlFor="summary">Professional Summary</label>
            <textarea
              id="summary"
              value={form.summary}
              onChange={(e) => handleField("summary", e.target.value)}
              placeholder="Brief overview of your engineering focus and strengths"
            />
          </div>
          <div className="form-group">
            <label htmlFor="skills">Skills (comma-separated)</label>
            <input
              id="skills"
              type="text"
              value={form.skills}
              onChange={(e) => handleField("skills", e.target.value)}
              placeholder="FastAPI, React, FAISS, Docker, Pytest"
            />
          </div>
          <div className="form-group">
            <label htmlFor="programming_languages">Programming Languages (comma-separated)</label>
            <input
              id="programming_languages"
              type="text"
              value={form.programming_languages}
              onChange={(e) => handleField("programming_languages", e.target.value)}
              placeholder="Python, JavaScript, TypeScript, SQL"
            />
          </div>
          <div className="form-group">
            <label htmlFor="preferred_roles">Preferred Job Roles (comma-separated)</label>
            <input
              id="preferred_roles"
              type="text"
              value={form.preferred_roles}
              onChange={(e) => handleField("preferred_roles", e.target.value)}
              placeholder="AI Engineer, Backend Engineer"
            />
          </div>
          <div className="form-group">
            <label htmlFor="location_preferences">Location Preferences (comma-separated)</label>
            <input
              id="location_preferences"
              type="text"
              value={form.location_preferences}
              onChange={(e) => handleField("location_preferences", e.target.value)}
              placeholder="Remote, Bengaluru, San Francisco"
            />
          </div>
          <div className="form-group">
            <label htmlFor="education">Education (one per line)</label>
            <textarea
              id="education"
              value={form.education}
              onChange={(e) => handleField("education", e.target.value)}
              placeholder="B.Tech Computer Science, 2026"
            />
          </div>
          <div className="form-group">
            <label htmlFor="experience">Experience (one per line)</label>
            <textarea
              id="experience"
              value={form.experience}
              onChange={(e) => handleField("experience", e.target.value)}
              placeholder="Software Engineering Intern at ..."
            />
          </div>
          <div className="form-group full">
            <label htmlFor="projects">Projects (one per line)</label>
            <textarea
              id="projects"
              value={form.projects}
              onChange={(e) => handleField("projects", e.target.value)}
              placeholder="Semantic Job Search Engine with FAISS"
            />
          </div>
        </div>

        <div style={{ marginTop: "18px", display: "flex", gap: "12px", justifyContent: "flex-end" }}>
          <button type="submit" className="btn btn-primary" disabled={saving}>
            {saving ? "Saving & Generating Embedding..." : "Save Profile"}
          </button>
        </div>
      </form>
    </div>
  );
}
