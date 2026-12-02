import { useCallback, useEffect, useState } from "react";
import { api } from "../services/api";

const STORAGE_KEY = "matchmind_active_candidate_id";

export function useCandidate() {
  const [candidates, setCandidates] = useState([]);
  const [activeCandidateId, setActiveCandidateIdState] = useState(
    () => localStorage.getItem(STORAGE_KEY) || ""
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const refreshCandidates = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const list = await api.listCandidates();
      setCandidates(list);
      const savedId = localStorage.getItem(STORAGE_KEY);
      if (savedId && list.some((c) => c.candidate_id === savedId)) {
        setActiveCandidateIdState(savedId);
      } else if (list.length > 0) {
        localStorage.setItem(STORAGE_KEY, list[0].candidate_id);
        setActiveCandidateIdState(list[0].candidate_id);
      } else {
        localStorage.removeItem(STORAGE_KEY);
        setActiveCandidateIdState("");
      }
    } catch (err) {
      setError(err.message || "Failed to load candidates.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshCandidates();
  }, [refreshCandidates]);

  const setActiveCandidateId = (id) => {
    if (id) {
      localStorage.setItem(STORAGE_KEY, id);
    } else {
      localStorage.removeItem(STORAGE_KEY);
    }
    setActiveCandidateIdState(id);
  };

  const activeCandidate =
    candidates.find((c) => c.candidate_id === activeCandidateId) || null;

  return {
    candidates,
    activeCandidate,
    activeCandidateId,
    setActiveCandidateId,
    refreshCandidates,
    loading,
    error,
  };
}
