import { AlertCircle, ArrowUpRight, Bookmark, BookOpen, Compass, Copy, RefreshCw, Sparkles, ThumbsDown, ThumbsUp } from "lucide-react";
import AnswerMarkdown from "./AnswerMarkdown";

export default function AnswerTurn({ message, onSelectSource, onCopy, onRegenerate, preferences, onPreference, example, lookupState }) {
  const sources = message.citations || [];
  const solution = message.related?.find((item) => item.documented_solution);
  return (
    <article className="chat-answer-turn">
      <header className="chat-answer-header">
        <span className="chat-answer-mark"><Sparkles size={16} /></span>
        <h3>Project ECHO</h3>
        {!!sources.length && (
          <button type="button" className="chat-evidence-chip" onClick={() => onSelectSource(0)}>
            <BookOpen size={13} /> {sources.length} {sources.length === 1 ? "source" : "sources"}
          </button>
        )}
      </header>
      {solution && (
        <button type="button" className="chat-insight" onClick={() => onSelectSource(null)}>
          <span><Compass size={18} /></span>
          <span><strong>Historical solution discovered</strong><small>{solution.historical_issue}</small></span>
          <ArrowUpRight size={16} />
        </button>
      )}
      {(message.insufficient_evidence || (!example && !sources.length)) && (
        <p className="chat-unverified"><AlertCircle size={15} />
          {message.insufficient_evidence ? "Insufficient evidence in the retrieved records." : "No document citations were returned for this answer."}
        </p>
      )}
      <AnswerMarkdown content={message.content} sources={sources} onSelectSource={onSelectSource} />
      {lookupState === "loading" && <p role="status" className="chat-lookup-status">Checking for relevant historical knowledge…</p>}
      <footer className="chat-answer-actions" aria-label="Answer actions">
        <button type="button" aria-label="Copy answer" title="Copy answer" onClick={onCopy}><Copy size={16} /></button>
        {onRegenerate && <button type="button" aria-label={example ? "Run question with live sources" : "Regenerate answer"}
          title={example ? "Run with live sources" : "Regenerate answer"} onClick={onRegenerate}><RefreshCw size={16} /></button>}
        <button type="button" aria-label="Bookmark answer" title="Bookmark answer" aria-pressed={!!preferences.bookmarked}
          onClick={() => onPreference({ bookmarked: !preferences.bookmarked })}><Bookmark size={16} /></button>
        <span aria-hidden="true" />
        <button type="button" aria-label="Helpful answer" title="Helpful answer" aria-pressed={preferences.vote === "up"}
          onClick={() => onPreference({ vote: preferences.vote === "up" ? null : "up" })}><ThumbsUp size={16} /></button>
        <button type="button" aria-label="Unhelpful answer" title="Unhelpful answer" aria-pressed={preferences.vote === "down"}
          onClick={() => onPreference({ vote: preferences.vote === "down" ? null : "down" })}><ThumbsDown size={16} /></button>
      </footer>
    </article>
  );
}
