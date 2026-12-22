/**
 * Plasmo background service worker entry.
 * Message handlers live in background/messages/* and are wired by @plasmohq/messaging.
 */
export {}

chrome.runtime.onInstalled.addListener(() => {
  if (chrome.sidePanel?.setPanelBehavior) {
    chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: false }).catch(() => {})
  }
})
