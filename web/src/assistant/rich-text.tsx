import Markdown, { type Components } from "react-markdown";
import { listingUrl } from "@/lib/safe-url";

const components: Components = {
  p: ({ children }) => <p className="break-words whitespace-pre-line not-first:mt-2">{children}</p>,
  ul: ({ children }) => <ul className="mt-1 list-disc pl-5">{children}</ul>,
  ol: ({ children, start }) => (
    <ol start={start} className="mt-1 list-decimal pl-5">
      {children}
    </ol>
  ),
  a: ({ href, children }) => {
    const url = listingUrl(href ?? null);
    if (!url) return children;
    return (
      <a href={url} target="_blank" rel="noopener noreferrer" className="break-words font-medium text-accent underline">
        {children}
        <span className="sr-only"> (opens in a new tab)</span>
      </a>
    );
  },
};
const heading: Components["p"] = ({ children }) => <p className="font-bold not-first:mt-3">{children}</p>;
for (const level of ["h1", "h2", "h3", "h4", "h5", "h6"] as const) components[level] = heading;

/**
 * What a model wrote, which can repeat anything a listing says. Only text, lists and emphasis come
 * through: no HTML, no pictures, and links only to the listing site.
 */
export function RichText({ children }: { children: string }) {
  return (
    <Markdown
      skipHtml
      unwrapDisallowed
      allowedElements={["p", "br", "strong", "em", "ul", "ol", "li", "a", "code", "h1", "h2", "h3", "h4", "h5", "h6"]}
      components={components}
    >
      {children}
    </Markdown>
  );
}
