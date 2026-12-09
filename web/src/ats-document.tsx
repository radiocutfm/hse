import { createContext, memo, useContext, type ReactNode } from "react";
import Markdown from "react-markdown";
import type { Root, RootContent, Table, TableCell } from "mdast";
import type { AtsReference } from "./api";
import { remarkTables } from "./remark-tables";

// mdast convierte un párrafo con `hName` en ese elemento HTML.
function element(hName: string, children: unknown[], hProperties = {}) {
  return { type: "paragraph", children, data: { hName, hProperties } } as RootContent;
}

const cellText = (cell?: TableCell) => cell?.children.map((node) => "value" in node ? node.value : "").join("") ?? "";

function highlight<T extends { children?: unknown[] }>(parent: T, quote?: string): T {
  if (!quote || !parent.children) return parent;
  return { ...parent, children: parent.children.flatMap((node: any): unknown[] => {
    const start = node.type === "text" ? node.value.indexOf(quote) : -1;
    if (start < 0) return [highlight(node, quote)];
    return [
      { type: "text", value: node.value.slice(0, start) },
      element("mark", [{ type: "text", value: quote }]),
      { type: "text", value: node.value.slice(start + quote.length) },
    ];
  }) };
}

// Las tablas «1. Paso | Riesgos | Medidas» se muestran como lista. Las demás siguen como tablas.
function stepList(table: Table, marked?: string[], quotes?: Record<string, string>, selected?: string) {
  const steps = table.children.slice(1).map((row) => ({ row, match: cellText(row.children[0]).match(/^(\d+)\.\s+(.+)$/) }));
  if (!steps.length || steps.some(({ row, match }) => !match || row.children.length !== 3)) return table;
  return element("ol", steps.map(({ row, match }) => {
    const [, number, title] = match!;
    const id = `paso-${number}`;
    return element("li", [
      element("span", [{ type: "text", value: number }], { className: "step-number" }),
      element("div", [
        element("h4", [
          { type: "text", value: title },
          element("span", [], { dataSlot: "tag", dataStep: id }),
        ]),
        element("p", [
          { type: "strong", children: row.children[1].children },
          { type: "text", value: " " },
          ...highlight(row.children[2], quotes?.[id]).children,
        ]),
        element("div", [], { dataSlot: "details", dataStep: id }),
      ]),
    ], { id: `ats-${id}`, tabIndex: -1, className: `${marked?.includes(id) ? "marked" : ""}${selected === id ? " selected" : ""}` });
  }), { className: "steps" });
}

function remarkAts(targets: AtsReference["targets"], marked?: string[], quotes?: Record<string, string>, selected?: string) {
  return (tree: Root) => {
    const ids = new Map(Object.entries(targets).map(([id, title]) => [title, id]));
    // El primer título es el nombre del archivo importado.
    if (tree.children[0]?.type === "heading") {
      const title = tree.children[0].children[0];
      if (title?.type !== "text" || !ids.has(title.value)) tree.children.shift();
    }
    // Cada título agrupa su contenido para poder resaltar la sección entera.
    const sections: RootContent[][] = [[]];
    for (const node of tree.children) {
      if (node.type === "heading") sections.push([]);
      sections.at(-1)!.push(node.type === "table" ? stepList(node, marked, quotes, selected) : node);
    }
    tree.children = sections.filter((nodes) => nodes.length).map((nodes) => {
      const title = nodes[0].type === "heading" && nodes[0].children[0];
      const id = title && title.type === "text" && ids.get(title.value);
      if (!id) return element("section", nodes);
      const [heading, ...content] = nodes;
      return element("section", [
        heading,
        element("div", [], { dataSlot: "tag", dataStep: id }),
        ...content.map((node) => highlight(node as { children?: unknown[] }, quotes?.[id])),
        element("div", [], { dataSlot: "details", dataStep: id }),
      ], {
        id: `ats-${id}`, tabIndex: -1,
        className: `${marked?.includes(id) ? "marked" : ""}${id === selected ? " selected" : ""}`,
      });
    });
  };
}

type StepSlots = Record<string, { tag: ReactNode; details: ReactNode }>;
const Steps = createContext<StepSlots>({});

function Slot({ name, step }: { name: string; step?: string }) {
  const slots = useContext(Steps)[step ?? ""];
  return name === "tag" ? slots?.tag : slots?.details;
}

type SlotProps = { "data-slot"?: string; "data-step"?: string; className?: string; children?: ReactNode };

const components = {
  h1: ({ node, ...props }: any) => <h3 {...props} />,
  table: ({ node, ...props }: any) => <div className="ats-table"><table {...props} /></div>,
  span: ({ "data-slot": slot, "data-step": step, className, children }: SlotProps) =>
    slot ? <Slot name={slot} step={step} /> : <span className={className}>{children}</span>,
  div: ({ "data-slot": slot, "data-step": step, children }: SlotProps) => slot ? <Slot name={slot} step={step} /> : <div>{children}</div>,
  a: ({ children }: SlotProps) => <span>{children}</span>,
  img: () => null,
};

const Content = memo(function Content({ reference, marked, quotes, selected }: {
  reference: AtsReference;
  marked?: string[];
  quotes?: Record<string, string>;
  selected?: string;
}) {
  return (
    <Markdown skipHtml remarkPlugins={[remarkTables, [remarkAts, reference.targets, marked, quotes, selected]]} components={components}>
      {reference.markdown}
    </Markdown>
  );
});

export function AtsExcerpt({ title, markdown }: { title: string; markdown: string }) {
  return (
    <blockquote className="ats-excerpt" aria-label={`Texto del ATS: ${title}`} tabIndex={0}>
      <Markdown skipHtml remarkPlugins={[remarkTables]} components={components}>{markdown}</Markdown>
    </blockquote>
  );
}

export function AtsDocument({ reference, marked, quotes, selected, steps }: {
  reference: AtsReference;
  marked?: string[];
  quotes?: Record<string, string>;
  selected?: string;
  steps: StepSlots;
}) {
  return (
    <Steps.Provider value={steps}>
      <Content reference={reference} marked={marked} quotes={quotes} selected={selected} />
    </Steps.Provider>
  );
}
