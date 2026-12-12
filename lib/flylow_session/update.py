# -*- coding: utf-8 -*-
"""What Update & Reload should do with the extension's Git folder.
Pure Python, so pytest runs it.

The Git work itself is in flylow_session.gitsync (IronPython). It
reports the facts below; decide() turns them into one of these actions:

    UPDATE      fast-forward to GitHub's latest, then reload
    UP_TO_DATE  nothing new, just reload
    SKIP        can't update safely (local edits, local commits, no
                tracking branch, not a Git install): say why, reload anyway

Only ever a fast-forward. Anything that would need a merge, or would
overwrite a file someone edited in the install folder, is left alone.
"""

UPDATE = "update"
UP_TO_DATE = "up_to_date"
SKIP = "skip"

MAX_LISTED = 8      # changes listed in the "Updated" note


def decide(is_repo=True, tracking=True, ahead=0, behind=0, dirty=False):
    """(action, reason). reason is None unless the action is SKIP."""
    if not is_repo:
        return SKIP, (u"This copy of FlyLowBeTools wasn't installed with "
                      u"Git (pyrevit extend ui), so it can't update itself.")
    if not tracking:
        return SKIP, (u"The install folder isn't following a GitHub "
                      u"branch, so there's nothing to update from.")
    if not behind:
        return UP_TO_DATE, None
    if ahead:
        return SKIP, (u"The install folder has {0} change(s) of its own "
                      u"that aren't on GitHub, so updating would need a "
                      u"merge. Left as it is.".format(ahead))
    if dirty:
        return SKIP, (u"Files in the install folder were edited by hand. "
                      u"Updating would overwrite them, so it was left as "
                      u"it is.")
    return UPDATE, None


def updated_message(changes, old_sha, new_sha):
    """The note shown after a successful update. changes: newest-first
    list of one-line commit messages."""
    lines = [u"Updated FlyLowBeTools ({0} → {1}).".format(
        short(old_sha), short(new_sha))]
    if changes:
        lines.append(u"")
        lines.append(u"What's new:")
        for text in changes[:MAX_LISTED]:
            lines.append(u"• " + text)
        if len(changes) > MAX_LISTED:
            lines.append(u"• …and {0} more".format(
                len(changes) - MAX_LISTED))
    lines.append(u"")
    lines.append(u"Reloading now.")
    return u"\n".join(lines)


def skipped_message(reason):
    return u"{0}\n\nReloading without updating.".format(reason)


def failed_message(error):
    return (u"Unable to check GitHub for updates ({0}). Check the network "
            u"connection, then click Update & Reload again.\n\nReloading "
            u"without updating.".format(error))


def short(sha):
    return (sha or u"")[:7]
