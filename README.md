# Group publication list

Builds the publication page embedded in the group website
(https://sites.google.com/view/qcvu/publications).

Which papers are included:
- every DOI on the public ORCID record of each person in `data/config.json`;
- plus the works OpenAlex links to that ORCID from `openalex_since` onwards.
  This picks up papers that are not on ORCID yet. Set the year after any period
  where OpenAlex has merged a namesake into the ORCID.

Paper details (authors, journal, volume, pages) come from OpenAlex.

Preprints, datasets, supporting information, errata and replies are left out.
To change what is included, edit `data/config.json`:
- `exclude_dois`: papers to hide;
- `extra_dois`: papers to add by hand;
- `types`: which kinds of work to include;
- `name_fixes`: corrected author names, e.g. `{"Wrong Name": "Right Name"}`.
  Group members (`people`) are always shown under their configured name.

Build the page:

```bash
python3 scripts/build_publications.py --report
```

On GitHub, `.github/workflows/update.yml` rebuilds the page every Monday,
after every change to `data/` or `scripts/`, and on demand (Actions tab →
"Update publication list" → Run workflow). GitHub Pages serves `docs/` from
`main`.

This writes `docs/index.html`. `--report` lists DOIs found on only one of the two
sources. Optional TOC graphics go in `docs/toc/<doi with / replaced by _>.png`.
