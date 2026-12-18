import type { ReactNode } from "react";

function inline(text: string, key: string): ReactNode[] {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, i) =>
    part.startsWith("**") && part.endsWith("**") && part.length > 4 ? (
      <strong key={`${key}-${i}`}>{part.slice(2, -2)}</strong>
    ) : (
      part
    ),
  );
}

export function Markdown({ text, className }: { text: string; className?: string }) {
  const lines = text.replace(/\r\n/g, "\n").split("\n");
  const blocks: ReactNode[] = [];
  let list: string[] = [];
  let paragraph: string[] = [];
  const flushList = () => {
    if (list.length) {
      const items = list;
      blocks.push(
        <ul dir="auto" key={`ul-${blocks.length}`}>
          {items.map((item, i) => (
            <li dir="auto" key={i}>{inline(item, `li-${blocks.length}-${i}`)}</li>
          ))}
        </ul>,
      );
      list = [];
    }
  };
  const flushParagraph = () => {
    if (paragraph.length) {
      const content = paragraph.join(" ");
      blocks.push(<p dir="auto" key={`p-${blocks.length}`}>{inline(content, `p-${blocks.length}`)}</p>);
      paragraph = [];
    }
  };
  for (const raw of lines) {
    const line = raw.trim();
    const heading = /^(#{1,4})\s+(.*)$/.exec(line);
    const bullet = /^(?:[-*•]|\d+[.)])\s+(.*)$/.exec(line);
    if (!line) {
      flushList();
      flushParagraph();
    } else if (heading) {
      flushList();
      flushParagraph();
      const level = (heading[1] as string).length;
      const body = inline(heading[2] as string, `h-${blocks.length}`);
      blocks.push(level <= 2 ? <h2 dir="auto" key={`h-${blocks.length}`}>{body}</h2> : <h3 dir="auto" key={`h-${blocks.length}`}>{body}</h3>);
    } else if (bullet) {
      flushParagraph();
      list.push(bullet[1] as string);
    } else {
      flushList();
      paragraph.push(line);
    }
  }
  flushList();
  flushParagraph();
  return <div className={className}>{blocks}</div>;
}
