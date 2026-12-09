import { createContext, memo, useContext, type ReactNode } from "react";
import Markdown from "react-markdown";
import type { PhrasingContent, Root, RootContent, Table, TableCell } from "mdast";
import type { AtsReference } from "./api";
import { remarkTables } from "./remark-tables";

// mdast convierte un párrafo con `hName` en ese elemento HTML.
function element(hName: string, children: unknown[], hProperties = {}) {
  return { type: "paragraph", children, data: { hName, hProperties } } as RootContent;
}

const cellText = (cell?: TableCell) => cell?.children.map((node) => "value" in node ? node.value : "").join("") ?? "";

function highlight(children: PhrasingContent[], quote?: string | null) {
  if (!quote) return children;
  return children.flatMap((node): unknown[] => {
    const start = node.type === "text" ? node.value.indexOf(quote) : -1;
    if (node.type !== "text" || start < 0) return [node];
    return [
      { type: "text", value: node.value.slice(0, start) },
      element("mark", [{ type: "text", value: quote }]),
      { type: "text", value: node.value.slice(start + quote.length) },
    ];
  });
}

// Las tablas «1. Paso | Riesgos | Medidas» se muestran como lista. Las demás siguen como tablas.
function stepList(table: Table, quote?: string | null) {
  const steps = table.children.slice(1).map((row) => ({ row, match: cellText(row.children[0]).match(/^(\d+)\.\s+(.+)$/) }));
  if (!steps.length || steps.some(({ row, match }) => !match || row.children.length !== 3)) return table;
  return element("ol", steps.map(({ row, match }) => {
    const [, number, title] = match!;
    const destination = number === "9";
    return element("li", [
      element("span", [{ type: "text", value: number }], { className: "step-number" }),
      element("div", [
        element("h4", [
          { type: "text", value: title },
          ...(destination ? [element("span", [], { dataSlot: "tag" })] : []),
        ]),
        element("p", [
          { type: "strong", children: row.children[1].children },
          { type: "text", value: " " },
          ...(destination ? highlight(row.children[2].children, quote) : row.children[2].children),
        ]),
        ...(destination ? [element("div", [], { dataSlot: "details" })] : []),
      ]),
    ], { id: `ats-paso-${number}`, tabIndex: -1, className: destination ? "destination" : "" });
  }), { className: "steps" });
}

function remarkAts(targets: AtsReference["targets"], quote?: string | null) {
  return (tree: Root) => {
    const ids = new Map(Object.entries(targets).map(([id, title]) => [title, id]));
    // El primer título es el nombre del archivo importado.
    if (tree.children[0]?.type === "heading") {
      const title = tree.children[0].children[0];
      if (title?.type !== "text" || !ids.has(title.value)) tree.children.shift();
    }
    tree.children = tree.children.map((node) => {
      if (node.type === "table") return stepList(node, quote);
      if (node.type === "heading") {
        const title = node.children[0];
        const id = title?.type === "text" && ids.get(title.value);
        if (id) node.data = { hProperties: { id: `ats-${id}`, tabIndex: -1 } };
      }
      return node;
    });
  };
}

const Destination = createContext<{ tag: ReactNode; details: ReactNode }>({ tag: null, details: null });

function Slot({ name }: { name: string }) {
  const { tag, details } = useContext(Destination);
  return name === "tag" ? tag : details;
}

type SlotProps = { "data-slot"?: string; className?: string; children?: ReactNode };

const components = {
  h1: ({ node, ...props }: any) => <h3 {...props} />,
  table: ({ node, ...props }: any) => <div className="ats-table"><table {...props} /></div>,
  span: ({ "data-slot": slot, className, children }: SlotProps) =>
    slot ? <Slot name={slot} /> : <span className={className}>{children}</span>,
  div: ({ "data-slot": slot, children }: SlotProps) => slot ? <Slot name={slot} /> : <div>{children}</div>,
  a: ({ children }: SlotProps) => <span>{children}</span>,
  img: () => null,
};

const Content = memo(function Content({ reference, quote }: { reference: AtsReference; quote?: string | null }) {
  return (
    <Markdown skipHtml remarkPlugins={[remarkTables, [remarkAts, reference.targets, quote]]} components={components}>
      {reference.markdown}
    </Markdown>
  );
});

export function AtsDocument({ reference, quote, tag, details }: {
  reference: AtsReference;
  quote?: string | null;
  tag: ReactNode;
  details: ReactNode;
}) {
  return (
    <Destination.Provider value={{ tag, details }}>
      <Content reference={reference} quote={quote} />
    </Destination.Provider>
  );
}
