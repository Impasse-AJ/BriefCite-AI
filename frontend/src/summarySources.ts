import type { SummaryCitation } from "./types";

/** View data only: stored citations and their verification are never changed. */
export type SummarySourceGroup = {
  key: string;
  name: string;
  shortName: string;
  document: boolean;
  pages: number[];
  citations: SummaryCitation[];
  verifiedCount: number;
  unverifiedCount: number;
};

function documentReference(name: string): string {
  const reference = name.match(/\bDOC[-_ ]?(\d{1,3})(?=[_\s.\-]|$)/i)?.[1];
  return reference ? `DOC-${reference.padStart(2, "0")}` : name;
}

function sourceIdentity(citation: SummaryCitation) {
  if (citation.documentId || citation.documentName
      || ["DOCUMENT", "TEXT_BLOCK"].includes(citation.sourceKind)) {
    const name = citation.documentName || "Documento del expediente";
    const identity = citation.documentId
      || citation.documentName?.normalize("NFKC").toLocaleLowerCase("es").trim()
      || citation.sourceId;
    return { key: `document:${identity}`, name, shortName: documentReference(name), document: true };
  }
  const name = citation.sourceKind === "CASE" ? "Expediente"
    : citation.sourceKind === "CLIENT" ? "Cliente" : "Seguimiento";
  return { key: `source:${name}`, name, shortName: name, document: false };
}

export function groupSummaryCitations(citations: readonly SummaryCitation[]): SummarySourceGroup[] {
  const groups = new Map<string, SummarySourceGroup>();
  const fragments = new Map<string, Map<string, number>>();
  for (const citation of citations) {
    const identity = sourceIdentity(citation);
    let group = groups.get(identity.key);
    if (!group) {
      group = { ...identity, pages: [], citations: [], verifiedCount: 0, unverifiedCount: 0 };
      groups.set(identity.key, group);
      fragments.set(identity.key, new Map());
    }
    if (citation.pageNumber !== null && !group.pages.includes(citation.pageNumber)) {
      group.pages.push(citation.pageNumber);
    }
    // Several stored citation IDs can repeat a fragment. Pages are unioned for
    // the reference label; different quotes on the same page remain available.
    const fragmentKey = JSON.stringify([
      identity.document ? null : citation.sourceKind,
      identity.document ? null : citation.sourceId,
      citation.pageNumber, citation.quotedText,
    ]);
    const index = fragments.get(identity.key)!.get(fragmentKey);
    if (index === undefined) {
      fragments.get(identity.key)!.set(fragmentKey, group.citations.length);
      group.citations.push(citation);
    } else if (!citation.verified && group.citations[index].verified) {
      // A repeated fragment must still expose an unsuccessful verification.
      group.citations[index] = citation;
    }
  }
  for (const group of groups.values()) {
    group.pages.sort((a, b) => a - b);
    group.verifiedCount = group.citations.filter((citation) => citation.verified).length;
    group.unverifiedCount = group.citations.length - group.verifiedCount;
  }
  return [...groups.values()];
}

/** The inventory is a lookup list; statement references retain first-use order. */
export function sortSourceInventory(groups: readonly SummarySourceGroup[]): SummarySourceGroup[] {
  const compare = new Intl.Collator("es", { numeric: true, sensitivity: "base" });
  return [...groups].sort((first, second) => {
    if (first.document !== second.document) return first.document ? -1 : 1;
    // Non-document sources keep their original order after the documents.
    if (!first.document) return 0;
    return compare.compare(first.shortName, second.shortName)
      || compare.compare(first.name, second.name);
  });
}

function pageRanges(pages: readonly number[]): string {
  const ranges: string[] = [];
  let first = pages[0];
  let last = first;
  for (const page of pages.slice(1)) {
    if (page === last + 1) last = page;
    else { ranges.push(first === last ? `${first}` : `${first}–${last}`); first = page; last = page; }
  }
  if (first !== undefined) ranges.push(first === last ? `${first}` : `${first}–${last}`);
  return ranges.join(", ");
}

export function sourceGroupLabel(group: SummarySourceGroup): string {
  if (!group.pages.length) return group.shortName;
  return `${group.shortName}, ${group.pages.length === 1 ? "p." : "pp."} ${pageRanges(group.pages)}`;
}

export function sourceGroupPages(group: SummarySourceGroup): string {
  if (!group.pages.length) return "";
  const pages = new Intl.ListFormat("es", { style: "long", type: "conjunction" })
    .format(group.pages.map(String));
  return `${group.pages.length === 1 ? "página" : "páginas"} ${pages}`;
}

export function sourceGroupAriaLabel(group: SummarySourceGroup): string {
  const count = group.citations.length;
  const verification = group.unverifiedCount
    ? `${count} ${count === 1 ? "cita" : "citas"}, ${group.unverifiedCount} ${group.unverifiedCount === 1 ? "no verificada" : "no verificadas"}`
    : `${count} ${count === 1 ? "cita verificada" : "citas verificadas"}`;
  return `Fuente: ${group.shortName}${group.pages.length ? `, ${sourceGroupPages(group)}` : ""}, ${verification}`;
}
