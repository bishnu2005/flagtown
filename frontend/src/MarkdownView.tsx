import { Fragment, type ReactNode } from "react";
import { clean } from "./format";
import { parseMarkdown, plainText, type Block, type Inline } from "./markdown";

const FOR_THE_RECORD = new Set(["Setup", "Proposed actions"]);

export function forPeople(blocks: Block[]): Block[] {
  const out: Block[] = [];
  let skipLevel = 0;
  for (const block of blocks) {
    if (block.kind === "rule") break;
    if (block.kind === "heading") {
      if (block.level === 1) continue;
      if (skipLevel && block.level <= skipLevel) skipLevel = 0;
      if (!skipLevel && FOR_THE_RECORD.has(plainText(block.children).trim())) {
        skipLevel = block.level;
        continue;
      }
    }
    if (!skipLevel) out.push(block);
  }
  return out;
}

function inline(nodes: Inline[]): ReactNode[] {
  return nodes.map((node, index) => {
    switch (node.kind) {
      case "text":
      case "code":
        return <Fragment key={index}>{clean(node.text)}</Fragment>;
      case "strong":
        return <strong key={index}>{inline(node.children)}</strong>;
      case "em":
        return <em key={index}>{inline(node.children)}</em>;
    }
  });
}

function block(node: Block, index: number): ReactNode {
  switch (node.kind) {
    case "heading": {
      const level = Math.min(node.level + 1, 6);
      const Tag = `h${level}` as "h3" | "h4" | "h5" | "h6";
      return <Tag key={index}>{inline(node.children)}</Tag>;
    }
    case "paragraph":
      return <p key={index}>{inline(node.children)}</p>;
    case "list":
      return (
        <ul key={index}>
          {node.items.map((item, itemIndex) => (
            <li key={itemIndex}>{item.map(block)}</li>
          ))}
        </ul>
      );
    case "quote":
      return <blockquote key={index}>{node.blocks.map(block)}</blockquote>;
    case "table":
      return (
        <div className="table-wrap" key={index}>
          <table>
            <thead>
              <tr>
                {node.header.map((cell, cellIndex) => (
                  <th key={cellIndex}>{inline(cell)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {node.rows.map((row, rowIndex) => (
                <tr key={rowIndex}>
                  {row.map((cell, cellIndex) => (
                    <td key={cellIndex}>{inline(cell)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    case "rule":
      return <hr key={index} />;
  }
}

export function MarkdownView({ source }: { source: string }) {
  return <div className="markdown">{forPeople(parseMarkdown(source)).map(block)}</div>;
}
