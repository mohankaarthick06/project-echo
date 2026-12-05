import { Archive, MessageCircle, Plus, Pin, Search, X } from "lucide-react";
import { NavLink } from "react-router-dom";
import { NAV_ITEMS } from "../layout/Sidebar";
import { exampleId } from "./exampleConversation";

export default function ConversationHistory({ history, activeId, lookup, onLookup, onNew, onSelect, onPin,
  onClose, disabled }) {
  const filtered = history.filter((item) => item.title.toLowerCase().includes(lookup.trim().toLowerCase()));
  return (
    <>
      <div className="chat-history-heading">
        <NavLink to="/" className="echo-brand-link" aria-label="Project ECHO overview">
          <span className="echo-brand-mark" aria-hidden="true"><i /><i /><i /></span>
          <span>Project <strong>ECHO</strong></span>
        </NavLink>
        <button type="button" className="echo-icon-button chat-close-panel" aria-label="Close conversation history" onClick={onClose}><X size={17} /></button>
      </div>
      <div className="chat-panel-scroll chat-history-content">
        <button type="button" className="echo-btn-primary chat-new" disabled={disabled} onClick={onNew}><Plus size={17} /> New conversation</button>
        <label className="chat-history-search">
          <Search size={15} />
          <input type="search" aria-label="Search conversations" placeholder="Search conversations" value={lookup}
            onChange={(event) => onLookup(event.target.value)} />
        </label>

        <div className="chat-history-groups">
          {[true, false].map((pinned) => {
            const items = filtered.filter((item) => item.pinned === pinned);
            if (!items.length && lookup.trim()) return null;
            return (
              <section key={String(pinned)}>
                <h2>{pinned ? "Pinned" : "Recent"}</h2>
                {!items.length && <p className="chat-history-empty">No {pinned ? "pinned" : "recent"} conversations yet.</p>}
                {items.map((item) => {
                  const example = item.id === exampleId;
                  const active = activeId === item.id;
                  return (
                    <div key={item.id} className={`chat-history-row ${active ? "is-active" : ""}`}>
                      <button type="button" className="chat-history-item" aria-current={active ? "true" : undefined}
                        onClick={() => onSelect(item.id)} disabled={disabled}>
                        {example ? <Archive size={15} /> : <MessageCircle size={15} />}
                        <span><strong title={item.title}>{item.title}</strong>{example && <small>Example conversation</small>}</span>
                      </button>
                      <button type="button" className="echo-icon-button chat-pin" aria-label={`${item.pinned ? "Unpin" : "Pin"} ${item.title}`}
                        aria-pressed={item.pinned} onClick={() => onPin(item.id)}><Pin size={13} /></button>
                    </div>
                  );
                })}
              </section>
            );
          })}
          {!filtered.length && <p className="chat-history-empty">No conversations match your search.</p>}
        </div>
      </div>
      <nav className="chat-workspace-nav" aria-label="Workspace navigation">
        <p>Workspace</p>
        {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
          <NavLink key={to} to={to} end={end} onClick={onClose} className={({ isActive }) => `echo-nav-link ${isActive ? "is-active" : ""}`}>
            <Icon size={16} strokeWidth={1.7} aria-hidden="true" /><span>{label}</span>
          </NavLink>
        ))}
      </nav>
    </>
  );
}
