# -*- coding: utf-8 -*-

import re


_TEXT_TYPES = (type(""), type(u""))


def _render_text(screen, path, data):
    screen.GetBaseUIControl(path).asLabel().SetText(data.get("text", u"灵动岛"))


def _load_text(screen, path, data):
    control = screen.GetBaseUIControl(path + "/text").asTextEditBox()
    control.SetEditTextMaxLength(32)
    control.SetEditText(data.get("text", u"灵动岛"))


def _read_text(screen, path, data):
    text = screen.GetBaseUIControl(path + "/text").asTextEditBox().GetEditText()
    if not isinstance(text, _TEXT_TYPES):
        raise ValueError("widget text could not be read")
    return {"text": text[:32]}


def _json_widget_callbacks(fields):
    fields = [dict(field) for field in fields]

    def render(screen, path, data):
        for field in fields:
            if field.get("type", "text") != "text":
                continue
            screen.GetBaseUIControl(
                path + "/" + field["compact"]).asLabel().SetText(
                    data.get(field["name"], field.get("default", u"")))

    def load(screen, path, data):
        for field in fields:
            if field.get("type", "text") != "text":
                continue
            control = screen.GetBaseUIControl(
                path + "/" + field["editor"]).asTextEditBox()
            control.SetEditTextMaxLength(field.get("max_length", 32))
            control.SetEditText(data.get(field["name"], field.get("default", u"")))

    def read(screen, path, data):
        result = dict(data)
        for field in fields:
            if field.get("type", "text") != "text":
                continue
            value = screen.GetBaseUIControl(
                path + "/" + field["editor"]).asTextEditBox().GetEditText()
            if not isinstance(value, _TEXT_TYPES):
                raise ValueError("widget field could not be read")
            result[field["name"]] = value[:field.get("max_length", 32)]
        return result

    return render, load, read


class WidgetSlot(object):

    def __init__(self, screen, island_path):
        self.screen = screen
        self.path = island_path + "/widget_slot"
        self.editor_path = island_path + "/widget_editor"
        self.registry = {}
        self.order = []
        self.active = None
        self.data = {}
        self.control = None
        self.editor_control = None
        self.selected = None
        self.serial = 0
        self.slot = screen.CreateChildControl(
            "dynamic_island.widget_slot", "widget_slot",
            screen.GetBaseUIControl(island_path), True)
        self.editor = screen.CreateChildControl(
            "dynamic_island.widget_editor", "widget_editor",
            screen.GetBaseUIControl(island_path), True)
        if self.slot is None or self.editor is None:
            raise RuntimeError("failed to create widget slot or editor")
        self.editor.SetVisible(False)
        self.RegisterWidget(
            "text", u"文字", "dynamic_island.widget_text",
            "dynamic_island.widget_text_editor",
            _render_text, _load_text, _read_text)

    def RegisterWidget(self, key, title, template, editor_template=None,
                       render=None, load=None, read=None):
        if (not isinstance(key, _TEXT_TYPES)
                or not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", key)
                or key in self.registry):
            raise ValueError("widget key must be a unique identifier")
        if not isinstance(title, _TEXT_TYPES) or not title:
            raise ValueError("widget title must be nonempty text")
        for value in (template, editor_template):
            if value is not None and (not isinstance(value, _TEXT_TYPES)
                    or not re.match(r"^[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*$", value)):
                raise ValueError("widget template must be namespace.control")
        if template is None or any(callback is not None and not callable(callback)
                                   for callback in (render, load, read)):
            raise ValueError("widget template and callbacks are invalid")
        if editor_template is None and (load is not None or read is not None):
            raise ValueError("editor callbacks require an editor template")
        self.registry[key] = (title, template, editor_template, render, load, read)
        self.order.append(key)

    def RegisterJsonWidget(self, definition):
        if not isinstance(definition, dict):
            raise ValueError("widget definition must be a dict")
        fields = definition.get("fields", [])
        if not isinstance(fields, list):
            raise ValueError("widget fields must be a list")
        for field in fields:
            if (not isinstance(field, dict)
                    or not isinstance(field.get("name"), _TEXT_TYPES)
                    or not isinstance(field.get("compact"), _TEXT_TYPES)
                    or not isinstance(field.get("editor"), _TEXT_TYPES)
                    or field.get("type", "text") != "text"):
                raise ValueError("widget field definition is invalid")
        render = load = read = None
        if fields:
            render, load, read = _json_widget_callbacks(fields)
        self.RegisterWidget(
            definition["key"], definition["title"], definition["template"],
            definition.get("editor_template"), render, load, read)

    def InsertWidget(self, key, data=None):
        if key not in self.registry:
            raise ValueError("unknown widget: {}".format(key))
        if data is not None and not isinstance(data, dict):
            raise ValueError("widget data must be a dict")
        data = dict(data or {})
        self.serial += 1
        name = "widget_{}".format(self.serial)
        control = self.screen.CreateChildControl(
            self.registry[key][1], name, self.slot, True)
        if control is None:
            return False
        control.SetVisible(False)
        try:
            render = self.registry[key][3]
            if render is not None:
                render(self.screen, self.path + "/" + name, dict(data))
        except Exception:
            self.screen.RemoveChildControl(control)
            raise
        if self.control is not None and not self.screen.RemoveChildControl(self.control):
            self.screen.RemoveChildControl(control)
            return False
        self.control = control
        self.active = key
        self.data = data
        control.SetVisible(True)
        control.SetTouchEnable(False)
        return True

    def ClearWidget(self):
        if self.control is not None and not self.screen.RemoveChildControl(self.control):
            return False
        self.control = None
        self.active = None
        self.data = {}
        return True

    def Select(self, key):
        definition = self.registry[key]
        editor_control = None
        self.serial += 1
        name = "editor_{}".format(self.serial)
        if definition[2] is not None:
            editor_control = self.screen.CreateChildControl(
                definition[2], name,
                self.screen.GetBaseUIControl(self.editor_path + "/content"), True)
            if editor_control is None:
                return False
            try:
                if definition[4] is not None:
                    definition[4](self.screen, self.editor_path + "/content/" + name,
                                  dict(self.data) if key == self.active else {})
            except Exception:
                self.screen.RemoveChildControl(editor_control)
                raise
        if (self.editor_control is not None
                and not self.screen.RemoveChildControl(self.editor_control)):
            if editor_control is not None:
                self.screen.RemoveChildControl(editor_control)
            return False
        self.editor_control = editor_control
        self.selected = key
        self.selected_path = self.editor_path + "/content/" + name
        self.screen.GetBaseUIControl(self.editor_path + "/title").asLabel().SetText(
            definition[0])
        return True

    def OpenEditor(self):
        if not self.Select(self.active or self.order[0]):
            return False
        self.editor.SetVisible(True)
        return True

    def Browse(self, direction):
        index = self.order.index(self.selected)
        return self.Select(self.order[(index + direction) % len(self.order)])

    def Apply(self):
        data = dict(self.data) if self.selected == self.active else {}
        read = self.registry[self.selected][5]
        if read is not None:
            data = read(self.screen, self.selected_path, data)
        return self.InsertWidget(self.selected, data)

    def HideEditor(self):
        self.editor.SetVisible(False)
