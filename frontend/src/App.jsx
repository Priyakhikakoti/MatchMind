import { useCallback, useEffect, useState } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import Navbar from "./components/Navbar";
import { useCandidate } from "./hooks/useCandidate";
import AssistantChatPage from "./pages/AssistantChatPage";
import CandidateProfilePage from "./pages/CandidateProfilePage";
import EvaluationPage from "./pages/EvaluationPage";
import JobDetailPage from "./pages/JobDetailPage";
import JobSearchPage from "./pages/JobSearchPage";
import LandingPage from "./pages/LandingPage";
import RecommendedJobsPage from "./pages/RecommendedJobsPage";
import { api } from "./services/api";

export default function App() {
  const [health, setHealth] = useState(null);
  const candidateState = useCandidate();

  const refreshHealth = useCallback(async () => {
    try {
      const data = await api.getHealth();
      setHealth(data);
    } catch {
      setHealth(null);
    }
  }, []);

  useEffect(() => {
    refreshHealth();
  }, [refreshHealth]);

  return (
    <BrowserRouter>
      <div className="app-shell">
        <Navbar health={health} activeCandidate={candidateState.activeCandidate} />
        <main className="container">
          <Routes>
            <Route
              path="/"
              element={
                <LandingPage health={health} activeCandidate={candidateState.activeCandidate} />
              }
            />
            <Route
              path="/profile"
              element={
                <CandidateProfilePage
                  {...candidateState}
                  onHealthRefresh={refreshHealth}
                />
              }
            />
            <Route
              path="/search"
              element={<JobSearchPage onHealthRefresh={refreshHealth} />}
            />
            <Route
              path="/recommended"
              element={<RecommendedJobsPage activeCandidate={candidateState.activeCandidate} />}
            />
            <Route
              path="/jobs/:jobId"
              element={<JobDetailPage activeCandidate={candidateState.activeCandidate} />}
            />
            <Route
              path="/assistant"
              element={<AssistantChatPage activeCandidate={candidateState.activeCandidate} />}
            />
            <Route path="/evaluation" element={<EvaluationPage />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  );
}
