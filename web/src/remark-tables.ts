import { gfmTable } from "micromark-extension-gfm-table";
import { gfmTableFromMarkdown } from "mdast-util-gfm-table";
import type { Processor } from "unified";

// GFM completo usa lookbehind en autolinks, ausente en WebKitGTK 2.32.
export function remarkTables(this: Processor) {
  const data = this.data() as {
    micromarkExtensions?: ReturnType<typeof gfmTable>[];
    fromMarkdownExtensions?: ReturnType<typeof gfmTableFromMarkdown>[];
  };
  (data.micromarkExtensions ??= []).push(gfmTable());
  (data.fromMarkdownExtensions ??= []).push(gfmTableFromMarkdown());
}
