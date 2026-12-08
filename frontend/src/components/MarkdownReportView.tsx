import React from "react";

export function MarkdownReportView({ markdown }: { markdown: string }) {
  const lines = markdown.split("\n");
  const blocks: React.ReactNode[] = [];
  let i = 0;

  const renderInline = (text: string) => {
    const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
    return parts.map((p, idx) => {
      if (p.startsWith("**") && p.endsWith("**")) {
        return (
          <strong key={idx} className="text-stone-900 dark:text-white font-semibold">
            {p.slice(2, -2)}
          </strong>
        );
      }
      if (p.startsWith("`") && p.endsWith("`")) {
        return (
          <code
            key={idx}
            className="px-1.5 py-0.5 rounded bg-[#edf5f0] dark:bg-emerald-950 border border-[#bdd8c8] dark:border-emerald-800 text-[#1b4d3e] dark:text-emerald-300 font-mono text-[11px]"
          >
            {p.slice(1, -1)}
          </code>
        );
      }
      return <React.Fragment key={idx}>{p}</React.Fragment>;
    });
  };

  while (i < lines.length) {
    const line = lines[i].trim();
    if (!line) {
      i++;
      continue;
    }

    if (line.startsWith("# ")) {
      blocks.push(
        <h1 key={i} className="text-xl font-bold text-stone-900 dark:text-white border-b border-[#ddd4be] dark:border-[#213d31] pb-2">
          {line.slice(2)}
        </h1>
      );
      i++;
    } else if (line.startsWith("## ")) {
      blocks.push(
        <h2 key={i} className="text-xs font-bold uppercase tracking-wider text-[#1b4d3e] dark:text-emerald-400 pt-3">
          {line.slice(3)}
        </h2>
      );
      i++;
    } else if (line.startsWith("|")) {
      const tableLines: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith("|")) {
        tableLines.push(lines[i].trim());
        i++;
      }
      const parseRow = (r: string) =>
        r
          .slice(1, -1)
          .split("|")
          .map((c) => c.trim());
      const headers = parseRow(tableLines[0]);
      const dataRows = tableLines.slice(2).map(parseRow);
      blocks.push(
        <div key={`tbl-${i}`} className="overflow-x-auto border border-[#ddd4be] dark:border-[#213d31] rounded-xl">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#ece4d0] dark:bg-[#0f1e18] text-stone-700 dark:text-slate-300 border-b border-[#ddd4be] dark:border-[#213d31]">
              <tr>
                {headers.map((h, hIdx) => (
                  <th key={hIdx} className="px-3 py-2 font-semibold">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[#ece5d5] dark:divide-[#1e352b] bg-[#fcf9f1] dark:bg-[#13241d]">
              {dataRows.map((row, rIdx) => (
                <tr key={rIdx} className="hover:bg-[#f4efe1] dark:hover:bg-[#182e25]">
                  {row.map((cell, cIdx) => (
                    <td key={cIdx} className="px-3 py-2 text-stone-700 dark:text-slate-300">
                      {renderInline(cell)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    } else if (line.startsWith("- ")) {
      const listItems: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith("- ")) {
        listItems.push(lines[i].trim().slice(2));
        i++;
      }
      blocks.push(
        <ul key={`ul-${i}`} className="list-disc pl-5 space-y-1 text-xs text-stone-700 dark:text-slate-300">
          {listItems.map((it, idx) => (
            <li key={idx}>{renderInline(it)}</li>
          ))}
        </ul>
      );
    } else {
      blocks.push(
        <p key={i} className="text-xs text-stone-700 dark:text-slate-300 leading-relaxed">
          {renderInline(line)}
        </p>
      );
      i++;
    }
  }

  return <div className="space-y-3">{blocks}</div>;
}
