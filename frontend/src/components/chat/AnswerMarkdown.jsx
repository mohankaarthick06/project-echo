import ReactMarkdown from "react-markdown";

function inlineCitations(sourceCount) {
  function visit(node) {
    if (!node.children || node.type === "link" || node.type === "linkReference") return;
    node.children = node.children.flatMap((child) => {
      if (child.type !== "text") {
        visit(child);
        return [child];
      }

      const segments = [];
      let offset = 0;
      for (const match of child.value.matchAll(/\[(\d+)\]/g)) {
        const number = Number(match[1]);
        if (number < 1 || number > sourceCount) continue;
        if (match.index > offset) segments.push({ type: "text", value: child.value.slice(offset, match.index) });
        segments.push({
          type: "link",
          url: `#echo-citation-${number}`,
          children: [{ type: "text", value: String(number) }],
        });
        offset = match.index + match[0].length;
      }

      if (offset < child.value.length) segments.push({ type: "text", value: child.value.slice(offset) });
      return segments;
    });
  }

  return visit;
}

export default function AnswerMarkdown({ content, sources, onSelectSource }) {
  return (
    <div className="chat-answer-copy">
      <ReactMarkdown skipHtml remarkPlugins={[[inlineCitations, sources.length]]} components={{
        a: ({ href, children }) => {
          const match = href?.match(/^#echo-citation-(\d+)$/);
          const index = match ? Number(match[1]) - 1 : -1;
          if (index >= 0 && sources[index]) {
            const source = sources[index];
            return (
              <button type="button" className="chat-citation-number"
                aria-label={`Source ${index + 1}: ${source.filename || source.source_name || "document"}`}
                onClick={() => onSelectSource(index)}>{index + 1}</button>
            );
          }
          return href ? <a href={href} rel="noreferrer">{children}</a> : <span>{children}</span>;
        },
        img: ({ alt }) => alt ? <span>{alt}</span> : null,
      }}>
        {content}
      </ReactMarkdown>
    </div>
  );
}
