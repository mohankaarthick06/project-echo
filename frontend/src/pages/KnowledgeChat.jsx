import { useState } from "react";
import ReactMarkdown from "react-markdown";
import {
  AlertTriangle,
  Bot,
  Loader2,
  MessageSquarePlus,
  Send,
  SlidersHorizontal,
  Sparkles,
  User,
} from "lucide-react";
import { toast } from "sonner";
import { createConversation, getConversation, queryRag, extractApiError } from "../api/rag";
import { useScope } from "../context/ScopeContext";
import CitationList from "../components/chat/CitationList";

export default function KnowledgeChat() {
  const { organizationId, projectId } = useScope();
  const [conversations, setConversations] = useState([]);
  const [activeConversationId, setActiveConversationId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState(null);
  const [showOptions, setShowOptions] = useState(false);

  const [options, setOptions] = useState({
    topK: 8,
    enableQueryRewriting: true,
    enableQueryExpansion: true,
    enableReranking: true,
    enableMmr: true,
    enableCompression: true,
  });

  const handleNewConversation = async () => {
    setErrorMsg(null);
    try {
      const conv = await createConversation({
        organizationId,
        projectId,
        title: `Session ${new Date().toLocaleTimeString()}`,
      });
      setConversations((prev) => [conv, ...prev]);
      setActiveConversationId(conv.conversation_id);
      setMessages([]);
      toast.success("Started new conversation");
    } catch (err) {
      const msg = extractApiError(err, "Failed to create conversation");
      setErrorMsg(msg);
      toast.error(msg);
    }
  };

  const handleSelectConversation = async (convId) => {
    setErrorMsg(null);
    setActiveConversationId(convId);
    try {
      const data = await getConversation({
        conversationId: convId,
        organizationId,
        projectId,
      });
      setMessages(data.turns || []);
    } catch (err) {
      setErrorMsg(extractApiError(err, "Failed to load conversation history"));
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || loading) return;

    setErrorMsg(null);
    const optimisticUser = { role: "user", content: trimmed, citations: [] };
    setMessages((prev) => [...prev, optimisticUser]);
    setInput("");
    setLoading(true);

    try {
      const resp = await queryRag({
        query: trimmed,
        organizationId,
        projectId,
        conversationId: activeConversationId,
        ...options,
      });

      if (resp.conversation_id && resp.conversation_id !== activeConversationId) {
        setActiveConversationId(resp.conversation_id);
        setConversations((prev) => {
          if (prev.some((c) => c.conversation_id === resp.conversation_id)) return prev;
          return [
            {
              conversation_id: resp.conversation_id,
              title: trimmed.slice(0, 42),
            },
            ...prev,
          ];
        });
      }

      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: resp.answer,
          citations: resp.citations || [],
          insufficient_evidence: resp.insufficient_evidence,
          rewritten_query: resp.rewritten_query,
          retrieval_metadata: resp.retrieval_metadata,
        },
      ]);
    } catch (err) {
      const msg = extractApiError(err, "RAG query failed");
      setErrorMsg(msg);
      toast.error(msg);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
      {/* Left Conversation History Sidebar */}
      <div className="echo-card flex flex-col p-4 lg:col-span-3">
        <button
          type="button"
          onClick={handleNewConversation}
          className="echo-btn-primary w-full"
        >
          <MessageSquarePlus className="h-4 w-4" />
          New Conversation
        </button>

        <div className="mt-4">
          <p className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
            Session History
          </p>
          {conversations.length === 0 ? (
            <p className="mt-3 text-xs text-slate-500">
              Ask a question or click New Conversation to start a scoped session.
            </p>
          ) : (
            <div className="mt-2 space-y-1.5">
              {conversations.map((conv) => (
                <button
                  key={conv.conversation_id}
                  type="button"
                  onClick={() => handleSelectConversation(conv.conversation_id)}
                  className={`w-full rounded-lg border px-3 py-2 text-left text-xs transition ${
                    conv.conversation_id === activeConversationId
                      ? "border-indigo-500/40 bg-indigo-500/15 text-indigo-200"
                      : "border-slate-800 bg-slate-900/50 text-slate-300 hover:border-slate-700"
                  }`}
                >
                  <p className="truncate font-medium">
                    {conv.title || conv.conversation_id}
                  </p>
                  <p className="truncate text-[10px] text-slate-400">
                    {conv.conversation_id}
                  </p>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Main Chat Window */}
      <div className="echo-card flex h-[calc(100vh-11rem)] min-h-[520px] flex-col lg:col-span-9">
        <div className="flex items-center justify-between border-b border-slate-800 px-5 py-3">
          <div>
            <p className="text-sm font-semibold text-slate-100">
              Organizational Memory Q&A
            </p>
            <p className="text-[11px] text-slate-400">
              Scoped to {organizationId} / {projectId} • Grounded Adaption RAG
            </p>
          </div>
          <button
            type="button"
            onClick={() => setShowOptions((prev) => !prev)}
            className="echo-btn-secondary px-3 py-1.5 text-xs"
          >
            <SlidersHorizontal className="h-3.5 w-3.5" />
            Retrieval Options
          </button>
        </div>

        {showOptions && (
          <div className="grid grid-cols-2 gap-3 border-b border-slate-800 bg-slate-900/50 px-5 py-3 text-xs sm:grid-cols-3">
            {[
              ["enableQueryRewriting", "Query Rewriting"],
              ["enableQueryExpansion", "Query Expansion"],
              ["enableReranking", "BGE Reranking"],
              ["enableMmr", "MMR Diversity"],
              ["enableCompression", "Compression"],
            ].map(([key, label]) => (
              <label key={key} className="flex items-center gap-2 text-slate-300">
                <input
                  type="checkbox"
                  checked={options[key]}
                  onChange={(e) =>
                    setOptions((prev) => ({ ...prev, [key]: e.target.checked }))
                  }
                  className="rounded border-slate-700 bg-slate-900 text-indigo-500 focus:ring-indigo-500"
                />
                {label}
              </label>
            ))}
            <div className="flex items-center gap-2">
              <span className="text-slate-400">Top K:</span>
              <input
                type="number"
                min={1}
                max={30}
                value={options.topK}
                onChange={(e) =>
                  setOptions((prev) => ({
                    ...prev,
                    topK: Math.max(1, Number(e.target.value) || 8),
                  }))
                }
                className="echo-input w-16 py-1 text-xs"
              />
            </div>
          </div>
        )}

        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          {messages.length === 0 ? (
            <div className="flex h-full flex-col items-center justify-center text-center">
              <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl border border-indigo-500/30 bg-indigo-500/10 text-indigo-300">
                <Sparkles className="h-5 w-5" />
              </div>
              <h3 className="text-sm font-semibold text-slate-200">
                Ask Project Echo anything about your organization
              </h3>
              <p className="mt-1 max-w-md text-xs text-slate-400">
                Answers are grounded strictly in indexed documents from{" "}
                <span className="text-slate-200">{projectId}</span> with expandable
                source citations.
              </p>
            </div>
          ) : (
            messages.map((msg, idx) => (
              <div
                key={idx}
                className={`flex gap-3 ${msg.role === "user" ? "justify-end" : "justify-start"}`}
              >
                {msg.role === "assistant" && (
                  <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-indigo-500/30 bg-indigo-500/15 text-indigo-300">
                    <Bot className="h-4 w-4" />
                  </div>
                )}

                <div
                  className={`max-w-3xl rounded-xl px-4 py-3 text-sm ${
                    msg.role === "user"
                      ? "bg-indigo-600 text-white"
                      : "border border-slate-800 bg-slate-900/80 text-slate-200"
                  }`}
                >
                  {msg.rewritten_query && (
                    <p className="mb-2 text-[11px] text-indigo-300">
                      Rewritten query: {msg.rewritten_query}
                    </p>
                  )}
                  {msg.insufficient_evidence && (
                    <div className="mb-2 inline-flex items-center gap-1.5 rounded bg-amber-500/15 px-2 py-0.5 text-[11px] font-medium text-amber-300">
                      <AlertTriangle className="h-3 w-3" />
                      Insufficient Evidence
                    </div>
                  )}
                  <div className="prose prose-invert prose-sm max-w-none leading-relaxed">
                    <ReactMarkdown>{msg.content}</ReactMarkdown>
                  </div>
                  <CitationList citations={msg.citations} />
                </div>

                {msg.role === "user" && (
                  <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-slate-700 bg-slate-800 text-slate-300">
                    <User className="h-4 w-4" />
                  </div>
                )}
              </div>
            ))
          )}

          {loading && (
            <div className="flex items-center gap-3 text-xs text-slate-400">
              <Loader2 className="h-4 w-4 animate-spin text-indigo-400" />
              Retrieving evidence and generating grounded response via Adaption...
            </div>
          )}

          {errorMsg && (
            <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200">
              {errorMsg}
            </div>
          )}
        </div>

        <form onSubmit={handleSubmit} className="border-t border-slate-800 p-4">
          <div className="flex gap-2">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask a question or follow-up about decisions, incidents, or documents..."
              className="echo-input flex-1"
              disabled={loading}
            />
            <button
              type="submit"
              disabled={loading || !input.trim()}
              className="echo-btn-primary"
            >
              <Send className="h-4 w-4" />
              Send
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
