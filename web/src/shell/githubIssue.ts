// SPDX-License-Identifier: AGPL-3.0-or-later
const NEW_ISSUE = 'https://github.com/DawidAdamski/kaleta/issues/new';
const MAX_TITLE = 120;

export interface IssueDetails {
  readonly summary: string;
  readonly version: string;
  readonly route: string;
  readonly eventIds: readonly string[];
}

/** The prefilled public issue form: ids and versions, and the member's own summary. */
export function githubIssueUrl(details: IssueDetails): string {
  const query = new URLSearchParams({
    template: 'bug.yml',
    title: `[Bug]: ${details.summary}`.slice(0, MAX_TITLE),
    version: details.version,
    route: details.route,
    events: details.eventIds.join(', '),
  });
  return `${NEW_ISSUE}?${query.toString()}`;
}
