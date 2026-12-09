import { createContext, useContext, type ComponentProps, type ReactNode } from "react";
import Markdown from "react-markdown";
import type { Root } from "mdast";
import { remarkTables } from "./remark-tables";

export type AtsReference = { markdown: string; targets: Record<string, string> };

function remarkAtsAnchors(targets: AtsReference["targets"], target?: string) {
  return (tree: Root) => {
    const ids = new Map(Object.entries(targets).map(([id, title]) => [title, id]));
    for (const node of tree.children) {
      if (node.type === "heading") {
        const title = node.children[0];
        const id = title?.type === "text" && ids.get(title.value);
        if (id) node.data = { hProperties: { id: `ats-${id}`, tabIndex: -1, className: id === target ? "ats-selected" : "" } };
      }
      if (node.type === "table") {
        for (const row of node.children) {
          const title = row.children[0]?.children[0];
          const id = title?.type === "text" && ids.get(title.value);
          if (id) row.data = { hProperties: { id: `ats-${id}`, tabIndex: -1, className: id === target ? "ats-selected" : "" } };
        }
      }
    }
  };
}

const DestinationDetails = createContext<ReactNode>(null);

function AtsRow({ node: _node, ...props }: ComponentProps<"tr"> & { node?: unknown }) {
  const details = useContext(DestinationDetails);
  return (
    <>
      <tr {...props} />
      {props.id === "ats-paso-9" && details && <tr><td colSpan={3}>{details}</td></tr>}
    </>
  );
}

export function AtsDocument({ reference, target, destinationDetails }: {
  reference: AtsReference;
  target?: string;
  destinationDetails: ReactNode;
}) {
  return (
    <DestinationDetails.Provider value={destinationDetails}>
      <article className="ats-document" aria-label="ATS completo de referencia">
        <Markdown
          skipHtml
          remarkPlugins={[remarkTables, [remarkAtsAnchors, reference.targets, target]]}
          components={{
            h1: ({ node, ...props }) => <h3 {...props} />,
            table: ({ node, ...props }) => <div className="ats-table"><table {...props} /></div>,
            tr: AtsRow,
            a: ({ children }) => <span>{children}</span>,
            img: () => null,
          }}
        >
          {reference.markdown}
        </Markdown>
      </article>
    </DestinationDetails.Provider>
  );
}
