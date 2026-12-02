const API_BASE = import.meta.env.VITE_API_BASE_URL || "";

async function request(path, options = {}) {
  const url = `${API_BASE}${path}`;
  const response = await fetch(url, options);

  if (response.status === 204) {
    return null;
  }

  let data = null;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    data = await response.json();
  } else {
    const text = await response.text();
    data = text ? { detail: text } : null;
  }

  if (!response.ok) {
    const msg = data?.detail || `Request failed with status ${response.status}`;
    throw new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
  }
  return data;
}

export const api = {
  getHealth: () => request("/api/health"),

  // Candidates
  listCandidates: () => request("/api/candidates"),
  getCandidate: (id) => request(`/api/candidates/${encodeURIComponent(id)}`),
  createCandidate: (payload) =>
    request("/api/candidates", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  updateCandidate: (id, payload) =>
    request(`/api/candidates/${encodeURIComponent(id)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  uploadResume: (file) => {
    const formData = new FormData();
    formData.append("file", file);
    return request("/api/candidates/upload-resume", {
      method: "POST",
      body: formData,
    });
  },

  // Jobs
  listJobs: (params = {}) => {
    const qs = new URLSearchParams();
    if (params.location) qs.set("location", params.location);
    if (params.experience_level) qs.set("experience_level", params.experience_level);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request(`/api/jobs${suffix}`);
  },
  getJob: (jobId) => request(`/api/jobs/${encodeURIComponent(jobId)}`),
  createJob: (payload) =>
    request("/api/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  importJobsCsv: (file) => {
    const formData = new FormData();
    formData.append("file", file);
    return request("/api/jobs/import-csv", {
      method: "POST",
      body: formData,
    });
  },

  // Search & Ranking
  compareSearch: (payload) =>
    request("/api/search/compare", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  rankJobs: (payload) =>
    request("/api/search/rank", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  compareCandidateToJob: (candidateId, jobId, includeLlm = true) =>
    request(
      `/api/search/compare-candidate/${encodeURIComponent(candidateId)}/${encodeURIComponent(jobId)}?include_llm_explanation=${includeLlm}`
    ),
  rebuildEmbeddings: () =>
    request("/api/search/embeddings/rebuild", { method: "POST" }),

  // Chat & Memory
  sendChatMessage: (payload) =>
    request("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  listConversations: (candidateId) =>
    request(`/api/chat/conversations?candidate_id=${encodeURIComponent(candidateId)}`),
  getConversation: (conversationId, candidateId) =>
    request(
      `/api/chat/conversations/${encodeURIComponent(conversationId)}?candidate_id=${encodeURIComponent(candidateId)}`
    ),
  deleteConversation: (conversationId, candidateId) =>
    request(
      `/api/chat/conversations/${encodeURIComponent(conversationId)}?candidate_id=${encodeURIComponent(candidateId)}`,
      { method: "DELETE" }
    ),

  // Evaluation
  getLatestEvaluation: () => request("/api/evaluation/latest"),
  runEvaluation: () => request("/api/evaluation/run", { method: "POST" }),
};
