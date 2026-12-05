import { useEffect, useRef, useState } from "react";
import {
  ArrowUp, ArrowUpRight, BookOpen, ChevronDown, CircleAlert, FileText, History, Paperclip,
  Search, ShieldCheck, SlidersHorizontal, Sparkles, X,
} from "lucide-react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { getConversation, queryRag, extractApiError } from "../api/rag";
import { uploadDocument } from "../api/documents";
import { searchDiscovery } from "../api/discovery";
import { useScope } from "../context/ScopeContext";
import { recordRetrieval } from "../utils/retrievalActivity";
import AnswerTurn from "../components/chat/AnswerTurn";
import ChatDrawer from "../components/chat/ChatDrawer";
import CitationList from "../components/chat/CitationList";
import ConversationHistory from "../components/chat/ConversationHistory";
import { getChatStorageKey, readChatPreferences, saveChatPreferences } from "../components/chat/chatPreferences";
import { exampleFollowups, exampleId, exampleMessages, exampleQuestion } from "../components/chat/exampleConversation";
import "./KnowledgeChat.css";

const RETRIEVAL_OPTIONS = [
  ["enableQueryRewriting", "Query rewriting"],
  ["enableQueryExpansion", "Query expansion"],
  ["enableReranking", "Reranking"],
  ["enableMmr", "Source diversity"],
  ["enableCompression", "Excerpt compression"],
];
const DEFAULT_OPTIONS = { topK: 8, ...Object.fromEntries(RETRIEVAL_OPTIONS.map(([key]) => [key, true])) };
const EXAMPLE_TITLE = "Payment API timeouts";
const ATTACHMENT_ACCEPT = ".pdf,.docx,.pptx";
const MAX_ATTACHMENTS = 10;
const EMPTY_CONVERSATION = { id: null, turns: [] };

function useNarrowLayout(query) {
  const [matches, setMatches] = useState(() => window.matchMedia(query).matches);
  useEffect(() => {
    const media = window.matchMedia(query);
    const update = () => setMatches(media.matches);
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, [query]);
  return matches;
}

function ConversationWorkspace({ scope, storageKey, prefill, showExample }) {
  const { organizationId, projectId, principalId } = scope;
  const [preferences, setPreferences] = useState(() => readChatPreferences(storageKey));
  const [thread, setThread] = useState(() => !showExample && (prefill || preferences.history.length)
    ? EMPTY_CONVERSATION : { id: exampleId, turns: exampleMessages });
  const [draft, setDraft] = useState(prefill || "");
  const [attachments, setAttachments] = useState([]);
  const [historySearch, setHistorySearch] = useState("");
  const [pending, setPending] = useState(null);
  const [error, setError] = useState("");
  const [options, setOptions] = useState(DEFAULT_OPTIONS);
  const [evidenceSelection, setEvidenceSelection] = useState(null);
  const [drawer, setDrawer] = useState(null);
  const [enrichments, setEnrichments] = useState({});
  const composerRef = useRef(null);
  const scrollRef = useRef(null);
  const fileInputRef = useRef(null);
  const sourceRefs = useRef([]);
  const relatedRef = useRef(null);
  const mounted = useRef(true);
  const narrowHistory = useNarrowLayout("(max-width: 759px)");
  const narrowSources = useNarrowLayout("(max-width: 1119px)");

  const example = thread.id === exampleId;
  const turns = thread.turns;
  const latestAnswerIndex = turns.findLastIndex((turn) => turn.role === "assistant");
  const evidenceIndex = evidenceSelection?.turn ?? latestAnswerIndex;
  const evidence = pending?.kind === "history" || (example && pending?.kind === "ask") ? null : turns[evidenceIndex];
  const evidenceLookup = enrichments[`${thread.id}:${evidenceIndex}`];
  const history = [
    ...preferences.history.filter((item) => item.pinned),
    { id: exampleId, title: EXAMPLE_TITLE, pinned: preferences.examplePinned },
    ...preferences.history.filter((item) => !item.pinned),
  ];
  const title = example ? EXAMPLE_TITLE : history.find((item) => item.id === thread.id)?.title || "New conversation";

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  useEffect(() => {
    saveChatPreferences(storageKey, preferences);
  }, [storageKey, preferences]);

  useEffect(() => {
    if (prefill) {
      if (!showExample) setThread(EMPTY_CONVERSATION);
      setDraft(prefill);
      setEvidenceSelection(null);
      setError("");
    }
  }, [prefill, showExample]);

  useEffect(() => {
    if (!scrollRef.current) return;
    if (thread.id === exampleId || pending?.kind === "history") {
      scrollRef.current.scrollTop = 0;
    } else if (turns.length || pending?.question) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [thread.id, turns.length, pending?.question, pending?.kind]);

  useEffect(() => {
    if (!evidenceSelection || (narrowSources && drawer !== "sources")) return;
    const target = evidenceSelection.source === null
      ? relatedRef.current
      : sourceRefs.current[evidenceSelection.source];
    target?.scrollIntoView({ block: "nearest" });
  }, [evidenceSelection, narrowSources, drawer]);

  function resetConversation() {
    setThread(EMPTY_CONVERSATION);
    setDraft("");
    setAttachments([]);
    setEvidenceSelection(null);
    setError("");
    setDrawer(null);
    composerRef.current?.focus();
  }

  async function fetchRelated(id, index, question) {
    const key = `${id}:${index}`;
    if (!question || index < 0 || enrichments[key]) return;
    setEnrichments((current) => ({ ...current, [key]: { status: "loading", items: [] } }));
    try {
      const data = await searchDiscovery({ organizationId, projectId, principalId, text: question });
      setEnrichments((current) => ({
        ...current, [key]: { status: "ready", items: (data.recommendations || []).slice(0, 3) },
      }));
    } catch {
      setEnrichments((current) => ({ ...current, [key]: { status: "unavailable", items: [] } }));
    }
  }

  async function selectConversation(id) {
    if (pending) return;
    setDrawer(null);
    if (id === thread.id) return;
    setError("");
    setEvidenceSelection(null);
    if (id === exampleId) {
      setThread({ id, turns: exampleMessages });
      setDraft("");
      setAttachments([]);
      return;
    }
    setPending({ kind: "history" });
    try {
      const response = await getConversation({ conversationId: id, organizationId, projectId, principalId });
      if (!mounted.current) return;
      const restored = response.turns || [];
      setThread({ id, turns: restored });
      setDraft("");
      setAttachments([]);
      fetchRelated(id, restored.findLastIndex((turn) => turn.role === "assistant"),
        restored.findLast((turn) => turn.role === "user")?.content);
    } catch (problem) {
      setError(extractApiError(problem, "Could not open this conversation"));
    } finally {
      setPending(null);
    }
  }

  function togglePin(id) {
    setPreferences((current) => id === exampleId ? { ...current, examplePinned: !current.examplePinned } : {
      ...current,
      history: current.history.map((item) => item.id === id ? { ...item, pinned: !item.pinned } : item),
    });
  }

  async function ask(question, files = [], regeneration = null) {
    const text = question.trim();
    if (!text || pending) return;
    const priorTurns = example ? [] : turns;
    const priorId = example ? null : thread.id;
    const userTurn = { role: "user", content: text, attachments: regeneration?.attachments || files.map(({ file }) => file.name) };
    setPending({ kind: "ask", question: text, attachments: userTurn.attachments, uploading: files.some(({ indexed }) => !indexed) });
    setError("");
    let remainingFiles = files;

    try {
      for (const attachment of files.filter(({ indexed }) => !indexed)) {
        const result = await uploadDocument({ file: attachment.file, organizationId, projectId, principalId });
        if (!mounted.current) return;
        if (result?.ingestion?.state !== "indexed" || !result?.id) {
          throw new Error(result?.ingestion?.error_message || `${attachment.file.name} is still awaiting indexing. Try again once it is indexed.`);
        }
        remainingFiles = remainingFiles.map((item) => item === attachment ? { ...item, indexed: true, id: result.id } : item);
        setAttachments(remainingFiles);
      }
      setPending((current) => ({ ...current, uploading: false }));
      const documentIds = Array.from(new Set(regeneration?.document_ids || remainingFiles.map(({ id }) => id)));
      const response = await queryRag({ query: text, organizationId, projectId, principalId, conversationId: priorId, documentIds, ...options });
      recordRetrieval(scope);
      if (!mounted.current) return;
      const id = response.conversation_id;
      const assistant = {
        role: "assistant", content: response.answer, citations: response.citations || [],
        insufficient_evidence: response.insufficient_evidence,
      };
      setThread({ id, turns: [...priorTurns, { ...userTurn, document_ids: documentIds }, assistant] });
      if (!regeneration) setDraft("");
      if (files.length) setAttachments([]);
      setEvidenceSelection(null);
      setPreferences((current) => {
        const existing = current.history.find((item) => item.id === id);
        const entry = existing || { id, title: text.slice(0, 88), pinned: false };
        return { ...current, history: [entry, ...current.history.filter((item) => item.id !== id)] };
      });
      fetchRelated(id, priorTurns.length + 1, response.rewritten_query || text);
    } catch (problem) {
      setError(extractApiError(problem, "Could not complete this question"));
    } finally {
      setPending(null);
    }
  }

  function chooseFiles(event) {
    const files = Array.from(event.target.files);
    event.target.value = "";
    const accepted = files.filter((file) => file.size > 0 && /\.(pdf|docx|pptx)$/i.test(file.name));
    if (accepted.length !== files.length) setError("Attach a non-empty PDF, DOCX, or PPTX file.");
    else if (attachments.length + accepted.length > MAX_ATTACHMENTS) setError(`Attach up to ${MAX_ATTACHMENTS} documents per question.`);
    else setError("");
    setAttachments((current) => {
      const keys = new Set(current.map(({ file }) => `${file.name}:${file.size}:${file.lastModified}`));
      return [...current, ...accepted.filter((file) => {
        const key = `${file.name}:${file.size}:${file.lastModified}`;
        if (keys.has(key)) return false;
        keys.add(key);
        return true;
      }).map((file) => ({ file, indexed: false }))].slice(0, MAX_ATTACHMENTS);
    });
  }

  function selectSource(turn, source) {
    setEvidenceSelection({ turn, source });
    if (narrowSources) setDrawer("sources");
  }

  function fillQuestion(question) {
    setDraft(question);
    composerRef.current?.focus();
  }

  async function copyAnswer(content) {
    try {
      await navigator.clipboard.writeText(content);
      toast.success("Answer copied");
    } catch {
      toast.error("Clipboard is unavailable. Select the answer to copy it.");
    }
  }

  function answerPreference(key, change) {
    setPreferences((current) => ({
      ...current,
      reactions: { ...current.reactions, [key]: { ...current.reactions[key], ...change } },
    }));
  }

  const latestQuestion = turns.findLast((turn) => turn.role === "user");
  const followups = example ? exampleFollowups : [
    "Which records support this answer?",
    "What solutions were implemented?",
    "What outcomes were documented?",
  ];
  const previousTurnsVisible = !(example && pending?.kind === "ask") && pending?.kind !== "history";
  const sources = evidence?.citations || [];
  const historyContent = <ConversationHistory history={history} activeId={thread.id} lookup={historySearch} onLookup={setHistorySearch}
    onNew={resetConversation} onPin={togglePin} onSelect={selectConversation} onClose={() => setDrawer(null)} disabled={!!pending} />;
  const evidenceContent = <CitationList sources={sources} activeIndex={evidenceSelection?.source}
    related={evidence?.related || evidenceLookup?.items || []} example={example} projectId={projectId} lookupState={evidenceLookup?.status}
    loading={!!pending} sourceRefs={sourceRefs} relatedRef={relatedRef} onClose={() => setDrawer(null)}
    onSelect={(index) => setEvidenceSelection({ turn: evidenceIndex, source: index })} />;

  return (
    <div className="chat-layout">
      {!narrowHistory && <aside className="chat-history-panel" aria-label="Conversation history">{historyContent}</aside>}
      {narrowHistory && drawer === "history" &&
        <ChatDrawer label="Conversation history" onClose={() => setDrawer(null)}>{historyContent}</ChatDrawer>}

      <section className="chat-conversation" aria-label="Conversation">
        <header className="chat-conversation-header">
          <div className="chat-conversation-heading">
            {narrowHistory && <button type="button" className="echo-icon-button" onClick={() => setDrawer("history")} aria-label="Conversation history"><History size={19} /></button>}
            <div><h2>{title}</h2><p><ShieldCheck size={13} /> {example ? "Example conversation" : projectId}</p></div>
          </div>
          {narrowSources && <button type="button" className="echo-btn-secondary chat-mobile-sources" onClick={() => setDrawer("sources")}><BookOpen size={15} /> Sources{sources.length ? ` (${sources.length})` : ""}</button>}
          <details className="chat-options">
            <summary aria-label="Retrieval options" title="Retrieval options"><SlidersHorizontal size={16} /><ChevronDown size={12} /></summary>
            <div className="chat-options-content">
              <strong>Retrieval options</strong>
              {RETRIEVAL_OPTIONS.map(([key, label]) => <label key={key}>
                <input type="checkbox" checked={options[key]} onChange={(event) => setOptions((current) => ({ ...current, [key]: event.target.checked }))} />
                {label}
              </label>)}
              <label>Maximum sources<input type="number" min="1" max="50" value={options.topK}
                onChange={(event) => setOptions((current) => ({ ...current, topK: Math.min(50, Math.max(1, Number(event.target.value) || 1)) }))} /></label>
            </div>
          </details>
        </header>

        <div className="chat-panel-scroll chat-transcript" ref={scrollRef}>
          <div className="chat-transcript-inner">
            {example && previousTurnsVisible && (
              <p className="chat-example-note"><BookOpen size={15} /> Example walkthrough with illustrative sources. Ask a question to search your workspace documents.</p>
            )}
            {!turns.length && !pending && (
              <div className="chat-empty">
                <span><Sparkles size={24} /></span><h3>Ask Project ECHO</h3>
                <p>Search your workspace documents for decisions, incidents, and solutions. Open a citation to see the evidence behind the answer.</p>
                <button type="button" onClick={() => selectConversation(exampleId)}><BookOpen size={16} /> View an example conversation <ArrowUpRight size={14} /></button>
              </div>
            )}
            {previousTurnsVisible && turns.map((turn, index) => {
              const key = `${thread.id}:${index}`;
              const lookup = enrichments[key];
              return turn.role === "user" ? (
                <div className="chat-user-turn" key={key}>
                  <span>You</span><p>{turn.content}</p>
                  {!!(turn.attachments?.length || turn.document_ids?.length) && <small><Paperclip size={13} />
                    {turn.attachments?.length ? turn.attachments.join(", ") : `${turn.document_ids.length} attached ${turn.document_ids.length === 1 ? "document" : "documents"}`}
                  </small>}
                </div>
              ) : (
                <AnswerTurn key={key} message={{ ...turn, related: turn.related || lookup?.items }} example={example}
                  lookupState={lookup?.status} preferences={preferences.reactions[key] || {}}
                  onSelectSource={(indexOfSource) => selectSource(index, indexOfSource)}
                  onCopy={() => copyAnswer(turn.content)} onPreference={(change) => answerPreference(key, change)}
                  onRegenerate={!pending && index === latestAnswerIndex && latestQuestion
                    ? () => ask(latestQuestion.content, [], latestQuestion) : null} />
              );
            })}
            {pending?.kind === "ask" && (
              <div className="chat-user-turn"><span>You</span><p>{pending.question}</p>
                {!!pending.attachments.length && <small><Paperclip size={13} />{pending.attachments.join(", ")}</small>}
              </div>
            )}
            {pending && (
              <div className="chat-skeleton" role="status">
                <strong><Search size={15} /> {pending.kind === "history" ? "Opening conversation…" : pending.uploading ? "Indexing attachments…" : "Searching workspace documents…"}</strong>
                <i /><i /><i />
              </div>
            )}
            {!pending && latestAnswerIndex >= 0 && (
              <section className="chat-followups">
                <h3>Suggested follow-ups</h3>
                {followups.map((question) => <button key={question} type="button" onClick={() => fillQuestion(question)}>{question}<ArrowUpRight size={14} /></button>)}
              </section>
            )}
          </div>
        </div>

        <form className="chat-composer" onSubmit={(event) => { event.preventDefault(); ask(draft, attachments); }}>
          <div className="chat-composer-inner">
            {error && <div className="chat-error" role="alert"><CircleAlert size={16} /><span>{error}</span><button type="button" aria-label="Dismiss error" onClick={() => setError("")}><X size={15} /></button></div>}
            {!!attachments.length && <div className="chat-attached-files">
              {attachments.map((item) => <span key={`${item.file.name}:${item.file.size}:${item.file.lastModified}`}><FileText size={14} /> {item.file.name}{item.indexed ? " (indexed)" : ""}
                <button type="button" aria-label={`Remove ${item.file.name}`} disabled={!!pending}
                  onClick={() => setAttachments((current) => current.filter((entry) => entry !== item))}><X size={14} /></button></span>)}
            </div>}
            <div className="chat-compose-box">
              <button type="button" className="echo-icon-button" aria-label="Attach documents" title="Attach PDF, DOCX, or PPTX" disabled={!!pending}
                onClick={() => fileInputRef.current?.click()}><Paperclip size={19} /></button>
              <input type="file" multiple accept={ATTACHMENT_ACCEPT} ref={fileInputRef} onChange={chooseFiles} hidden aria-label="Choose documents" />
              <textarea ref={composerRef} aria-label="Ask Project ECHO" placeholder="Ask about a decision, incident, or past solution…"
                rows={1} maxLength={4000} value={draft} onChange={(event) => setDraft(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                    event.preventDefault();
                    if (draft.trim() && !pending) event.currentTarget.form.requestSubmit();
                  }
                }} />
              <button type="submit" className="chat-send" aria-label="Send message" disabled={!draft.trim() || !!pending}><ArrowUp size={20} /></button>
            </div>
            <p className="chat-composer-caption"><ShieldCheck size={13} /> {attachments.length
              ? `Attachments are indexed in ${projectId} and used as sources for this question.` : "Check cited excerpts for important decisions."}</p>
          </div>
        </form>
      </section>

      {!narrowSources && <aside className="chat-evidence-panel" aria-label="Evidence and citations">{evidenceContent}</aside>}
      {narrowSources && drawer === "sources" &&
        <ChatDrawer label="Sources and related knowledge" onClose={() => setDrawer(null)}>{evidenceContent}</ChatDrawer>}
    </div>
  );
}

export default function KnowledgeChat() {
  const scope = useScope();
  const [searchParams] = useSearchParams();
  const storageKey = getChatStorageKey(scope);
  const showExample = searchParams.get("example") === "payment";
  return <ConversationWorkspace key={`${storageKey}:${showExample}`} scope={scope} storageKey={storageKey}
    prefill={searchParams.get("q")} showExample={showExample} />;
}
