# -*- coding: utf-8 -*-
"""Print Set settings, kept in the model so everyone on the project sees
the same master sets. IronPython only.

One Extensible Storage entity on Project Information holding the
config.py JSON as a single string. GUESS (untested): writable from
IronPython with these calls; on a workshared model Project Information
must not be borrowed by someone else.

If the model can't be written, settings fall back to this user's
pyRevit config, keyed by the model's title, and the window says so.
"""
import hashlib

from Autodesk.Revit.DB import Transaction  # noqa: E402
from Autodesk.Revit.DB.ExtensibleStorage import (  # noqa: E402
    AccessLevel, Entity, Schema, SchemaBuilder,
)
from System import Guid, String  # noqa: E402

from pyrevit import script  # noqa: E402

from flylow_printset import CONFIG_SECTION, config  # noqa: E402

SCHEMA_GUID = Guid("6f1d3c2a-5b7e-4f8a-9c41-2e7d0b9a4c15")
SCHEMA_NAME = "FlyLowPrintSet"
FIELD = "SettingsJson"


def _schema():
    schema = Schema.Lookup(SCHEMA_GUID)
    if schema is not None:
        return schema
    builder = SchemaBuilder(SCHEMA_GUID)
    builder.SetSchemaName(SCHEMA_NAME)
    builder.SetReadAccessLevel(AccessLevel.Public)
    builder.SetWriteAccessLevel(AccessLevel.Public)
    builder.SetDocumentation("FlyLowBeTools Print Set: master sets and "
                             "name patterns (JSON).")
    builder.AddSimpleField(FIELD, String)
    return builder.Finish()


def _user_key(doc):
    title = (doc.Title or u"").lower()
    return "model_" + hashlib.md5(title.encode("utf-8")).hexdigest()[:12]


def load(doc):
    """(settings dict, where) where is 'model', 'user' or 'new'."""
    try:
        schema = Schema.Lookup(SCHEMA_GUID)
        if schema is not None:
            entity = doc.ProjectInformation.GetEntity(schema)
            if entity is not None and entity.IsValid():
                text = entity.Get[String](FIELD)
                if text:
                    return config.loads(text), "model"
    except Exception:
        pass
    text = script.get_config(CONFIG_SECTION).get_option(_user_key(doc), u"")
    if text:
        return config.loads(text), "user"
    return config.normalise(None), "new"


def save(doc, data):
    """Save to the model; on failure to this user's config. Returns
    ('model', None) or ('user', reason)."""
    text = config.dumps(data)
    reason = None
    t = Transaction(doc, "Print Set settings")
    try:
        t.Start()
        entity = Entity(_schema())
        entity.Set[String](FIELD, text)
        doc.ProjectInformation.SetEntity(entity)
        t.Commit()
        return "model", None
    except Exception as exc:
        reason = u"{0}".format(exc)
        try:
            if t.HasStarted() and not t.HasEnded():
                t.RollBack()
        except Exception:
            pass
    cfg = script.get_config(CONFIG_SECTION)
    setattr(cfg, _user_key(doc), text)
    script.save_config()
    return "user", reason
