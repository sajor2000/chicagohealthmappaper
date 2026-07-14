# Biomedical Literature Search Protocol

## Status and scope

This protocol was frozen on 2026-07-14 before any search in this phase was
executed. PubMed is the authoritative discovery database. The six exact initial
queries and their immutable version records are in
`config/literature_queries.yml`. The search will run from database inception to
the execution date, with the date, original query, effective query, result
count, pagination offsets, PMIDs, and tool provenance captured for every query.

The review will include English-language human studies and relevant methods
papers. Eligible subject matter has urban or subregional geography and uses
EHR, claims, HIE, or clinical-network surveillance. Records must contribute to
at least one prespecified evidence use: disease mapping; life expectancy or
mortality; representativeness, denominator, or health-care-capture assessment;
or local planning and resource allocation.

Purely individual prediction models without geographic or public-health
relevance will be excluded. Records outside the stated language, population,
geography, data-system, or evidence-use scope may be retained only as
`background` when they provide necessary methods or interpretation context.

## Query control and amendments

Each query has a stable ID and one active, numbered version. The initial query
strings are frozen verbatim. A change must append a new numbered version with
its complete query string, freeze date, status, and amendment reason; no prior
version may be edited, replaced, or deleted. Any MeSH lookup or database syntax
translation will be recorded separately and will not silently replace the
original query. Every appended version must identify the approval record in
`approved_by` and record `screening_phase` as either `before_screening` or
`after_screening_started`. The initial prespecified freeze uses
`approval_status: initial_prespecified_freeze` and a null `approved_by`, because
no later amendment approval occurred; it records `screening_phase:
before_screening`. The null is the only policy exception: every version record
must otherwise contain nonempty `version`, `query`, `status`, `frozen_on`,
`amendment_reason`, `approved_by`, and `screening_phase` fields. Thus the
amendment history states who approved each actual
change and whether it occurred before or after screening began without
inventing an approver for the initial freeze.

An update search will be run immediately before scientific gate S6 and again
within 30 days of submission. Each update uses the then-active version, records
its inclusive date window, and preserves the same query-level provenance as the
initial search. Europe PMC may be used only as a labeled expansion for preprints
or records unavailable through PubMed.

## Screening workflow

Each deduplicated record receives one screening decision: `include`, `exclude`,
`background`, or `awaiting_full_text`. Title/abstract and full-text decisions
are retained as separate status fields so the history is not overwritten. An
excluded record must have exactly one explicit exclusion reason selected from a
controlled vocabulary. Notes may clarify that reason but may not substitute for
it. An inaccessible article remains `awaiting_full_text`; lack of access is not
negative evidence.

The screening record contains:

- stable record ID and PMID or other identifier;
- query ID and query version that retrieved the record;
- title/abstract and full-text statuses, reviewer, and decision date;
- exactly one exclusion reason when the final status is `exclude`;
- evidence-use categories, condition tags, and geography tags;
- full-text availability and Paperclip verification status; and
- free-text adjudication notes and amendment linkage, when applicable.

Conflicts are preserved until adjudication. Duplicate retrieval across queries
retains every query-to-record link. Scientific claims may advance to the
evidence matrix only after Paperclip full-text verification or verification
against an official primary source.
