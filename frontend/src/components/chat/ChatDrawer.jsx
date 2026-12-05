import { useEffect, useRef } from "react";

export default function ChatDrawer({ label, onClose, children }) {
  const dialogRef = useRef(null);
  useEffect(() => {
    dialogRef.current.showModal();
  }, []);
  return (
    <dialog ref={dialogRef} className="chat-drawer" aria-label={label}
      onClose={onClose} onClick={(event) => { if (event.target === dialogRef.current) onClose(); }}>
      <div className="chat-drawer-inner">{children}</div>
    </dialog>
  );
}
