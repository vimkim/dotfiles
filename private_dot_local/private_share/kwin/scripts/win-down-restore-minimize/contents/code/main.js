function restoreOrMinimize() {
    const w = workspace.activeWindow;
    if (!w || w.desktopWindow || w.dock) {
        return;
    }
    if (w.fullScreen) {
        w.fullScreen = false;
    } else if (w.tile) {
        if (typeof w.tile.unmanage === "function") {
            w.tile.unmanage(w);
        } else {
            w.tile = null;
        }
    } else if (w.maximizeMode !== 0) {
        w.setMaximize(false, false);
    } else if (w.minimizable) {
        w.minimized = true;
    }
}

registerShortcut(
    "Window Restore or Minimize",
    "Restore or Minimize Window (Windows-like)",
    "Meta+Down",
    restoreOrMinimize
);
