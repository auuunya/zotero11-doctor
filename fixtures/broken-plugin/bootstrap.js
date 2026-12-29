function onMainWindowLoad({ window }) {
  let tree = window.ZoteroPane.itemsView;
  let btn = window.document.createElement("toolbarbutton");
  btn.setAttribute('hidden', false);
  menu.setAttribute("disabled", "false");
}
function exportCSV(browser) {
  let win = browser.ownerGlobal;
  let col = ZoteroPane.getSelectedCollection();
  let hist = Zotero_Tabs._history;
  Services.scriptloader.loadSubScript(url, scope);
  openWindow("chrome://zotero/content/reader.xhtml");
}
