# zotero11-doctor

**Find the Zotero 11 breakage that fails silently — before your users do.**

Zotero 11 (released 2026-12-21, Firefox 140→153 platform jump) disables plugins that
haven't declared `11.*` compatibility. Worse, as the official developer notes put it,
many platform changes *"fail silently rather than throwing, so a plugin that appears
to load fine may still have dead handlers or elements stuck in the wrong state."*
A menu that never appears. An Export button that does nothing. No error anywhere.

`zotero11-doctor` statically scans your plugin source (or `.xpi`) and prints a
migration checklist sorted by severity: file, line, what's broken, how to fix it,
and a link to the official source for every rule. Dry-run only — it never modifies
your code and never runs Zotero.

## Usage

Requires Python 3.9+. No dependencies, single file.

```bash
# scan a source directory (Markdown report)
python3 zotero11_doctor.py path/to/your-plugin

# scan a built .xpi
python3 zotero11_doctor.py your-plugin.xpi

# JSON output, for CI
python3 zotero11_doctor.py path/to/your-plugin --format json

# exit code: 1 if any finding at/above --fail-on (default: high)
python3 zotero11_doctor.py path/to/your-plugin --fail-on critical
```

Example finding:

```
## [HIGH] ZD005 ownerGlobal was removed (now undefined, fails silently)
- Location: `addon/ui.js:42`
- Code: `let win = browser.ownerGlobal;`
- Fix: Use element.ownerDocument.defaultView (works in 10 and 11) or documentGlobal.
- Source: https://www.zotero.org/support/dev/zotero_11_for_developers
```

## Rules

Every rule is grounded in the official
[Zotero 11 for Developers](https://www.zotero.org/support/dev/zotero_11_for_developers)
page (or Zotero 10 page / a public issue, noted per finding).

| ID | Severity | What it catches |
|---|---|---|
| ZD000 | medium | No `strict_max_version` found — plugins with no max version will be disabled |
| ZD001 | critical | `strict_max_version` is not `11.*` (`*`, future, or lower — refused/disabled) |
| ZD002 | high | `hidden="false"` / `disabled="false"` etc. — boolean XUL attrs now match on presence alone, so `"false"` means **true** |
| ZD003 | high | `setAttribute('hidden', false)` — stringifies to `"false"`, same trap |
| ZD004 | medium | `getAttribute('hidden') == 'true'` — reflected value is now empty |
| ZD005 | high | `.ownerGlobal` — removed, returns `undefined` instead of throwing |
| ZD006 | high | `Zotero_Tabs._history` — moved to `Zotero.Session` |
| ZD007 | high | `getSelectedCollection()` — singular getter throws since Zotero 10 |
| ZD008 | high | `getSelectedLibraryID()` — same |
| ZD009 | medium | `reader.xhtml` / `note.xhtml` — separate reader/note windows removed |
| ZD010 | medium | `loadSubScript()` without `allowUnsafeURL` — works today only via a temporary pref |
| ZD011 | medium | `selectedID == 'zotero-pane'` — library tab id is no longer fixed |
| ZD012 | medium | `selectedType == 'library'` — misses `library-unloaded` tabs |
| ZD013 | medium | `<browser remote="false">` — now creates a **remote** browser |
| ZD014 | medium | `defineLazyServiceGetter` with interface-name string instead of `Ci.nsI…` |
| ZD015 | medium | `CheckboxStateChange` event — removed, use `command` |
| ZD016 | high | Sync login-manager APIs (`findLogins`, `addLogin`, …) — removed/throwing |
| ZD017 | high | `itemsView`/`collectionsView`/… accessed inside `onMainWindowLoad` — always `null` there now; use `onLibraryViewLoad` |

## How is this different from Zotero Plugins Atlas?

[Zotero Plugins Atlas](https://github.com/iliasbeshimov/zoteroplugins.org) answers the
*user's* question — "is this plugin compatible with Zotero 11?" — from the version range
in each plugin's manifest. `zotero11-doctor` answers the *maintainer's* question —
"where exactly in my code will Zotero 11 break, including the parts that fail
silently?" — by scanning source. They complement each other: Atlas tells you you're
listed as incompatible; the doctor tells you what to fix.

## Limitations (honest ones)

- Static regex scanning, not a full AST/semantic analysis. It can miss breakage
  hidden behind indirection, and a clean report does **not** guarantee compatibility.
  Always test in Zotero 11 before bumping `strict_max_version`.
- Comment lines are skipped; strings that merely mention a pattern may still flag.
- `onMainWindowLoad` detection is a brace-counting heuristic.

## Need the fixes done for you?

If your report is long and you'd rather not do the migration yourself, fixed-price
migration help is available — see the launch notes / contact the author. Typical
scope: apply all doctor findings, bump compatibility, and verify the plugin loads
and its menus/handlers work in Zotero 11.

## License

MIT (proposed — confirm before publishing).
