# UX standards

How every FlyLowBeTools tool **behaves**. [ui-standards.md](ui-standards.md) covers how tools look (colours, icons, tagline, magenta); this page covers wording, clicks, grids, windows, feedback and mistakes. Both apply to **every pyRevit tool**, new and existing. When a change touches a tool that breaks one of these rules, bring it in line in the same piece of work, or list the gap at the end of this page.

Each rule is checked against published guidance from Nielsen Norman Group (NN/g), Microsoft's Windows desktop guidelines and Autodesk's Revit API UI guidelines. **Verified** means a source says it; **Inferred** means it is our reading of a source that doesn't say it outright. Sources are listed at the end (all opened 2026-12-10).

## 1. Speak Revit's language

A Revit user should never have to learn a new word or a new habit to use our tools.

- **Use Revit's own names** for Revit things: Category, Family and Type, Workset, Phase, Level, Schedule. Verified: "The design should speak the users' language" ([NN/g H2][nng-h]).
- **Never reuse a Revit word for something else.** Schedule Master's saved setups were called "views" and read as Revit views; they are now "workspaces". Inferred from [NN/g H4][nng-h]: "Users should not have to wonder whether different words, situations, or actions mean the same thing."
- **If it looks like a Revit control, it behaves like one.** A cell that looks like a schedule cell edits like one; a list-only value reverts like Revit's does. Verified in principle (H4: follow platform conventions); the specific behaviours are Inferred.
- **Open on what the user is already working on**: the active view, schedule or selection, else the last one used. Inferred (Autodesk lists "Good Defaults" as a principle; that page could not be read).
- **Pick the safest default.** "Select the safest (to prevent loss of data or system access), most secure value by default" ([Microsoft checklist][ms-check]). Verified.

## 2. Nothing hidden

Every action can be found by looking, and done with one plain click.

- **Single click does the main thing.** Double-click can be a shortcut, but a visible button or menu item always does the same. Verified: "Make double-click behavior redundant. There should always be a command button or context menu command that has the same effect" ([Microsoft, list views][ms-list]); double-click, right-click and modifier keys "shouldn't be required to perform basic tasks" ([Microsoft, mouse][ms-mouse]).
- **Nothing needs a hover.** Tooltips explain; they never hold the only way to do something. Verified: "Users shouldn't have to hover to discover primary UI" ([Microsoft, mouse][ms-mouse]).
- **Nothing needs a right-click.** A right-click menu is a shortcut to commands that also exist on screen. Verified ([Microsoft, mouse][ms-mouse]).
- **A box does what it looks like it does.** A search box only filters, and says so in its placeholder ("Search categories"). If typing could create something, show a visible "Create" row or button. Never let typing silently do nothing. Inferred from [NN/g H1 and H6][nng-h] ("make elements, actions, and options visible").
- **Show every option, even the empty ones.** List all categories, including ones with nothing in the model, rather than hiding them behind "New...". Inferred from [NN/g H6][nng-h] (recognition rather than recall).
- **Lay out a path:** pick top-left, work in the middle, finish bottom-right. Verified: a layout that "suggests and prompts a 'path' with a beginning, middle, and end" ([Autodesk, dialogs][ad-dlg]).

## 3. Grids and lists

Grids follow the habits people already have from Excel, Windows Explorer and Revit schedules.

- **Click a header to sort**: first click ascending, second descending, the previous sort kept as the tie-breaker. Only sortable columns act as sort buttons. Verified ([Microsoft, list views][ms-list]).
- **Reorder and hide columns two ways**: drag the header, and a visible column menu. Show when columns are hidden. Verified: dragging headers has poor discoverability; "clear visual state indicators should signal to users that some columns are hidden" ([NN/g, data tables][nng-tables]).
- **Keep the header in view** when scrolling, and make the first column the thing's name (Family and Type, Mark, Number). Verified ([NN/g, data tables][nng-tables]).
- **Show when filters are on**, and how many rows they hide. Verified: "there should be a clear visual indication that filters are active" ([NN/g, data tables][nng-tables]).
- **Remember the layout per user**: sort, column order, widths, collapsed sections. Verified: "make those settings persist so they take effect the next time ... per-list view, per-user" ([Microsoft, list views][ms-list]).
- **Show the selection count** below the grid when several rows can be selected. Verified ([Microsoft, list views][ms-list]).
- **Batch actions act on the selection**, with their buttons above or below the grid, plus Select all where it is common. Verified ([NN/g, data tables][nng-tables]).
- **Size columns to their data**, so nothing is cut off at the default window size. Verified ([Microsoft, list views][ms-list]).
- **Collapsible sections for long side panes**, the most-used open by default. Inferred (progressive disclosure, listed by Autodesk; that page could not be read).

## 4. Windows and dialogs

Windows open, close and resize the way Windows and Revit windows do.

- **Esc closes or cancels; Enter runs the default button.** Verified ([Microsoft, keyboard][ms-kbd]).
- **Close, not Cancel, on windows that stay open beside Revit** (Schedule Master, Valet Lite). Verified: "Don't use Cancel button in modeless dialog boxes. Use Close button instead" ([Autodesk, dialogs][ad-dlg]).
- **Cancel only if it really undoes.** Cancel when nothing changed; Close when the work is done; Stop while it is running. Verified ([Microsoft checklist][ms-check]).
- **Modal only when the answer is needed first.** Use a window that stays open when people go back and forth with Revit. Verified ([Autodesk, dialogs][ad-dlg]; [Microsoft checklist][ms-check]).
- **Windows with lists are resizable**, with a minimum size and a grip bottom-right; bigger shows more data. Verified ([Autodesk, dialogs][ad-dlg]; [Microsoft checklist][ms-check]).
- **Reopen at the last size and spot.** Verified: "The user defined size should be remembered within and between application sessions" ([Autodesk, dialogs][ad-dlg]). Use `flylow_ui.window_place` (see ui-standards.md §3).
- **Commit buttons bottom-right**, in the order default, Cancel, Apply. Verified ([Autodesk, dialogs][ad-dlg]).
- **Focus starts where people type first**, often the search box or first field. Verified ([Microsoft, keyboard][ms-kbd]).
- **Revit-style messages:** simple questions and notices use a TaskDialog titled `<Tool> - <short title>`, with a default button set. Verified ([Autodesk, dialogs][ad-dlg]).

## 5. Feedback, waiting and empty states

The user always knows what the tool is doing and what to do next.

- **Answer every click.** Under 0.1 s feels instant, up to 1 s keeps the flow, past 10 s people drift off. Verified ([NN/g, response times][nng-time]). Our rule (Inferred from it): a busy note past about 1 s, a progress bar past about 10 s.
- **Progress only moves forward**, shows a count ("Updating 140 of 600 elements") and offers Stop. Verified: "Don't restart progress"; give details "only if users can do something with it" ([Microsoft checklist][ms-check]).
- **Say what just happened** in the status bar after an action ("Updated 12 elements"). Verified ([NN/g H1][nng-h]).
- **No blank grids.** An empty grid says why and what to do: "No doors in this model. Pick another category above." or "No rows match these filters. Clear filters." Verified: "Do not default to totally empty states"; say what could be shown and how to fill it ([NN/g, empty states][nng-empty]; [Microsoft, list views][ms-list]).
- **Tell "nothing found" apart from "still loading".** Verified ([NN/g, empty states][nng-empty]).

## 6. Mistakes

Prevent mistakes first, make them easy to undo second, ask "are you sure" last.

- **Prevent bad input** with dropdowns, checkboxes and red flags on values that won't save, rather than errors after the fact. Verified ([NN/g H5][nng-h]).
- **One Revit undo per action.** Each write is one named transaction, so Ctrl+Z in Revit backs it out in one step. Inferred from NN/g's "do go to great lengths to provide undo" ([NN/g, confirmations][nng-confirm]).
- **Confirm only what's big or can't be undone** (deleting elements, writing to many elements). Never confirm closing or routine actions. Verified ([Microsoft checklist][ms-check]; [NN/g, confirmations][nng-confirm]).
- **Confirmations name the outcome** ("Update 340 elements?") with buttons that say what they do ("Update", "Don't update"), never OK/Cancel. Verified ([Microsoft, confirmations][ms-confirm]; [NN/g, confirmations][nng-confirm]). In code: `flylow_ui.ask.ask(message, do_label, keep_label, title)`.
- **Error messages say what, where and how to fix**, in plain words, next to the problem, naming the element and value. No blame, no codes. Verified ([NN/g, error messages][nng-err]; [Microsoft checklist][ms-check]).
- **Keep what the user entered** when something fails. Verified ([NN/g, error messages][nng-err]).
- **Softer words:** "unable to", not "failed to"; "not valid", not "illegal"; "problem", not "error". Verified ([Microsoft checklist][ms-check]).

## 7. Labels and keyboard

Buttons say exactly what they do, and the keyboard is a shortcut, never the only way.

- **Buttons start with a verb** and name the result ("Save & Update", "Make schedule"), not "Go" or "Finish". Verified ([Microsoft checklist][ms-check]).
- **Sentence case** for labels, headers and buttons; Title Case only for window titles. Verified ([Microsoft checklist][ms-check]). Revit itself mixes the two, so match Revit's exact wording when naming a Revit thing.
- **"OK"**, never "Ok" or "Okay". Verified ([Autodesk, dialogs][ad-dlg]).
- **Shortcuts are extras.** Everything also works with the mouse. Verified ([Microsoft, keyboard][ms-kbd]).
- **Don't change well-known keys:** Ctrl+F finds, Ctrl+Z undoes, Del deletes, F2 renames. Verified ([Microsoft, keyboard][ms-kbd]).
- **List every shortcut in one place:** the hint line plus "?" from ui-standards.md §5. Verified ([Microsoft, keyboard][ms-kbd]).
- **Tab moves left to right, top to bottom** through every control. Verified ([Microsoft checklist][ms-check]).

## Checklist (new tools, and existing tools when touched)

- [ ] Revit's words for Revit things; no Revit word reused for something else
- [ ] Every action reachable with a visible single click (no double-click-, hover- or right-click-only steps)
- [ ] Search boxes only filter and say so; creating is a visible button or row
- [ ] Grids: header sort, column menu as well as drag, filters and hidden columns shown, layout remembered
- [ ] Esc closes, Enter runs the default; Close (not Cancel) on windows that stay open
- [ ] Resizable with a minimum size; reopens at last size and spot
- [ ] Status after each action; progress past ~10 s; no blank grids
- [ ] Writes are one undo step; confirmations only for big or permanent actions, with outcome buttons
- [ ] Error messages say what, where and how to fix
- [ ] Verb button labels, sentence case, shortcuts listed and never the only way

## Known gaps

Tools are brought in line when they're next touched. What each still misses is listed under [UX checklist gaps](ui-standards.md#ux-checklist-gaps) in ui-standards.md.

## Sources

Opened 2026-12-10. Microsoft's desktop guidelines date from Windows 7 and Autodesk's from Revit 2016–2018; neither has a newer desktop equivalent, and their interaction rules still match how Windows and Revit behave.

- [10 Usability Heuristics][nng-h], NN/g
- [Data Tables: Four Major User Tasks][nng-tables], NN/g
- [Designing Empty States in Complex Applications][nng-empty], NN/g
- [Error-Message Guidelines][nng-err], NN/g
- [Confirmation Dialogs][nng-confirm], NN/g
- [Response Times: The 3 Important Limits][nng-time], NN/g
- [UX checklist for desktop applications][ms-check], Microsoft
- [List Views][ms-list], Microsoft
- [Mouse and Pointers][ms-mouse], Microsoft
- [Keyboard][ms-kbd], Microsoft
- [Confirmations][ms-confirm], Microsoft
- [Dialog Guidelines][ad-dlg], Autodesk Revit API Developer's Guide
- [API User Interface Guidelines][ad-ui] (contents page), Autodesk

Not read: Autodesk's pages on Consistency, Speak the Users' Language, Good Defaults and Progressive Disclosure. Only their titles are known, so the rules that lean on them are marked Inferred.

[nng-h]: https://www.nngroup.com/articles/ten-usability-heuristics/
[nng-tables]: https://www.nngroup.com/articles/data-tables/
[nng-empty]: https://www.nngroup.com/articles/empty-state-interface-design/
[nng-err]: https://www.nngroup.com/articles/error-message-guidelines/
[nng-confirm]: https://www.nngroup.com/articles/confirmation-dialog/
[nng-time]: https://www.nngroup.com/articles/website-response-times/
[ms-check]: https://learn.microsoft.com/en-us/windows/win32/uxguide/top-violations
[ms-list]: https://learn.microsoft.com/en-us/windows/win32/uxguide/ctrl-list-views
[ms-mouse]: https://learn.microsoft.com/en-us/windows/win32/uxguide/inter-mouse
[ms-kbd]: https://learn.microsoft.com/en-us/windows/win32/uxguide/inter-keyboard
[ms-confirm]: https://learn.microsoft.com/en-us/windows/win32/uxguide/mess-confirm
[ad-dlg]: https://help.autodesk.com/cloudhelp/2016/ENU/Revit-API/files/GUID-45F3ACA5-C7B2-4E50-89CA-55FA876A9360.htm
[ad-ui]: https://help.autodesk.com/cloudhelp/2018/ENU/Revit-API/Revit_API_Developers_Guide/Appendices/API_User_Interface_Guidelines.html
