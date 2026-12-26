# -*- coding: utf-8 -*-
"""Reusable client-side liquid-glass post-process and UI surface handles."""

import math
import weakref
from copy import deepcopy

import mod.client.extraClientApi as clientApi

POST_NAME = "hp_dynamicisland_liquid_glass"
PARAM_RECT = "rect"
PARAM_VIEW_SIZE = "view_size"
PARAM_RADIUS = "radius"
PARAM_OPACITY = "opacity"
# Frames between re-resolving a surface's cached ancestor controls.
RESOLVE_INTERVAL = 60
_MANAGERS = {}

PROCESS = {
    "name": POST_NAME,
    "enable": False,
    "paras": [
        {"name": PARAM_RECT, "value": [0.0, 0.0, 0.0, 0.0],
         "range": [-8192.0, 8192.0]},
        {"name": "view_size", "value": [1.0, 1.0],
         "range": [1.0, 8192.0]},
        {"name": "radius", "value": 13.0, "range": [0.0, 256.0]},
        {"name": "feather", "value": 1.0, "range": [0.75, 8.0]},
        {"name": "blur", "value": 4.0, "range": [0.0, 64.0]},
        {"name": "refraction", "value": 2.0, "range": [0.0, 16.0]},
        {"name": PARAM_OPACITY, "value": 1.0, "range": [0.0, 1.0]},
        {"name": "has_previous", "value": 0.0, "range": [0.0, 1.0]},
        {"name": "ui_scale", "value": 0.0, "range": [0.0, 4.0]}
    ],
    "pass_array": [
        {
            "render_target": {"width": 0.5, "height": 0.5},
            "material": POST_NAME + "_blur.downsample_half"
        },
        {
            "render_target": {"width": 0.5, "height": 0.5},
            "material": POST_NAME + "_blur.blur_h"
        },
        {
            "render_target": {"width": 0.5, "height": 0.5},
            "material": POST_NAME + "_blur.blur_v"
        },
        {
            "render_target": {"width": 1.0, "height": 1.0},
            "material": POST_NAME
        }
    ]
}


def _finite(values):
    return all(not isinstance(value, bool) and isinstance(
        value, (int, float, type(1 << 64)))
        and not math.isnan(float(value)) and not math.isinf(float(value))
        for value in values)


class LiquidGlass(object):
    """One post-process instance.

    A process instance owns one rectangle.  Use LiquidGlassManager when more
    than one UI control needs glass at the same time.
    """

    def __init__(self, level_id, name=None):
        self._component = clientApi.GetEngineCompFactory().CreatePostProcess(level_id)
        self._name = name or POST_NAME
        self._registered = False
        self._enabled = False
        self._rect = None
        self._view_size = None
        self._radius = None
        self._opacity = None
        self._previous = None
        self._ui_scale = None

    @property
    def name(self):
        return self._name

    def _definition(self):
        definition = deepcopy(PROCESS)
        definition["name"] = self._name
        return definition

    def Start(self):
        if not self._registered:
            if not self._component.AddPostProcess(self._definition(), -1):
                return False
            self._registered = True
        return bool(self._component.SetEnableByName(self._name, False))

    def Update(self, rect, view_size, radius, opacity, ui_scale=0.0):
        if not self._registered:
            return False
        values = list(rect) + list(view_size) + [radius, opacity, ui_scale]
        if (len(rect) != 4 or len(view_size) != 2 or not _finite(values)
                or min(view_size) <= 0.0 or max(view_size) > 8192.0
                or not 0.0 <= radius <= 256.0):
            return False
        opacity = max(0.0, min(1.0, float(opacity)))
        if opacity <= 0.001:
            self.Stop()
            return False

        rect = [float(value) for value in rect]
        view_size = [float(value) for value in view_size]
        radius = float(radius)
        ui_scale = max(0.0, min(4.0, float(ui_scale)))
        if (rect[2] <= 0.0 or rect[3] <= 0.0
                or max(abs(value) for value in rect) > 8192.0
                or rect[0] >= 1.0 or rect[1] >= 1.0
                or rect[0] + rect[2] <= 0.0
                or rect[1] + rect[3] <= 0.0):
            return False

        if self._rect != rect:
            if not self._component.SetParameter(self._name, PARAM_RECT, rect):
                return False
            self._rect = rect
        if self._view_size != view_size:
            if not self._component.SetParameter(
                    self._name, PARAM_VIEW_SIZE, view_size):
                return False
            self._view_size = view_size
        if self._radius != radius:
            if not self._component.SetParameter(self._name, PARAM_RADIUS, radius):
                return False
            self._radius = radius
        if self._opacity != opacity:
            if not self._component.SetParameter(
                    self._name, PARAM_OPACITY, opacity):
                return False
            self._opacity = opacity
        if self._ui_scale != ui_scale:
            if not self._component.SetParameter(self._name, "ui_scale", ui_scale):
                return False
            self._ui_scale = ui_scale

        if not self._enabled:
            self._enabled = bool(
                self._component.SetEnableByName(self._name, True))
        return self._enabled

    def Stop(self):
        if self._enabled:
            if not self._component.SetEnableByName(self._name, False):
                return False
            self._enabled = False
        return True

    def Destroy(self):
        if not self.Stop():
            return False
        self._rect = None
        self._view_size = None
        self._radius = None
        self._opacity = None
        self._ui_scale = None
        return True

    def ChainAfter(self, previous):
        name = previous.name if previous else None
        if self._previous == name:
            return True
        if previous is not None:
            if not self._component.PostPassResultToOtherPass(
                    previous.name, 3, self.name, 3, 3):
                return False
        if not self._component.SetParameter(
                self.name, "has_previous", 1.0 if previous else 0.0):
            return False
        self._previous = name
        return True


def control_geometry(control, game=None, radius=12.0, opacity=1.0,
                     include_scale=False, screen=None, view=None):
    """Map a live BaseUIControl to post-process geometry.

    Pass ``screen`` (GetScreenSize) and ``view`` (GetScreenViewInfo) to
    reuse cached values instead of querying the engine.
    """
    if control is None or not control.GetVisible():
        return None
    position = control.GetGlobalPosition()
    size = control.GetSize()
    if not position or not size:
        return None
    if screen is None or view is None:
        game = game or clientApi.GetEngineCompFactory().CreateGame(
            clientApi.GetLevelId())
        screen = game.GetScreenSize()
        view = game.GetScreenViewInfo()
    if (not screen or not view or len(screen) < 2 or len(view) < 2
            or screen[0] <= 0 or screen[1] <= 0
            or size[0] <= 0 or size[1] <= 0):
        return None
    rect = [
        position[0] / float(screen[0]),
        1.0 - (position[1] + size[1]) / float(screen[1]),
        size[0] / float(screen[0]),
        size[1] / float(screen[1]),
    ]
    if (rect[0] >= 1.0 or rect[1] >= 1.0
            or rect[0] + rect[2] <= 0.0
            or rect[1] + rect[3] <= 0.0):
        return None
    scale = min(view[0] / float(screen[0]), view[1] / float(screen[1]))
    geometry = (rect, [float(view[0]), float(view[1])],
                min(256.0, float(radius) * scale), opacity)
    return geometry + (scale,) if include_scale else geometry


def _number(value, name):
    if not _finite([value]):
        raise ValueError(name + " must be a finite number")
    return float(value)


class LiquidGlassSurface(object):
    """A live glass binding for one UI control.

    Geometry comes from the live control path on every render tick.
    Background entries are (absolute path, alpha to restore) pairs.
    """

    def __init__(self, manager, effect, screen, path, backgrounds, radius,
                 opacity, visible):
        self._manager = manager
        self.effect = effect
        self._screen = weakref.ref(screen)
        self.path = path
        self.backgrounds = backgrounds
        self.radius = radius
        self.opacity = opacity
        self.visible = visible
        self.enabled = True
        self._background_active = False
        self._hidden_backgrounds = []
        self._destroyed = False
        # Ancestor lookups by path are engine calls; only the glass control
        # itself is looked up every frame (so removal is noticed at once).
        self._control = None
        self._ancestors = []
        self._resolve_countdown = 0

    def _resolve(self, screen, control):
        ancestors = []
        parent = self.path.rsplit("/", 1)[0]
        while parent:
            ancestor = screen.GetBaseUIControl(parent)
            if ancestor is not None:
                ancestors.append(ancestor)
            parent = parent.rsplit("/", 1)[0]
        self._control = control
        self._ancestors = ancestors
        self._resolve_countdown = RESOLVE_INTERVAL

    def _value(self, value):
        return value() if callable(value) else value

    def _set_background(self, active):
        if (self._background_active == active
                and (active or not self._hidden_backgrounds)):
            return True
        screen = self._screen()
        if active and screen is not None:
            controls = [(screen.GetBaseUIControl(path), alpha)
                        for path, alpha in self.backgrounds]
            if any(control is None for control, alpha in controls):
                return False
            for control, alpha in controls:
                self._hidden_backgrounds.append((control, alpha))
                control.SetAlpha(0.0)
        elif not active:
            for control, alpha in list(self._hidden_backgrounds):
                control.SetAlpha(alpha)
                self._hidden_backgrounds.remove((control, alpha))
        self._background_active = active
        return True

    def _geometry(self):
        screen = self._screen()
        if screen is None:
            self.Destroy()
            return None
        if not self.enabled or not self._value(self.visible):
            return None
        control = screen.GetBaseUIControl(self.path)
        if control is None:
            self._control = None
            self._ancestors = []
            self.Destroy()
            return None
        self._resolve_countdown -= 1
        if control is not self._control or self._resolve_countdown <= 0:
            self._resolve(screen, control)
        for ancestor in self._ancestors:
            if not ancestor.GetVisible():
                return None
        opacity = _number(self._value(self.opacity), "opacity")
        screen_size, view = self._manager._screen_info()
        return control_geometry(
            self._control, self._manager._game, self.radius, opacity,
            include_scale=True, screen=screen_size, view=view)

    @property
    def active(self):
        return not self._destroyed and self.effect._enabled

    def SetOpacity(self, opacity):
        if not callable(opacity):
            opacity = max(0.0, min(1.0, _number(opacity, "opacity")))
        self.opacity = opacity
        return self

    def SetRadius(self, radius):
        radius = _number(radius, "radius")
        if not 0.0 <= radius <= 256.0:
            raise ValueError("radius must be in [0, 256] UI units")
        self.radius = radius
        return self

    def SetVisible(self, visible):
        self.enabled = bool(visible)
        if not self.enabled:
            return self.Stop()
        return True

    def Stop(self):
        if not self.effect.Stop():
            return False
        return self._set_background(False)

    def Destroy(self):
        if self._destroyed:
            return True
        if not self.Stop() or not self.effect.Destroy():
            return False
        self._destroyed = True
        self._hidden_backgrounds = []
        self.opacity = 0.0
        self.visible = False
        return True


class LiquidGlassManager(object):
    """Shared per-level owner of liquid-glass UI surfaces; tick once per frame."""

    def __new__(cls, level_id):
        if level_id not in _MANAGERS:
            _MANAGERS[level_id] = object.__new__(cls)
        return _MANAGERS[level_id]

    def __init__(self, level_id):
        if hasattr(self, "_level_id"):
            self._destroyed = False
            return
        self._level_id = level_id
        self._game = clientApi.GetEngineCompFactory().CreateGame(level_id)
        self._surfaces = []
        self._slots = []
        self.last_error = None
        self._destroyed = False
        self._screen_cache = None

    def _screen_info(self):
        # Queried once per Update and shared by every surface of the frame.
        if self._screen_cache is None:
            self._screen_cache = (self._game.GetScreenSize(),
                                  self._game.GetScreenViewInfo())
        return self._screen_cache

    def Attach(self, screen, path, backgrounds=(), radius=12.0, opacity=1.0,
               visible=True):
        """Return a surface or None if post-process registration fails.

        ``opacity`` and ``visible`` accept values or zero-argument callables.
        Background paths must be absolute; a string restores alpha to 1.0,
        or pass (path, alpha) for a different original alpha.
        """
        if self._destroyed:
            raise RuntimeError("liquid glass manager has been destroyed")
        if not isinstance(path, (type(""), type(u""))) or not path.startswith("/"):
            raise ValueError("path must be an absolute UI control path")
        if screen.GetBaseUIControl(path) is None:
            raise ValueError("glass control does not exist: " + path)
        for surface in self._surfaces:
            if (not surface._destroyed and surface._screen() is screen
                    and surface.path == path):
                raise ValueError("control already has liquid glass: " + path)
        radius = _number(radius, "radius")
        if not 0.0 <= radius <= 256.0:
            raise ValueError("radius must be in [0, 256] UI units")
        if not callable(opacity):
            opacity = max(0.0, min(1.0, _number(opacity, "opacity")))
        entries = []
        if isinstance(backgrounds, (type(""), type(u""))):
            backgrounds = [backgrounds]
        for entry in backgrounds:
            if isinstance(entry, (type(""), type(u""))):
                entry = (entry, 1.0)
            background_path, alpha = entry
            if (not background_path.startswith("/")
                    or not background_path.startswith(path + "/")):
                raise ValueError("backgrounds must be descendants of glass control")
            if screen.GetBaseUIControl(background_path) is None:
                raise ValueError("background does not exist: " + background_path)
            alpha = _number(alpha, "background alpha")
            if not 0.0 <= alpha <= 1.0:
                raise ValueError("background alpha must be in [0, 1]")
            entries.append((background_path, alpha))
        used = [surface.effect for surface in self._surfaces
                if not surface._destroyed]
        effect = next((slot for slot in self._slots if slot not in used), None)
        if effect is None:
            effect = LiquidGlass(
                self._level_id, POST_NAME + "_" + str(len(self._slots)))
            self._slots.append(effect)
        if not effect.Start():
            effect.Destroy()
            return None
        surface = LiquidGlassSurface(
            self, effect, screen, path, entries, radius, opacity, visible)
        self._surfaces.append(surface)
        self._surfaces.sort(key=lambda item: self._slots.index(item.effect))
        return surface

    def Update(self):
        if self._destroyed:
            return False
        previous = None
        self.last_error = None
        self._screen_cache = None
        for surface in list(self._surfaces):
            if surface._destroyed:
                continue
            try:
                geometry = surface._geometry()
                if geometry is None:
                    surface.Stop()
                    continue
                if (not surface.effect.ChainAfter(previous)
                        or not surface.effect.Update(*geometry)
                        or not surface._set_background(True)):
                    self.last_error = "failed to update glass surface: " + surface.path
                    surface.Stop()
                    continue
                previous = surface.effect
            except Exception as error:
                self.last_error = str(error)
                try:
                    surface.Stop()
                except Exception as cleanup_error:
                    self.last_error += "; cleanup: " + str(cleanup_error)
        self._surfaces = [surface for surface in self._surfaces
                          if not surface._destroyed]
        return previous is not None

    def Detach(self, surface):
        if surface not in self._surfaces:
            return False
        if surface.Destroy():
            self._surfaces.remove(surface)
            return True
        return False

    def DestroyForScreen(self, screen):
        success = True
        for surface in list(self._surfaces):
            if surface._screen() is screen:
                success = self.Detach(surface) and success
        return success

    def Destroy(self):
        if self._destroyed:
            return True
        for surface in list(self._surfaces):
            if not surface.Destroy():
                return False
        self._surfaces = []
        self._destroyed = True
        return True
