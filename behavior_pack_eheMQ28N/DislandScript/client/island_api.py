# -*- coding: utf-8 -*-
"""Client-only reusable island. Call DestroyIslands(self) in ScreenNode.Destroy."""

import math
import json
import re
import uuid
import weakref

import mod.client.extraClientApi as clientApi

from .island_spring import (MIN_ISLAND_SIZE, SAMPLE_INTERVAL, SPRING_PRESETS,
                            clock, spring_frames, transition_preset)

ANCHORS = (
    "top_left", "top_middle", "top_right", "left_middle", "center",
    "right_middle", "bottom_left", "bottom_middle", "bottom_right")
_OWNER_ATTRIBUTE = "_dynamic_island_owner"
_TOKEN_KEY = "dynamic_island_owner_token"
_STRING_TYPES = (type(""), type(u""))
# NetEase's embedded Python omits numbers. The large integer type is long on
# Python 2 and int on host Python 3, without importing unavailable modules.
_NUMBER_TYPES = (int, float, type(1 << 64))


def _owned(control, token):
    if control is None:
        return False
    bag = control.GetPropertyBag()
    if isinstance(bag, _STRING_TYPES):
        bag = json.loads(bag)
    return isinstance(bag, dict) and bag.get(_TOKEN_KEY) == token


def _number(value, name):
    if isinstance(value, bool) or not isinstance(value, _NUMBER_TYPES):
        raise ValueError("{} must be a finite number".format(name))
    value = float(value)
    if math.isnan(value) or math.isinf(value):
        raise ValueError("{} must be a finite number".format(name))
    return value


def _size(width, height):
    result = [_number(width, "width"), _number(height, "height")]
    if min(result) < MIN_ISLAND_SIZE:
        raise ValueError("island width and height must be at least 25")
    return result


def _transparency(value):
    return max(0.0, min(1.0, _number(value, "transparency")))


class _ScreenOwner(object):
    def __init__(self, screen):
        self.islands = {}
        self.screen = weakref.ref(screen, self._screen_gone)

    def _screen_gone(self, unused):
        # Fallback for hosts released without an explicit Destroy callback.
        for island in list(self.islands.values()):
            island._release()


class Island(object):
    """Handle for one owned island; no cached engine control or timers."""

    def __init__(self, owner, path, size, transparency):
        self._owner = owner
        self.path = path
        self.transparency = transparency
        self.target = list(size)
        self.frames = None
        self.startedAt = 0.0
        self._namespace = "dynamic_island_" + uuid.uuid4().hex
        self._animations = set()
        self._bank = 0
        self._destroyed = False

    def _control(self):
        if self._destroyed:
            raise RuntimeError("island has been destroyed: " + self.path)
        screen = self._owner.screen()
        control = screen.GetBaseUIControl(self.path) if screen is not None else None
        if not _owned(control, self._namespace):
            self._release()
            raise RuntimeError("island control no longer exists: " + self.path)
        return control

    def _unregister(self, names):
        success = True
        for name in list(names):
            if clientApi.UnregisterUIAnimation(self._namespace, name):
                self._animations.discard(name)
            else:
                success = False
        return success

    def _release(self):
        success = self._unregister(self._animations)
        if success and self._owner is not None:
            self._owner.islands.pop(self.path, None)
            self._owner = None
        self.frames = None
        self.target = None
        self._destroyed = True
        return success

    def SetClickCallback(self, callback):
        if callback is not None and not callable(callback):
            raise ValueError("callback must be callable or None")
        control = self._control()
        if callback is not None:
            button = control.asButton()
            button.AddTouchEventParams({"isSwallow": True})
            button.SetButtonTouchUpCallback(callback)
        control.SetTouchEnable(callback is not None)
        return True

    def SetSize(self, width, height, animated=True, response=None, damping=None,
                preset=None):
        """Return bool for engine success; invalid arguments raise ValueError."""
        target = _size(width, height)
        if preset is not None and (not isinstance(preset, _STRING_TYPES)
                                   or preset not in ("auto", "expand", "collapse", "resize")):
            raise ValueError("preset must be auto, expand, collapse, resize or None")
        response = _number(response, "response") if response is not None else None
        damping = _number(damping, "damping") if damping is not None else None
        if ((response is not None and response < SAMPLE_INTERVAL)
                or (damping is not None and not 0.0 < damping <= 1.0)):
            raise ValueError("response must be >= 1/120 and damping must be in (0, 1]")
        control = self._control()
        if animated and target == self.target:
            return True
        if not animated:
            control.RemoveAnimation("size")
            success_x = control.SetFullSize("x", {"absoluteValue": target[0]})
            success_y = control.SetFullSize("y", {"absoluteValue": target[1]})
            self.frames = None
            self.target = target if success_x and success_y else None
            cleaned = self._unregister(self._animations)
            return bool(success_x and success_y and cleaned)

        size = list(control.GetSize())
        velocity = self.CurrentVelocity(clock())
        # Classify against the last requested state, not a spring's transient
        # overshoot. Playback still starts from the actual rendered size.
        motion = transition_preset(self.target or size, target) if preset == "auto" else preset
        defaults = SPRING_PRESETS[motion] if motion is not None else (0.4, 0.84)
        response = defaults[0] if response is None else response
        damping = defaults[1] if damping is None else damping
        axis_damping = [damping, damping] if preset is not None else [
            1.0 if end < start else damping for start, end in zip(size, target)]
        frames = spring_frames(size, velocity, target, response, axis_damping)
        bank = 1 - self._bank
        names = ["spring_{}_{}".format(bank, index) for index in range(len(frames) - 1)]
        animations = {"namespace": self._namespace}
        for index, name in enumerate(names):
            animation = {
                "anim_type": "size", "duration": SAMPLE_INTERVAL, "easing": "linear",
                "from": frames[index][0], "to": frames[index + 1][0]}
            if index < len(names) - 1:
                animation["next"] = "@{}.{}".format(self._namespace, names[index + 1])
            animations[name] = animation
        # Register into the inactive bank: failure must not alter the live trajectory.
        if not clientApi.RegisterUIAnimations(animations, True):
            return False
        previous = set(self._animations)
        self._animations.update(names)
        if self.frames is not None:
            control.RemoveAnimation("size")
        success_x = control.SetFullSize("x", {"absoluteValue": size[0]})
        success_y = control.SetFullSize("y", {"absoluteValue": size[1]})
        if (not success_x or not success_y
                or not control.SetAnimation("size", self._namespace, names[0], True)):
            control.RemoveAnimation("size")
            self.frames = None
            self.target = None
            self._unregister(self._animations)
            return False
        self.frames = frames
        self.target = target
        self.startedAt = clock()
        self._bank = bank
        return self._unregister(previous - set(names))

    def CurrentVelocity(self, now):
        if not self.frames:
            return [0.0, 0.0]
        progress = max(0.0, now - self.startedAt) / SAMPLE_INTERVAL
        index = int(progress)
        if index >= len(self.frames) - 1:
            return [0.0, 0.0]
        fraction = progress - index
        return [start + (end - start) * fraction
                for start, end in zip(self.frames[index][1], self.frames[index + 1][1])]

    def SetTransparency(self, value):
        value = _transparency(value)
        control = self._control()
        if value != self.transparency:
            control.SetAlpha(1.0 - value)
            self.transparency = value
        return True

    def Show(self):
        self._control().SetVisible(True)
        return True

    def Hide(self):
        self._control().SetVisible(False)
        return True

    def Destroy(self):
        if self._destroyed:
            return self._release()
        screen = self._owner.screen()
        control = screen.GetBaseUIControl(self.path) if screen is not None else None
        if _owned(control, self._namespace):
            control.RemoveAnimation("size")
            if not screen.RemoveChildControl(control):
                # Keep ownership so callers can retry a failed removal safely.
                self.frames = None
                self.target = None
                return False
        return self._release()


def AddIsland(screen, parent_path, name="island", width=66, height=25,
              anchor="center", offset=(0, 0), transparency=0.0, on_click=None):
    """Create under an existing parent. ValueError: input; RuntimeError: engine."""
    size = _size(width, height)
    transparency = _transparency(transparency)
    if on_click is not None and not callable(on_click):
        raise ValueError("on_click must be callable or None")
    if anchor not in ANCHORS:
        raise ValueError("unsupported anchor: {}".format(anchor))
    if not isinstance(offset, (tuple, list)) or len(offset) != 2:
        raise ValueError("offset must contain two numbers")
    offset = [_number(value, "offset") for value in offset]
    if (not isinstance(name, _STRING_TYPES) or not name
            or not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", name)):
        raise ValueError("name must be a simple UI control identifier")
    if (not isinstance(parent_path, _STRING_TYPES)
            or not parent_path or not parent_path.startswith("/")):
        raise ValueError("parent_path must be an absolute UI path")
    parent_path = parent_path.rstrip("/") or "/"
    if "//" in parent_path or any(part in (".", "..") for part in parent_path.split("/")):
        raise ValueError("parent_path must not contain empty, . or .. segments")
    # The canvas root has no BaseUIControl on NetEase 3.10; None is the
    # documented CreateChildControl parent for mounting directly to the canvas.
    parent = None if parent_path == "/" else screen.GetBaseUIControl(parent_path)
    if parent is None and parent_path != "/":
        raise ValueError("parent control does not exist: " + parent_path)
    path = parent_path.rstrip("/") + "/" + name
    owner = getattr(screen, _OWNER_ATTRIBUTE, None)
    if (screen.GetBaseUIControl(path) is not None
            or name in (screen.GetChildrenName(parent_path) or [])
            or owner is not None and path in owner.islands):
        raise ValueError("control already exists: " + path)
    if owner is None:
        owner = _ScreenOwner(screen)
        setattr(screen, _OWNER_ATTRIBUTE, owner)
    control = screen.CreateChildControl("dynamic_island.island", name, parent, True)
    if control is None:
        raise RuntimeError("failed to create island: " + path)
    island = Island(owner, path, size, transparency)
    owner.islands[path] = island
    if not control.SetPropertyBag({_TOKEN_KEY: island._namespace}):
        screen.RemoveChildControl(control)
        island._release()
        raise RuntimeError("failed to mark island ownership: " + path)
    if not control.SetAnchorFrom(anchor) or not control.SetAnchorTo(anchor):
        island.Destroy()
        raise RuntimeError("failed to set island anchor: " + path)
    success_x = control.SetFullSize("x", {"absoluteValue": size[0]})
    success_y = control.SetFullSize("y", {"absoluteValue": size[1]})
    if not success_x or not success_y:
        island.Destroy()
        raise RuntimeError("failed to set island size: " + path)
    for axis, value in zip(("x", "y"), offset):
        if not control.SetFullPosition(axis, {"absoluteValue": value}):
            island.Destroy()
            raise RuntimeError("failed to set island offset: " + path)
    control.SetAlpha(1.0 - transparency)
    island.SetClickCallback(on_click)
    return island


def DestroyIslands(screen):
    """Call from the host's Destroy(). Never removes host/sibling controls."""
    owner = getattr(screen, _OWNER_ATTRIBUTE, None)
    if owner is None:
        return True
    success = True
    for island in list(owner.islands.values()):
        if not island.Destroy():
            success = False
    return success

