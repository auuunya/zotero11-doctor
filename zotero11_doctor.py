#!/usr/bin/env python3
"""zotero11-doctor: static scanner for Zotero 11 plugin migration breakage.

Dry-run only: reads a plugin source directory or .xpi, never modifies code,
never runs Zotero. Stdlib only, Python 3.9+.
"""
import argparse, json, re, sys, zipfile
from pathlib import Path

OFFICIAL = "https://www.zotero.org/support/dev/zotero_11_for_developers"
OFFICIAL10 = "https://www.zotero.org/support/dev/zotero_10_for_developers"

# rule_id, severity, regex, title, fix, source
RULES = [
 ("ZD001","critical",r'"strict_max_version"\s*:\s*"(?P<v>[^"]*)"',
  "strict_max_version is not 11.*",
  "After confirming compatibility, set strict_max_version to \"11.*\". \"*\"/missing or a future version will be disabled; lower values are refused by stable Zotero 11.",
  OFFICIAL),
 ("ZD002","high",r'\b(hidden|collapsed|selected|disabled|checked)\s*=\s*["\']false["\']',
  "Boolean XUL attribute set to \"false\" (presence alone now means true)",
  "Remove the attribute to mean false, or use toggleAttribute(name, bool) / the boolean property. hidden=\"false\" now HIDES the element.",
  OFFICIAL),
 ("ZD003","high",r"setAttribute\(\s*['\"](hidden|collapsed|selected|disabled|checked)['\"]\s*,\s*(false|['\"]false['\"])",
  "setAttribute(..., false) stringifies to \"false\" and now means true",
  "Use toggleAttribute(name, force) with a real boolean, or elem.hidden/disabled/checked property.",
  OFFICIAL),
 ("ZD004","medium",r"getAttribute\(\s*['\"](hidden|collapsed|selected|disabled|checked)['\"]\s*\)\s*===?\s*['\"]true['\"]",
  "getAttribute(...) == 'true' no longer matches (reflected value is empty)",
  "Use hasAttribute('hidden') instead; in CSS/querySelector use [hidden] not [hidden=\"true\"].",
  OFFICIAL),
 ("ZD005","high",r'\.ownerGlobal\b',
  "ownerGlobal was removed (now undefined, fails silently)",
  "Use element.ownerDocument.defaultView (works in 10 and 11) or documentGlobal.",
  OFFICIAL),
 ("ZD006","high",r'Zotero_Tabs\._history\b',
  "Zotero_Tabs._history moved",
  "It moved to Zotero.Session; underscore-prefixed internals are not a stable API — check current Zotero source before relying on it.",
  "https://github.com/jaehho/zotero-citegraph/issues/33"),
 ("ZD007","high",r'\bgetSelectedCollection\s*\(',
  "Singular getSelectedCollection() throws (since Zotero 10)",
  "Use getSelectedCollections() (plural) and handle multiple selected collections.",
  OFFICIAL10),
 ("ZD008","high",r'\bgetSelectedLibraryID\s*\(',
  "Singular getSelectedLibraryID() throws (since Zotero 10)",
  "Use getSelectedLibraryIDs() (plural).",
  OFFICIAL10),
 ("ZD009","medium",r'\b(reader|note)\.xhtml\b',
  "reader.xhtml / note.xhtml windows were removed in Zotero 11",
  "Reader/note now open as tabs in a main window. Zotero.Reader.open() with openInWindow returns a ReaderTab, not a ReaderWindow.",
  OFFICIAL),
 ("ZD010","medium",r'\bloadSubScript\s*\(',
  "loadSubScript() without allowUnsafeURL (works today only via a temporary pref)",
  "Use Services.scriptloader.loadSubScriptWithOptions(url, { target, allowUnsafeURL: true }). The allow_unsafe_subscript_loads pref will be disabled.",
  OFFICIAL),
 ("ZD011","medium",r"selectedID\s*===?\s*['\"]zotero-pane['\"]",
  "Library tab id is no longer always 'zotero-pane'",
  "Use Zotero_Tabs.selectedIsLibrary, or Zotero_Tabs.isLibraryTab(id) for other tabs.",
  OFFICIAL),
 ("ZD012","medium",r"selectedType\s*===?\s*['\"]library['\"]",
  "selectedType == 'library' misses unloaded library tabs",
  "Unloaded library tabs have type 'library-unloaded'. Prefer Zotero_Tabs.selectedIsLibrary / isLibraryTab(id).",
  OFFICIAL),
 ("ZD013","medium",r'\bremote\s*=\s*["\']false["\']',
  "<browser remote=\"false\"> now creates a REMOTE browser",
  "Omit the remote attribute entirely for a non-remote browser.",
  OFFICIAL),
 ("ZD014","medium",r'defineLazyServiceGetters?\([^)]*["\']nsI\w+["\']',
  "defineLazyServiceGetter requires an nsIID, not an interface name string",
  "Pass Ci.nsIIOService instead of \"nsIIOService\".",
  OFFICIAL),
 ("ZD015","medium",r'CheckboxStateChange',
  "CheckboxStateChange event was removed",
  "Listen for 'command' instead (note: it fires only on user interaction).",
  OFFICIAL),
 ("ZD016","high",r'\b(findLogins|searchLogins|addLogin|modifyLogin|removeLogin)\s*\(',
  "Synchronous login-manager API removed / now throws",
  "Use the Async-suffixed equivalents, e.g. await searchLoginsAsync({...}).",
  OFFICIAL),
]
COMPILED = [(r[0],r[1],re.compile(r[2]),r[3],r[4],r[5]) for r in RULES]
SEV_ORDER = {"critical":0,"high":1,"medium":2,"low":3}
TEXT_EXT = {".js",".mjs",".ts",".tsx",".json",".xhtml",".html",".xml",".css",".rdf"}
SKIP_DIRS = {"node_modules",".git","build","dist",".scaffold"}

def iter_files(target):
    p = Path(target)
    if p.is_file() and p.suffix.lower() in (".xpi",".zip"):
        with zipfile.ZipFile(p) as z:
            for name in z.namelist():
                if Path(name).suffix.lower() in TEXT_EXT and not name.endswith("/"):
                    try: yield name, z.read(name).decode("utf-8","replace")
                    except Exception: pass
    elif p.is_dir():
        for f in sorted(p.rglob("*")):
            if f.is_file() and f.suffix.lower() in TEXT_EXT and not (set(f.parts) & SKIP_DIRS):
                yield str(f.relative_to(p)), f.read_text("utf-8","replace")
    else:
        sys.exit(f"error: {target} is not a directory or .xpi file")

def scan(target):
    findings, seen_manifest = [], False
    for name, text in iter_files(target):
        lines = text.splitlines()
        in_main_load, depth, started = False, 0, False
        for i, line in enumerate(lines, 1):
            stripped = line.strip()
            if stripped.startswith(("//","*","/*")):  # skip comment lines
                continue
            # track onMainWindowLoad body by brace counting (heuristic)
            if re.search(r'\bonMainWindowLoad\b', line) and ("function" in line or "=>" in line or "async" in line or ":" in line):
                in_main_load, depth, started = True, 0, False
            if in_main_load:
                depth += line.count("{") - line.count("}")
                if "{" in line: started = True
                if started and depth <= 0: in_main_load = False
                elif re.search(r'\b(itemsView|collectionsView|itemPane|tagSelector)\b', line):
                    findings.append(mk("ZD017","high",name,i,line,
                        "Library view accessed inside onMainWindowLoad (always null there in Zotero 11)",
                        "onMainWindowLoad runs before any library view exists. Move this to onLibraryViewLoad({ window, libraryView }).",
                        OFFICIAL))
            for rid, sev, rx, title, fix, src in COMPILED:
                m = rx.search(line)
                if not m: continue
                if rid == "ZD001":
                    seen_manifest = True
                    if m.group("v") == "11.*": continue
                if rid == "ZD010" and "allowUnsafeURL" in "".join(lines[i-1:i+2]): continue
                findings.append(mk(rid,sev,name,i,line,title,fix,src))
    if not seen_manifest:
        findings.append(mk("ZD000","medium","manifest.json",0,"",
            "No strict_max_version found (no manifest.json scanned, or field missing)",
            "Declare \"strict_max_version\": \"11.*\" in manifest.json after confirming compatibility; plugins with no maximum version will be disabled.",
            OFFICIAL))
    findings.sort(key=lambda f:(SEV_ORDER[f["severity"]], f["file"], f["line"]))
    return findings

def mk(rid,sev,file,line,code,title,fix,src):
    return {"rule":rid,"severity":sev,"file":file,"line":line,"code":code.strip()[:160],
            "title":title,"fix":fix,"source":src}

def render_md(target, findings):
    counts = {s:sum(1 for f in findings if f["severity"]==s) for s in SEV_ORDER}
    out = [f"# zotero11-doctor report: {target}","",
           f"**{len(findings)} finding(s)** — critical {counts['critical']}, high {counts['high']}, medium {counts['medium']}.",
           "Static scan only (dry-run): nothing was modified and Zotero was not run. "
           "A clean report does not guarantee compatibility — test in Zotero 11.",""]
    if not findings:
        out.append("No known Zotero 11 migration issues found. Still test in Zotero 11 before bumping strict_max_version.")
    for f in findings:
        loc = f"{f['file']}:{f['line']}" if f["line"] else f["file"]
        out += [f"## [{f['severity'].upper()}] {f['rule']} {f['title']}", f"- Location: `{loc}`"]
        if f["code"]: out.append(f"- Code: `{f['code']}`")
        out += [f"- Fix: {f['fix']}", f"- Source: {f['source']}", ""]
    return "\n".join(out)

def main():
    ap = argparse.ArgumentParser(prog="zotero11-doctor",
        description="Scan a Zotero plugin (source dir or .xpi) for Zotero 11 migration breakage. Dry-run, read-only.")
    ap.add_argument("target", help="plugin source directory or .xpi file")
    ap.add_argument("--format", choices=["md","json"], default="md")
    ap.add_argument("--fail-on", choices=["critical","high","medium","never"], default="high",
                    help="exit 1 if a finding at/above this severity exists (default: high)")
    a = ap.parse_args()
    findings = scan(a.target)
    if a.format == "json":
        print(json.dumps({"target":a.target,"findings":findings}, indent=2, ensure_ascii=False))
    else:
        print(render_md(a.target, findings))
    if a.fail_on != "never" and any(SEV_ORDER[f["severity"]] <= SEV_ORDER[a.fail_on] for f in findings):
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
