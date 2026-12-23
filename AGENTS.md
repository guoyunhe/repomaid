# Agent Guidelines

## Documentation

- Keep the AppStream `<summary>` and `<description>` in
  `data/me.guoyunhe.repomaid.metainfo.xml` synchronized with the overview and feature
  list in `README.md`, including the `zh_CN` and `zh_TW` translations. Whenever
  user-facing features are added, removed, or changed in `README.md`, update the
  AppStream metadata to match.
- Validate AppStream metadata after edits with
  `appstreamcli validate --no-net data/me.guoyunhe.repomaid.metainfo.xml`.
