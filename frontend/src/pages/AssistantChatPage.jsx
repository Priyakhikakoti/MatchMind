import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import StatusBanner from "../components/StatusBanner";
import LoadingSpinner from "../components/LoadingSpinner";
import { api } from "../services/api";

const STARTER_PROMPTS = [
  "Find Entry-Level AI or Python backend jobs in Remote and explain why they fit my profile.",
  "Compare my profile against SAMPLE-001 and tell me what skills I am missing.",
  "What about Bengaluru roles with the same skills?",
];

export default function AssistantChatPage({ activeCandidate }) {
  const [conversations, setConversations] = useState([]);
  const [activeConvId, setActiveConvId] = useState("");
  const [messages, setMessages] = useState([]);
  const [rememberedPrefs, setRememberedPrefs] = useState({});
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [loadingConvs, setLoadingConvs] = useState(false);
  const [error, setError] = useState("");

  const loadConversations = async () => {
    if (!activeCandidate) return;
    setLoadingConvs(true);
    try {
      const list = await api.listConversations(activeCandidate.candidate_id);
      setConversations(list);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingConvs(false);
    }
  };

  const selectConversation = async (convId) => {
    if (!activeCandidate || !convId) return;
    setError("");
    try {
      const detail = await api.getConversation(convId, activeCandidate.candidate_id);
      setActiveConvId(detail.conversation_id);
      setMessages(detail.messages || []);
      setRememberedPrefs(detail.remembered_preferences || {});
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    setActiveConvId("");
    setMessages([]);
    setRememberedPrefs({});
    if (activeCandidate) {
      loadConversations();
    }
  }, [activeCandidate?.candidate_id]);

  const handleSend = async (e) => {
    if (e) e.preventDefault();
    if (!input.trim() || !activeCandidate) return;

    const text = input.trim();
    setInput("");
    setSending(true);
    setError("");

    // Optimistic user message
    const tempUserMsg = { id: `tmp-${Date.now()}`, role: "user", content: text, tool_calls: [] };
    setMessages((prev) => [...prev, tempUserMsg]);

    try {
      const res = await api.sendChatMessage({
        candidate_id: activeCandidate.candidate_id,
        conversation_id: activeConvId || null,
        message: text,
      });
      setActiveConvId(res.conversation_id);
      setRememberedPrefs(res.remembered_preferences || {});
      setMessages((prev) => [
        ...prev,
        {
          id: `asst-${Date.now()}`,
          role: "assistant",
          content: res.assistant_message,
          tool_calls: res.tool_calls || [],
          structured_filters: res.structured_filters,
        },
      ]);
      await loadConversations();
    } catch (err) {
      setError(err.message);
    } finally {
      setSending(false);
    }
  };

  const handleClearConversation = async () => {
    if (!activeConvId || !activeCandidate) return;
    try {
      await api.deleteConversation(activeConvId, activeCandidate.candidate_id);
      setActiveConvId("");
      setMessages([]);
      setRememberedPrefs({});
      await loadConversations();
    } catch (err) {
      setError(err.message);
    }
  };

  if (!activeCandidate) {
    return (
      <div className="empty-state">
        <h2>Select or Create a Candidate Profile First</h2>
        <p>Conversation memory and tool-calling recommendations are isolated per candidate.</p>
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
          <h1 className="page-title">AI Recruitment Assistant</h1>
          <p className="page-subtitle">
            Chat with MatchMind AI for {activeCandidate.full_name}. Inspect validated tool calls,
            structured search filters, and remembered preferences stored in SQLite.
          </p>
        </div>
        <div className="btn-row">
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => {
              setActiveConvId("");
              setMessages([]);
              setRememberedPrefs({});
            }}
          >
            + New Chat
          </button>
          {activeConvId && (
            <button type="button" className="btn btn-danger" onClick={handleClearConversation}>
              Clear Conversation
            </button>
          )}
        </div>
      </div>

      {error && <StatusBanner type="error" message={error} />}

      <div className="chat-layout">
        <aside className="card" style={{ padding: "16px", height: "620px", overflowY: "auto" }}>
          <h3 className="card-title">Memory &amp; Sessions</h3>
          <div style={{ marginBottom: "14px" }}>
            <div className="stat-label" style={{ marginBottom: "6px" }}>Remembered Preferences</div>
            {Object.keys(rememberedPrefs).length === 0 ? (
              <div style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                None captured yet in this chat.
              </div>
            ) : (
              <div className="skill-tags">
                {Object.entries(rememberedPrefs).map(([k, v]) => (
                  <span key={k} className="pill accent">
                    {k.replace("preferred_", "")}: {String(v)}
                  </span>
                ))}
              </div>
            )}
          </div>

          <div className="stat-label" style={{ marginBottom: "8px" }}>Past Conversations</div>
          {loadingConvs ? (
            <LoadingSpinner label="Loading sessions..." />
          ) : conversations.length === 0 ? (
            <div style={{ fontSize: "0.84rem", color: "var(--text-muted)" }}>
              No saved sessions yet for {activeCandidate.full_name}.
            </div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: "6px" }}>
              {conversations.map((c) => (
                <button
                  key={c.conversation_id}
                  type="button"
                  className={`btn btn-sm ${c.conversation_id === activeConvId ? "btn-primary" : "btn-secondary"}`}
                  style={{ justifyContent: "flex-start", textAlign: "left" }}
                  onClick={() => selectConversation(c.conversation_id)}
                >
                  <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {c.title}
                  </span>
                </button>
              ))}
            </div>
          )}
        </aside>

        <section className="chat-window">
          <div className="chat-messages">
            {messages.length === 0 ? (
              <div style={{ margin: "auto", maxWidth: "520px", textAlign: "center", color: "var(--text-muted)" }}>
                <h3 style={{ color: "var(--text)", marginBottom: "8px" }}>Ask MatchMind AI</h3>
                <p style={{ fontSize: "0.9rem", marginBottom: "16px" }}>
                  Try a natural-language job search or ask why a specific sample job fits your
                  profile.
                </p>
                <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
                  {STARTER_PROMPTS.map((p) => (
                    <button
                      key={p}
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => setInput(p)}
                    >
                      {p}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((m) => (
                <div key={m.id} className={`chat-bubble ${m.role}`}>
                  <div>{m.content}</div>
                  {m.tool_calls && m.tool_calls.length > 0 && (
                    <div className="trace-box">
                      <strong>Validated Tool Calls ({m.tool_calls.length}):</strong>
                      {m.tool_calls.map((t, idx) => (
                        <div key={idx} style={{ marginTop: "4px" }}>
                          <code>{t.tool_name}</code> [{t.status}] — {t.summary}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))
            )}
            {sending && <LoadingSpinner label="Running structured filter extraction and tool calls..." />}
          </div>

          <form className="chat-input-bar" onSubmit={handleSend}>
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask for jobs, missing skills, or compare against a job ID..."
              disabled={sending}
            />
            <button type="submit" className="btn btn-primary" disabled={sending || !input.trim()}>
              Send
            </button>
          </form>
        </section>
      </div>
    </div>
  );
}
