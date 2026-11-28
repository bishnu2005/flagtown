import { describe, expect, it } from "vitest";
import { parseInline, parseMarkdown, plainText, type Block } from "./markdown";
import { repoText } from "./recordings";
import { clean } from "./format";
import { forPeople } from "./MarkdownView";

function kinds(blocks: Block[]): string[] {
  return blocks.map((b) => b.kind);
}

describe("parseInline", () => {
  it("reads code, strong and emphasis", () => {
    expect(parseInline("run `flagtown doctor` **now**, *please*")).toEqual([
      { kind: "text", text: "run " },
      { kind: "code", text: "flagtown doctor" },
      { kind: "text", text: " " },
      { kind: "strong", children: [{ kind: "text", text: "now" }] },
      { kind: "text", text: ", " },
      { kind: "em", children: [{ kind: "text", text: "please" }] },
    ]);
  });

  it("keeps markup inside code as literal text", () => {
    expect(parseInline("`**not bold**`")).toEqual([{ kind: "code", text: "**not bold**" }]);
  });

  it("never interprets HTML: it stays text", () => {
    expect(parseInline("<img src=x onerror=alert(1)>")).toEqual([
      { kind: "text", text: "<img src=x onerror=alert(1)>" },
    ]);
  });

  it("leaves lone asterisks and underscores alone", () => {
    expect(plainText(parseInline("5 * 3 and a_la_carte"))).toBe("5 * 3 and a_la_carte");
  });
});

describe("parseMarkdown", () => {
  it("reads headings, paragraphs, rules, quotes, lists and tables", () => {
    const blocks = parseMarkdown(
      [
        "# Title",
        "",
        "First line",
        "continues here.",
        "",
        "---",
        "> quoted",
        ">",
        "> second",
        "",
        "- **item** one",
        "  more text",
        "  - nested `cmd`",
        "- item two",
        "",
        "| A | B |",
        "|---|---|",
        "| 1 | `x` |",
      ].join("\n"),
    );
    expect(kinds(blocks)).toEqual(["heading", "paragraph", "rule", "quote", "list", "table"]);
    const paragraph = blocks[1];
    expect(paragraph.kind === "paragraph" && plainText(paragraph.children)).toBe("First line continues here.");
    const quote = blocks[3];
    expect(quote.kind === "quote" && kinds(quote.blocks)).toEqual(["paragraph", "paragraph"]);
    const list = blocks[4];
    if (list.kind !== "list") throw new Error("expected a list");
    expect(list.items).toHaveLength(2);
    expect(kinds(list.items[0])).toEqual(["paragraph", "list"]);
    const table = blocks[5];
    if (table.kind !== "table") throw new Error("expected a table");
    expect(table.header.map(plainText)).toEqual(["A", "B"]);
    expect(table.rows).toHaveLength(1);
    expect(table.rows[0][1]).toEqual([{ kind: "code", text: "x" }]);
  });

  it("reads a real Mayor memo: every section heading and both results tables", () => {
    const source = repoText("docs/gates/phase-6-memo.md");
    const memo = source.slice(source.indexOf("# Mayor's memo"));
    const blocks = parseMarkdown(memo);
    const headings = blocks.flatMap((b) => (b.kind === "heading" ? [plainText(b.children)] : []));
    for (const section of ["Verdict", "Hypothesis", "Setup", "Results", "By segment", "Why", "Guardrail", "Caveats", "Proposed actions"]) {
      expect(headings).toContain(section);
    }
    const tables = blocks.filter((b): b is Extract<Block, { kind: "table" }> => b.kind === "table");
    expect(tables.length).toBeGreaterThanOrEqual(2);
    for (const table of tables) {
      for (const row of table.rows) expect(row).toHaveLength(table.header.length);
    }
  });
});

describe("the memo as people read it", () => {
  function texts(blocks: Block[]): string[] {
    return blocks.flatMap((b): string[] => {
      switch (b.kind) {
        case "heading":
        case "paragraph":
          return [plainText(b.children)];
        case "list":
          return b.items.flatMap(texts);
        case "quote":
          return texts(b.blocks);
        case "table":
          return [...b.header, ...b.rows.flat()].map(plainText);
        case "rule":
          return [];
      }
    });
  }

  it("leaves out the setup, the commands and the footer, and shows no symbols or emojis", () => {
    const source = repoText("docs/gates/phase-6-memo.md");
    const blocks = forPeople(parseMarkdown(source.slice(source.indexOf("# Mayor's memo"))));
    const headings = blocks.flatMap((b) => (b.kind === "heading" ? [plainText(b.children)] : []));
    expect(headings).toContain("Verdict");
    expect(headings).toContain("Why");
    expect(headings).not.toContain("Setup");
    expect(headings).not.toContain("Proposed actions");
    expect(blocks.some((b) => b.kind === "heading" && b.level === 1)).toBe(false);
    for (const text of texts(blocks).map(clean)) {
      expect(text).not.toMatch(/[_-]/);
      expect(text).not.toMatch(/[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}]/u);
    }
  });
});
