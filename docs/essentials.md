# Essentials

Essentials are saved app tiles for one workspace. They appear above the normal
tabs in the vertical sidebar. Home and Work have independent tiles, even when
both use the same website. Opening a tile always uses its workspace's container.

## Using Essentials

1. Open a website in the desired workspace.
2. Right-click its tab and choose **Add to Essentials**. The existing page becomes
   a tile; its navigation history, login and page state stay intact.
3. Click the tile to select its page. If the page is closed, the tile opens its
   saved pinned address. Repeated clicks reuse the existing page in that window.

Right-click a tile for these actions:

| Action | Result |
| --- | --- |
| Edit Essential | Change the tile name and pinned address. The live page stays where it is. |
| Reset to pinned address | Open/select the page and load the saved address fresh, even when the page already shows it. |
| Use current page as pinned address | Save the live page's current HTTP(S) address as the tile's address. |
| Unload page | Close the live page and retain the tile. The site's unsaved-changes prompt still applies. |
| Move earlier / Move later | Reorder the saved tiles. Dragging within the shelf also reorders them. |
| Remove from Essentials | Remove the tile and return any live pages to ordinary, unpinned tabs. |

Ctrl+W closes the active page normally and leaves its tile available. Tiles do
not create a second copy of a live page in the same window. Different browser
windows may each have a page for the same tile, while sharing that workspace's
site storage.

The shelf adapts to the sidebar width, including collapsed vertical tabs. At
most three rows are shown at once; additional tiles scroll. Tab focuses tiles;
arrow keys, Home and End move between them, and Enter/Space activates them.
Horizontal tab mode uses native pinned tabs for live Essentials; the saved
definitions remain available when switching back to vertical tabs.

Only HTTP and HTTPS pinned addresses are supported. There is a limit of 64
tiles per workspace. Names are limited to 256 UTF-8 bytes and addresses to 8192
bytes. Site icons come from the browser's favicon cache, with a native fallback
icon when no cached favicon exists.

Deleting a workspace closes its pages and removes its Essential definitions
along with its container/site data. Canceling a deletion preserves the definitions.
Bookmarks, history, passwords and extensions retain their existing profile scope.

## Persistence

The workspace preference snapshot is now version 2. Each workspace owns an
ordered list of Essential IDs, names and starting URLs. Loading a version 1
snapshot preserves its workspace/container IDs; the first write saves the old
snapshot under `frankenbrowser.workspaces.state_before_essentials` before writing
version 2. Older Frankenbrowser builds cannot read version 2; use a separate test
profile when comparing builds. The backup is for deliberate recovery, not an
automatic downgrade mechanism.

A live Essential is a native pinned tab with an additional stable ID. The ID
follows the native tab handle across discarded/replaced page contents. Native
session and recently-closed-tab metadata carry that association through restore;
the saved definition remains the authority for workspace ownership. A mismatched
container or removed definition cannot acquire an Essential association.

When a window has no remembered tab for a workspace, for example after a restart,
switching to that workspace selects its first Essential, opening it if needed.

Normal browser session settings control whether live pages return on startup.
Saved tiles return regardless; unloaded tiles do not automatically open pages.
Restoring an existing session keeps a live page's current navigation rather than
resetting it to the tile's pinned address.

## Pinned tabs

Ordinary pinned tabs remember the address they had when pinned. Their tab
context menu offers the same **Reset to pinned address** and **Use current page
as pinned address** entries as Essentials; reset is always available and loads
the saved address fresh. The address survives repeated restarts, even after the
restored tab navigates elsewhere, and is forgotten when the tab is unpinned.
Tabs that were already pinned before this feature adopt their restored page.

**Unload page** in a pinned tab's menu frees its page but keeps the tab in place;
selecting it again reloads that page. Unloading the shown tab first selects the
nearest tab of its workspace, or a new tab if there is none.

With vertical tabs, the line above unpinned tabs ends in a **Clear** button, as
in Zen. It closes the current workspace's unpinned tabs but keeps the current
tab, other selected tabs, the rest of the current split view, and tabs that are
playing audio (even muted), showing Picture-in-Picture or using the camera,
microphone or screen capture. Closed tabs can be reopened with **Ctrl+Shift+T**.
Closing every tab of a group asks first, as **Close other tabs** does. The line
appears whenever the workspace has unpinned tabs; without pinned tabs it sits at
the top of the strip. A collapsed strip shows only the line.

Zen import remains deferred. Essentials are implemented directly in the browser;
they do not depend on an extension or a Zen profile.
