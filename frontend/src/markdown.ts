export type Inline =
  | { kind: "text"; text: string }
  | { kind: "code"; text: string }
  | { kind: "strong"; children: Inline[] }
  | { kind: "em"; children: Inline[] };

export type Block =
  | { kind: "heading"; level: number; children: Inline[] }
  | { kind: "paragraph"; children: Inline[] }
  | { kind: "list"; items: Block[][] }
  | { kind: "quote"; blocks: Block[] }
  | { kind: "table"; header: Inline[][]; rows: Inline[][][] }
  | { kind: "rule" };

const HEADING = /^(#{1,6})\s+(.*)$/;
const RULE = /^(-{3,}|\*{3,})$/;
const LIST_ITEM = /^[-*]\s+(.*)$/;
const SEPARATOR_CELL = /^:?-{2,}:?$/;

export function parseInline(source: string): Inline[] {
  const out: Inline[] = [];
  let text = "";
  const flush = () => {
    if (text) out.push({ kind: "text", text });
    text = "";
  };
  let i = 0;
  while (i < source.length) {
    const char = source[i];
    if (char === "`") {
      const end = source.indexOf("`", i + 1);
      if (end > i) {
        flush();
        out.push({ kind: "code", text: source.slice(i + 1, end) });
        i = end + 1;
        continue;
      }
    } else if (source.startsWith("**", i)) {
      const end = source.indexOf("**", i + 2);
      if (end > i + 2) {
        flush();
        out.push({ kind: "strong", children: parseInline(source.slice(i + 2, end)) });
        i = end + 2;
        continue;
      }
    } else if (char === "*" && i + 1 < source.length && source[i + 1] !== " ") {
      const end = source.indexOf("*", i + 1);
      if (end > i + 1) {
        flush();
        out.push({ kind: "em", children: parseInline(source.slice(i + 1, end)) });
        i = end + 1;
        continue;
      }
    }
    text += char;
    i += 1;
  }
  flush();
  return out;
}

function startsBlock(line: string): boolean {
  const trimmed = line.trim();
  return (
    HEADING.test(trimmed) ||
    RULE.test(trimmed) ||
    trimmed.startsWith(">") ||
    trimmed.startsWith("|") ||
    LIST_ITEM.test(line)
  );
}

function cells(row: string): string[] {
  let body = row.trim();
  if (body.startsWith("|")) body = body.slice(1);
  if (body.endsWith("|")) body = body.slice(0, -1);
  return body.split("|").map((cell) => cell.trim());
}

function table(rows: string[]): Block {
  const parsed = rows.map(cells);
  const [header = [], ...rest] = parsed;
  const body = rest.filter((row) => !row.every((cell) => SEPARATOR_CELL.test(cell)));
  return {
    kind: "table",
    header: header.map(parseInline),
    rows: body.map((row) => row.map(parseInline)),
  };
}

function parseLines(lines: string[]): Block[] {
  const blocks: Block[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();
    if (!trimmed) {
      i += 1;
      continue;
    }
    const heading = HEADING.exec(trimmed);
    if (heading) {
      blocks.push({ kind: "heading", level: heading[1].length, children: parseInline(heading[2]) });
      i += 1;
      continue;
    }
    if (RULE.test(trimmed)) {
      blocks.push({ kind: "rule" });
      i += 1;
      continue;
    }
    if (trimmed.startsWith(">")) {
      const inner: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith(">")) {
        inner.push(lines[i].trim().replace(/^>\s?/, ""));
        i += 1;
      }
      blocks.push({ kind: "quote", blocks: parseLines(inner) });
      continue;
    }
    if (trimmed.startsWith("|")) {
      const rows: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith("|")) {
        rows.push(lines[i]);
        i += 1;
      }
      blocks.push(table(rows));
      continue;
    }
    if (LIST_ITEM.test(line)) {
      const items: Block[][] = [];
      while (i < lines.length) {
        const match = LIST_ITEM.exec(lines[i]);
        if (!match) break;
        const body = [match[1]];
        i += 1;
        while (i < lines.length && /^( {2}|\t)/.test(lines[i]) && lines[i].trim()) {
          body.push(lines[i].replace(/^( {2}|\t)/, ""));
          i += 1;
        }
        items.push(parseLines(body));
      }
      blocks.push({ kind: "list", items });
      continue;
    }
    const paragraph = [trimmed];
    i += 1;
    while (i < lines.length && lines[i].trim() && !startsBlock(lines[i])) {
      paragraph.push(lines[i].trim());
      i += 1;
    }
    blocks.push({ kind: "paragraph", children: parseInline(paragraph.join(" ")) });
  }
  return blocks;
}

export function parseMarkdown(source: string): Block[] {
  return parseLines(source.replace(/\r\n?/g, "\n").split("\n"));
}

export function plainText(nodes: Inline[]): string {
  return nodes
    .map((node) => (node.kind === "text" || node.kind === "code" ? node.text : plainText(node.children)))
    .join("");
}
