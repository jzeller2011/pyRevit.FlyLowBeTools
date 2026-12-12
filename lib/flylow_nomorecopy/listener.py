# -*- coding: utf-8 -*-
"""Watch for a native Duplicate and offer the rename. IronPython only.

Started once per Revit session by the extension's startup.py, so the
handler stays loaded (no script engine per model change) and turning the
toggle off unsubscribes everything: off costs nothing.

How it works:
1. Command bindings on Revit's Duplicate commands "arm" the listener as
   a command starts (any Revit language). Commands that can't be bound
   fall back to the transaction name containing "Duplicate"
   (flylow_nomorecopy.detect).
2. DocumentChanged collects the views and sheets the duplicate added.
   The model is read-only during that event, so nothing is changed here.
3. An ExternalEvent runs once Revit is idle and the command has finished:
   it picks the target, shows the dialog and renames in its own
   transaction.

Every handler catches and logs its own errors, so a failure here never
blocks or breaks the native duplicate. Turn on pyRevit's debug mode to
see what the listener sees for each change (operation, transaction
names, added elements) in the pyRevit log.
"""
import traceback

from System import Action, Boolean, EventHandler

from Autodesk.Revit.DB.Events import DocumentChangedEventArgs
from Autodesk.Revit.UI import (
    ExternalEvent, IExternalEventHandler, PostableCommand, RevitCommandId,
)
from Autodesk.Revit.UI.Events import BeforeExecutedEventArgs

from flylow_nomorecopy import (
    APP_NAME, __version__, detect, names, revit, toggle,
)
from flylow_nomorecopy.log import Tee

# PostableCommand members for Revit's Duplicate commands. Looked up by
# name so a member missing from this Revit version is skipped, not an
# error. Anything not bound here is caught by the transaction-name
# fallback.
COMMAND_NAMES = ("Duplicate", "DuplicateWithDetailing",
                 "DuplicateAsDependent", "DuplicateSheet")


class _Handler(IExternalEventHandler):
    def __init__(self, listener):
        self.listener = listener

    def Execute(self, uiapp):
        self.listener.on_idle(uiapp)

    def GetName(self):
        return APP_NAME


class Listener(object):
    """Subscribes, arms, collects and defers. One per Revit session."""

    def __init__(self, uiapp, logger):
        self.uiapp = uiapp
        self.logger = logger
        self.enabled = False
        self.armed = False
        self.pending = None      # {"doc": Document, "added": [...]}
        self.bindings = []       # [(RevitCommandId, AddInCommandBinding)]
        self.event = None
        self.handler = _Handler(self)
        # One delegate each: IronPython only removes the exact instance added.
        self._changed = EventHandler[DocumentChangedEventArgs](
            self._on_changed)
        self._before = EventHandler[BeforeExecutedEventArgs](
            self._on_before)

    # ----- on / off ---------------------------------------------------

    def set_enabled(self, state):
        state = bool(state)
        if state == self.enabled:
            return
        if state:
            self._ensure_event()
            self.uiapp.Application.DocumentChanged += self._changed
            self._bind()
        else:
            try:
                self.uiapp.Application.DocumentChanged -= self._changed
            except Exception:
                pass
            self._unbind()
            self.pending = None
            self.armed = False
        self.enabled = state
        self.logger.info(u"{0}: {1}".format(APP_NAME,
                                            u"on" if state else u"off"))

    def stop(self):
        self.set_enabled(False)
        if self.event is not None:
            try:
                self.event.Dispose()
            except Exception:
                pass
            self.event = None

    def _ensure_event(self):
        # ExternalEvent.Create needs an API context: startup, a command or
        # a Revit event handler. Retried lazily from the handlers if it
        # failed earlier.
        if self.event is None:
            self.event = ExternalEvent.Create(self.handler)

    def _bind(self):
        bound = []
        for name in COMMAND_NAMES:
            command = getattr(PostableCommand, name, None)
            if command is None:
                continue
            try:
                command_id = RevitCommandId.LookupPostableCommandId(command)
                if command_id is None or not command_id.CanHaveBinding:
                    continue
                binding = self.uiapp.CreateAddInCommandBinding(command_id)
                # Only BeforeExecuted: with no Executed handler, Revit
                # still runs its own command.
                binding.BeforeExecuted += self._before
                self.bindings.append((command_id, binding))
                bound.append(name)
            except Exception as err:
                # Another add-in may already own the binding.
                self.logger.debug(u"{0}: can't bind {1}: {2}".format(
                    APP_NAME, name, err))
        self.logger.info(u"{0}: bound {1}".format(
            APP_NAME, u", ".join(bound) or u"no commands"))

    def _unbind(self):
        for command_id, binding in self.bindings:
            try:
                binding.BeforeExecuted -= self._before
                self.uiapp.RemoveAddInCommandBinding(command_id)
            except Exception:
                pass
        self.bindings = []

    # ----- events -----------------------------------------------------

    def _raise(self):
        self._ensure_event()
        self.event.Raise()

    def _on_before(self, sender, args):
        try:
            self.armed = True
            self.logger.debug(u"{0}: Duplicate command started"
                              .format(APP_NAME))
            # The event runs after the command ends, done or cancelled, so
            # the listener is always disarmed again.
            self._raise()
        except Exception:
            self.logger.debug(traceback.format_exc())

    def _on_changed(self, sender, args):
        try:
            operation = u"{0}".format(args.Operation)
            tx_names = list(args.GetTransactionNames())
            if not detect.is_duplicate_change(operation, tx_names,
                                              self.armed):
                return
            doc = args.GetDocument()
            if doc is None or doc.IsFamilyDocument or doc.IsLinked:
                return
            added = revit.describe_added(doc, args.GetAddedElementIds())
            self.logger.debug(u"{0}: {1} {2} armed={3} added={4}".format(
                APP_NAME, operation, tx_names, self.armed,
                [a["kind"] for a in added if a["kind"]]))
            if not any(a["kind"] for a in added):
                return
            if self.pending is None or not self.pending["doc"].Equals(doc):
                self.pending = {"doc": doc, "added": []}
            self.pending["added"].extend(added)
            self._raise()
        except Exception:
            self.logger.debug(traceback.format_exc())

    def on_idle(self, uiapp):
        pending, self.pending, self.armed = self.pending, None, False
        if not pending or not self.enabled:
            return
        try:
            self._offer_rename(uiapp, pending)
        except Exception:
            self.logger.error(u"{0}: {1}".format(APP_NAME,
                                                 traceback.format_exc()))

    def _offer_rename(self, uiapp, pending):
        target = detect.pick_target(pending["added"])
        self.logger.debug(u"{0}: target={1}".format(APP_NAME, target))
        if target is None:
            return
        doc = pending["doc"]
        if not doc.IsValidObject or doc.IsReadOnly:
            self.logger.debug(u"{0}: skipped, document closed or "
                              u"read-only".format(APP_NAME))
            return
        active = uiapp.ActiveUIDocument
        if active is None or not active.Document.Equals(doc):
            self.logger.debug(u"{0}: skipped, another model is active"
                              .format(APP_NAME))
            return
        info = revit.element_info(doc, target["id"])
        if info is None:
            self.logger.debug(u"{0}: skipped, the copy is gone (undone?)"
                              .format(APP_NAME))
            return
        views = []
        for view_id in target.get("views", ()):
            view = revit.element_info(doc, view_id)
            if view is not None and view["kind"] in detect.VIEW_KINDS:
                views.append(view)
        form = names.RenameForm(info["kind"], info,
                                revit.existing_names(doc), views)

        from flylow_nomorecopy.dialog import RenameDialog
        dialog = RenameDialog(uiapp, form, self.logger)
        dialog.ShowDialog()
        self.logger.debug(u"{0}: closed confirmed={1} changes={2}".format(
            APP_NAME, dialog.confirmed, form.has_changes()))
        if not dialog.confirmed or not form.has_changes():
            return
        failures = revit.apply_rename(doc, target["id"], form.changes())
        if failures:
            from pyrevit import forms
            forms.alert(u"Unable to change some names, so those keep "
                        u"Revit's name. Rename them in the Project "
                        u"Browser; the details below say why.",
                        title=APP_NAME,
                        expanded=u"\n".join(u"{0}: {1}".format(w, why)
                                            for w, why in failures),
                        warn_icon=True)


_LISTENER = None


def start(uiapp, logger):
    """Start the session's listener, replacing any from an earlier load."""
    global _LISTENER
    logger = Tee(logger)
    logger.info(u"{0} {1} starting (log: {2})".format(
        APP_NAME, __version__, logger.file.path))
    toggle.stop_previous()
    listener = Listener(uiapp, logger)
    listener.set_enabled(toggle.is_enabled())
    logger.info(u"{0}: {1}".format(
        APP_NAME, u"on" if listener.enabled else u"off"))
    toggle.publish(Action[Boolean](listener.set_enabled),
                   Action(listener.stop))
    _LISTENER = listener
    return listener
