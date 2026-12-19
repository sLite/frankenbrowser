# Workspace behavior to preserve

Frankenbrowser enables `FrankenbrowserWorkspaces` in its native Linux launcher.
These behaviors guide patch review and the focused automated suites.

- Each workspace owns a persistent storage partition. Renaming or switching
  preserves its identity and logins. Bookmarks, passwords, history and
  extensions remain profile-wide.
- The active workspace controls tab visibility, tab search and new navigation.
  Background openers retain their original identity without stealing focus.
  Hidden tabs stay hidden across horizontal and vertical layouts.
- Restart restores workspace and container associations. Pinned tabs and
  [Essentials](essentials.md) retain their saved addresses across navigation.
- Deletion closes the workspace's tabs and popups and honors cancellation.
  Cleanup must finish or resume safely after interruption. Deleted identities
  cannot be reused for another workspace.
- Ctrl+Shift+C copies the current URL. Settings opens in a workspace tab.
  The vertical tab Clear action preserves protected and selected tabs.

The default build disables optional Brave products including local AI.
The semantic tab search test can skip in that configuration. Automated
browser tests still exercise normal tab search, login isolation and restart.
Release-specific evidence belongs in [upgrade history](upgrade-history.md).
