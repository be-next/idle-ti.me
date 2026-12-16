// Redirect pages of moved URLs (templates/internal/alias.html): go to the new
// address, keeping the #fragment that a meta refresh would drop. A file rather
// than Zola's inline script, which the Content-Security-Policy doesn't allow.
location.replace(document.currentScript.dataset.target + location.hash);
